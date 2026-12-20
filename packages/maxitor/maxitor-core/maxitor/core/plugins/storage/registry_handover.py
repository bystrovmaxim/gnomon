"""Release transfer statements bound to the registry that already holds the transaction."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from maxitor.core.plugins.entities import (
    PluginCoreEntity,
    PluginVersionCoreEntity,
)
from maxitor.core.plugins.schema_name import schema_name_of
from maxitor.core.schemas import identifier
from maxitor_plugin_sdk.plugin_schema import reference_layout, reference_statements
from maxitor_plugin_sdk.references.model.reference_admission_core_entity import (
    ReferenceAdmissionCoreEntity,
    ReferenceAdmissionLifecycle,
)

from aoa.action_machine.domain import AssociationOne

if TYPE_CHECKING:
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage


async def activate_references(
    store: PluginRegistryStorage, namespace: str, roles: tuple[str, ...], organization: str, installation: str, changed: datetime
) -> None:
    """Admit one new installation atomically with selection. Never reopen a maintenance hold."""
    expected = reference_layout(roles)
    if not expected:
        raise ValueError("missing reference roles")
    layout = await store._fetch(
        """SELECT c.relname, array_agg(a.attname ORDER BY a.attnum) AS columns
           FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid
           JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
           WHERE n.nspname=$1 AND c.relname=ANY($2::text[]) AND c.relkind='r'
             AND n.nspowner='maxitor_installer'::regrole AND c.relowner=n.nspowner
           GROUP BY c.relname""", (namespace, sorted(expected)),
    )
    if {row["relname"]: tuple(row["columns"]) for row in layout} != expected:
        raise ValueError("incomplete reference layout")
    table = f"{identifier(namespace)}.reference_admissions"
    await store._execute(
        "SELECT pg_advisory_xact_lock(hashtextextended($1::text,0))",
        (f"admission:{organization}:{installation}",),
    )
    await store._execute(
        f"""INSERT INTO {table}
            (id,organization_id,organization_plugin_id,reference_admission_state,admission_epoch,created_at)
            VALUES ($1,$2::text::uuid,$3::text::uuid,'held',0,$4)""",
        (uuid4(), organization, installation, changed),
    )
    await store._execute(
        f"""UPDATE {table} SET reference_admission_state='open',admission_epoch=1,updated_at=$3
            WHERE organization_id=$1::text::uuid AND organization_plugin_id=$2::text::uuid
              AND reference_admission_state='held' AND maintenance_operation_id IS NULL AND admission_epoch=0""",
        (organization, installation, changed),
    )

async def reference_versions(store: PluginRegistryStorage) -> tuple[PluginVersionCoreEntity, ...]:
    """Discover only deployed reference releases, including inactive copies awaiting quarantine."""
    rows = await store._fetch(
        """SELECT p.id::text AS owner,p.name,p.passport_id,v.id::text,v.version,v.sha256,v.schema_name
             FROM plugin_version v JOIN plugin p ON p.id=v.plugin_id
            WHERE v.deployed_at IS NOT NULL AND v.schema_name IS NOT NULL AND (
                 EXISTS (SELECT 1 FROM plugin_reference_targets t WHERE t.plugin_version_id=v.id)
              OR EXISTS (SELECT 1 FROM plugin_reference_uses u WHERE u.plugin_version_id=v.id))
            ORDER BY v.id""",
        (),
    )
    versions = []
    for row in rows:
        if row["schema_name"] != schema_name_of(row["name"], row["version"]):
            raise ValueError("unverified version schema")
        parent = PluginCoreEntity.partial(id=row["owner"], name=row["name"], passport_id=row["passport_id"])
        versions.append(PluginVersionCoreEntity.partial(
            id=row["id"], version=row["version"], sha256=row["sha256"], schema_name=row["schema_name"],
            plugin=AssociationOne(id=parent.id, entity=parent),
        ))
    return tuple(versions)

async def reference_gates(store: PluginRegistryStorage, namespace: str, organization: UUID | None = None) -> tuple[ReferenceAdmissionCoreEntity, ...]:
    rows = await store._fetch(
        f"""SELECT id,organization_id,organization_plugin_id,reference_admission_state,admission_epoch,
                   maintenance_operation_id,created_at,updated_at FROM {identifier(namespace)}.reference_admissions
            WHERE ($1::uuid IS NULL OR organization_id=$1) ORDER BY organization_id,organization_plugin_id""",
        (organization,),
    )
    result = []
    for row in rows:
        fields = dict(row)
        result.append(ReferenceAdmissionCoreEntity(state=ReferenceAdmissionLifecycle(fields.pop("reference_admission_state")), **fields))
    return tuple(result)

async def lock_reference_gate(store: PluginRegistryStorage, organization: UUID, installation: UUID) -> None:
    await store._execute(
        "SELECT pg_advisory_xact_lock(hashtextextended($1::text,0))",
        (f"admission:{organization}:{installation}",),
    )

async def close_reference_gate(
    store: PluginRegistryStorage, namespace: str, gate: ReferenceAdmissionCoreEntity, operation: UUID, *, minimum_epoch: int = 0,
) -> None:
    updated = await store._execute(
        f"""UPDATE {identifier(namespace)}.reference_admissions SET reference_admission_state='held',
                 maintenance_operation_id=$3,admission_epoch=greatest(admission_epoch,$5)+1,updated_at=clock_timestamp()
           WHERE organization_id=$1 AND organization_plugin_id=$2 AND admission_epoch=$4 AND id=$6""",
        (gate.organization_id, gate.organization_plugin_id, operation, gate.admission_epoch, minimum_epoch, gate.id),
    )
    if updated != "UPDATE 1":
        raise ValueError("stale reference admission")

async def open_reference_gate(store: PluginRegistryStorage, namespace: str, gate: ReferenceAdmissionCoreEntity) -> None:
    updated = await store._execute(
        f"""UPDATE {identifier(namespace)}.reference_admissions SET reference_admission_state='open',
                 maintenance_operation_id=NULL,admission_epoch=admission_epoch+1,updated_at=clock_timestamp()
           WHERE organization_id=$1 AND organization_plugin_id=$2 AND maintenance_operation_id=$3
             AND admission_epoch=$4 AND reference_admission_state='held' AND id=$5""",
        (gate.organization_id, gate.organization_plugin_id, gate.maintenance_operation_id, gate.admission_epoch, gate.id),
    )
    if updated != "UPDATE 1":
        raise ValueError("stale reference admission")

async def copy_organization(
    store: PluginRegistryStorage, organization: UUID, source: PluginVersionCoreEntity, target: PluginVersionCoreEntity
) -> None:
    """Only identically structured, installer-owned fixtures can switch in place."""
    left, right = source.schema_name, target.schema_name
    if left is None and right is None:
        return
    if not left or not right or left == right:
        raise ValueError("incompatible version storage")
    layouts = await _version_layouts(store, (left, right))
    tables = {r["relname"]: r for r in layouts if r["nspname"] == right}
    originals = {r["relname"]: r["layout"] for r in layouts if r["nspname"] == left}
    if not tables or originals != {key: r["layout"] for key, r in tables.items()}:
        raise ValueError("incompatible version layout")
    await _copy_verified_tables(store, organization, left, right, tables)

async def _version_layouts(store: PluginRegistryStorage, schemas: tuple[str, ...]) -> list[Any]:
    return await store._fetch(
        """SELECT n.nspname,c.relname,array_agg(a.attname ORDER BY a.attnum) AS columns,array_agg(a.attname ORDER BY a.attnum)
              FILTER (WHERE a.attgenerated='') AS writable,
              array_agg(ROW(a.attname,a.atttypid,a.atttypmod,a.attgenerated,a.attnotnull,a.attcollation,
                        pg_get_expr(d.adbin,d.adrelid))::text
                        ORDER BY a.attnum) AS layout,
              ARRAY(SELECT replace(pg_get_constraintdef(k.oid),quote_ident(n.nspname)||'.','')
                    FROM pg_constraint k WHERE k.conrelid=c.oid ORDER BY k.conname) AS constraints,
              ARRAY(SELECT replace(pg_get_indexdef(i.indexrelid),quote_ident(n.nspname)||'.','')
                    FROM pg_index i WHERE i.indrelid=c.oid AND i.indisvalid ORDER BY 1) AS indexes,
              ARRAY(SELECT f.relname FROM pg_constraint k JOIN pg_class f ON f.oid=k.confrelid
                    WHERE k.conrelid=c.oid AND k.contype='f' AND f.relnamespace=c.relnamespace
                      AND f.oid<>c.oid) AS parents
           FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid
           JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
           LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
           WHERE n.nspname=ANY($1::text[]) AND c.relkind='r' AND n.nspowner='maxitor_installer'::regrole
             AND c.relowner=n.nspowner
           GROUP BY n.nspname,c.oid,c.relname""",
        (list(schemas),),
    )

async def _copy_verified_tables(store: PluginRegistryStorage, organization: UUID, left: str, right: str, tables: dict[str, Any]) -> None:
    todo = set(tables)
    while todo:
        table = next((key for key in sorted(todo) if todo.isdisjoint(tables[key]["parents"])), None)
        if not table or "organization_id" not in tables[table]["writable"]:
            raise ValueError("unsupported fixture layout")
        todo.remove(table)
        columns = ", ".join(identifier(k) for k in tables[table]["writable"])
        old = f"{identifier(left)}.{identifier(table)}"
        new = f"{identifier(right)}.{identifier(table)}"
        if await store._fetchval(f"SELECT EXISTS(SELECT 1 FROM {new} WHERE organization_id=$1)", (organization,)):
            raise ValueError("target already has organization data")
        await store._execute(
            f"INSERT INTO {new} ({columns}) SELECT {columns} FROM {old} WHERE organization_id=$1", (organization,)
        )
    await _compare_tables(store, organization, left, right, tables)

async def _compare_tables(store: PluginRegistryStorage, organization: UUID, left: str, right: str, tables: dict[str, Any]) -> None:
    for table in tables:
        columns = ", ".join(identifier(key) for key in tables[table]["columns"])
        old = f"SELECT {columns} FROM {identifier(left)}.{identifier(table)} WHERE organization_id=$1"
        new = f"SELECT {columns} FROM {identifier(right)}.{identifier(table)} WHERE organization_id=$1"
        if await store._fetchval(
            f"SELECT EXISTS(({old} EXCEPT ALL {new}) UNION ALL ({new} EXCEPT ALL {old}))", (organization,)
        ):
            raise ValueError("copied organization data differs")

async def _held_gates(
    store: PluginRegistryStorage, organization: UUID, installation: UUID, operation: UUID, left: str, right: str,
    *, source_has_gate: bool, verify_only: bool,
) -> tuple[tuple[ReferenceAdmissionCoreEntity, ...], tuple[ReferenceAdmissionCoreEntity, ...]]:
    """Only the claimed installation may replace a held destination or verify an earlier copy."""
    prior = await store.reference_gates(left, organization) if source_has_gate else ()
    if source_has_gate and (len(prior) != 1 or prior[0].organization_plugin_id != installation or (
        prior[0].state.current_state != "held" or prior[0].maintenance_operation_id != operation
    )):
        raise ValueError("source reference gate not held")
    existing = await store.reference_gates(right, organization)
    if existing and (len(existing) != 1 or existing[0].organization_plugin_id != installation
                     or existing[0].state.current_state != "held"):
        raise ValueError("unverified inactive destination")
    if verify_only and (not existing or existing[0].maintenance_operation_id != operation):
        raise ValueError("destination reference gate not held")
    return prior, existing


async def transfer_references(
    store: PluginRegistryStorage, organization: UUID, installation: UUID, operation: UUID, source: PluginVersionCoreEntity,
    target: PluginVersionCoreEntity, previous_roles: tuple[str, ...], proposed_roles: tuple[str, ...],
    *, verify_only: bool = False,
) -> None:
    """Stage or recheck a single held installation. Ordinary empty-destination copies never enter this path."""
    left, right = source.schema_name, target.schema_name
    if not left or not right or left == right or source.plugin.id != target.plugin.id or not proposed_roles:
        raise ValueError("invalid reference transfer")
    old, new = reference_layout(previous_roles), reference_layout(proposed_roles)
    if not old.keys() <= new.keys():
        raise ValueError("reference layout loss")
    prior, existing = await _held_gates(
        store, organization, installation, operation, left, right, source_has_gate=bool(old), verify_only=verify_only,
    )
    scoped, copied = await _reference_layout(store, left, right, old, new, proposed_roles, verify_only)
    if verify_only:
        await _compare_tables(store, organization, left, right, copied)
        return
    await _prepare_destination(store, organization, operation, right, scoped, occupied=bool(existing))
    await _copy_verified_tables(store, organization, left, right, copied)
    epoch = max((gate.admission_epoch for gate in (*prior, *existing)), default=0) + 1
    await store._execute(
        f"""INSERT INTO {identifier(right)}.reference_admissions
            (id,organization_id,organization_plugin_id,reference_admission_state,maintenance_operation_id,
             admission_epoch,created_at,updated_at) VALUES ($1,$2,$3,'held',$4,$5,$6,clock_timestamp())""",
        (prior[0].id if prior else uuid4(), organization, installation, operation, epoch,
         prior[0].created_at if prior else datetime.now().astimezone()),
    )

def _check_layouts(
    src: dict[str, Any], dst: dict[str, Any], old: dict[str, tuple[str, ...]], new: dict[str, tuple[str, ...]],
) -> set[str]:
    """Require a one-to-one match for business tables and every pre-existing SDK table."""
    business = src.keys() - old.keys()
    if not src or dst.keys() != business | new.keys() or not old.keys() <= src.keys() or business & new.keys():
        raise ValueError("incompatible reference layout")
    for table in src:
        if any(src[table][field] != dst[table][field] for field in ("layout", "constraints", "indexes")):
            raise ValueError("incompatible reference layout")
    return business


async def _reference_layout(
    store: PluginRegistryStorage, left: str, right: str, old: dict[str, tuple[str, ...]], new: dict[str, tuple[str, ...]],
    proposed_roles: tuple[str, ...], verify_only: bool,
) -> tuple[dict[str, Any], dict[str, Any]]:
    # Compare the actual SDK constraints and dictionaries against the installed, trusted manifest.
    template = "reference_check_" + uuid4().hex
    if not verify_only:
        path = await store._fetchval("SELECT current_setting('search_path')", ())
        await store._execute(f"CREATE SCHEMA {identifier(template)}")
        await store._execute(f"SET LOCAL search_path TO {identifier(template)}")
        for statement in reference_statements(proposed_roles):
            await store._execute(statement)
        await store._execute("SELECT set_config('search_path',$1,true)", (path,))
    layouts = await _version_layouts(store, (left, right, template))
    src = {r["relname"]: r for r in layouts if r["nspname"] == left}
    dst = {r["relname"]: r for r in layouts if r["nspname"] == right}
    trusted = {r["relname"]: r for r in layouts if r["nspname"] == template}
    business = _check_layouts(src, dst, old, new)
    if not verify_only:
        await _compare_reference_template(store, left, right, template, dst, trusted, old, new)
        await store._execute(f"DROP SCHEMA {identifier(template)} CASCADE")
    scoped = {t: r for t, r in dst.items() if "organization_id" in r["writable"]}
    if not business <= scoped.keys():
        raise ValueError("unscoped business layout")
    copied = {t: r for t, r in scoped.items() if t in src and t != "reference_admissions"}
    return scoped, copied

async def _compare_reference_template(
    store: PluginRegistryStorage, left: str, right: str, template: str, dst: dict[str, Any], trusted: dict[str, Any],
    old: dict[str, tuple[str, ...]], new: dict[str, tuple[str, ...]],
) -> None:
    for table, columns in new.items():
        if tuple(dst[table]["columns"]) != columns or any(
            trusted[table][field] != dst[table][field] for field in ("layout", "constraints", "indexes")
        ):
            raise ValueError("unverified SDK layout")
        if "organization_id" not in columns:
            values = ", ".join(identifier(c) for c in columns)
            expected = f"SELECT {values} FROM {identifier(template)}.{identifier(table)}"
            for schema in ((left, right) if table in old else (right,)):
                current = f"SELECT {values} FROM {identifier(schema)}.{identifier(table)}"
                if await store._fetchval(
                    f"SELECT EXISTS(({expected} EXCEPT ALL {current}) UNION ALL ({current} EXCEPT ALL {expected}))", (),
                ):
                    raise ValueError("unverified SDK dictionary")

async def _prepare_destination(
    store: PluginRegistryStorage, organization: UUID, operation: UUID, right: str, scoped: dict[str, Any], *, occupied: bool,
) -> None:
    if occupied:
        # This backup remains private even if the switch or the subsequent admission check fails.
        backup = identifier("reference_backup_" + operation.hex)
        await store._execute(f"CREATE SCHEMA {backup}")
        await store._execute(f"REVOKE ALL ON SCHEMA {backup} FROM PUBLIC")
        todo, ordered = set(scoped), []
        while todo:
            table = next((t for t in sorted(todo) if todo.isdisjoint(scoped[t]["parents"])), None)
            if not table:
                raise ValueError("unsupported reference layout")
            todo.remove(table)
            ordered.append(table)
            projection = ", ".join(identifier(c) for c in scoped[table]["columns"])
            await store._execute(
                f"CREATE TABLE {backup}.{identifier(table)} AS SELECT {projection} FROM {identifier(right)}.{identifier(table)}"
                " WHERE organization_id=$1", (organization,),
            )
        for table in reversed(ordered):
            await store._execute(f"DELETE FROM {identifier(right)}.{identifier(table)} WHERE organization_id=$1", (organization,))
    else:
        for table in scoped:
            if await store._fetchval(
                f"SELECT EXISTS(SELECT 1 FROM {identifier(right)}.{identifier(table)} WHERE organization_id=$1)", (organization,),
            ):
                raise ValueError("unverified populated destination")
