"""Single PostgreSQL owner for registry review, lifecycle transitions and prepared releases."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar, Literal
from uuid import UUID, uuid4

from maxitor.core.datamodel.plugins.event_installation import EventInstallationCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_period_core_entity import PluginEventPeriodCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_subscription import PluginEventSubscriptionCoreEntity
from maxitor.core.datamodel.plugins.plugin_optional_dependency_core_entity import PluginOptionalDependencyCoreEntity
from maxitor.core.entities import OrganizationCoreEntity, UserCoreEntity
from maxitor.core.errors import CoreRefusalError, OrganizationNotFoundError
from maxitor.core.plugins.ddl import build_statements, literal, version_grants
from maxitor.core.plugins.entities import (
    OrganizationPluginCoreEntity,
    OrganizationPluginLifecycle,
    PluginCoreEntity,
    PluginDependencyCoreEntity,
    PluginNodeCoreEntity,
    PluginProcessCoreEntity,
    PluginReferenceTargetCoreEntity,
    PluginReferenceUseCoreEntity,
    PluginVersionCoreEntity,
    PluginVersionLifecycle,
)
from maxitor.core.plugins.event_registry import declaration_rows
from maxitor.core.plugins.schema_name import schema_name_of
from maxitor.core.plugins.storage.deploy_storage import CONNECTION_LIMIT, CoreKey
from maxitor.core.plugins.storage.plugin_event_storage import ENABLED_PERIODS, PluginEventStorage
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import REGISTRY_ENTITIES, PluginRegistryStorageWrapper
from maxitor.core.plugins.storage.plugins_storage import PLUGIN_VERSIONED, PluginsStorage
from maxitor.core.plugins.tree_builder import Node
from maxitor.core.plugins.wheel import WheelContents
from maxitor.core.schemas import CoreSchemas, identifier
from maxitor.core.storage.core_storage import CoreStorage
from maxitor_plugin_sdk.plugin_schema import PluginSchema, reference_layout, reference_statements
from maxitor_plugin_sdk.references.model.reference_admission_core_entity import (
    ReferenceAdmissionCoreEntity,
    ReferenceAdmissionLifecycle,
)

from aoa.action_machine.domain import AssociationMany, AssociationOne, CompositeMany
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage

REGISTRY = "plugin_registry"


@meta(description="The registry under the caller's core or installer role")
@entities(*REGISTRY_ENTITIES)
class PluginRegistryStorage(PostgresStorage):
    """Each call owns its connection. Shared statements run on this same PostgreSQL resource."""

    versioned: ClassVar[Mapping[str, tuple[str, tuple[str, ...]]]] = {
        **PLUGIN_VERSIONED,
        "plugin_optional_dependencies": ("plugin_optional_dependency_versions", ("id",)),
        "plugin_reference_targets": ("plugin_reference_target_versions", ("id",)),
        "plugin_reference_uses": ("plugin_reference_use_versions", ("id",)),
    }

    def __init__(
        self, *, schemas: CoreSchemas | None = None, selection_link: Path | None = None, **connection: Any
    ) -> None:
        super().__init__(**connection)
        self._schemas = schemas or CoreSchemas()
        self._selection_link = selection_link

    @classmethod
    def get_wrapper_class(cls) -> type[PluginRegistryStorageWrapper]:
        return PluginRegistryStorageWrapper

    # Share the existing statements, never a storage instance, transaction or connection.
    _subscription = staticmethod(PluginEventStorage._subscription)
    lock = CoreStorage.lock
    insert = CoreStorage.insert
    _open_version = CoreStorage._open_version
    _close_version = CoreStorage._close_version
    in_transaction = CoreStorage.in_transaction
    organization_for = CoreStorage.organization_for
    event_installations = PluginEventStorage.event_installations
    unsettled_event_losses = PluginEventStorage.unsettled_event_losses

    async def acknowledge_event_losses(self, organization: UUID, periods: tuple[UUID, ...], at: datetime) -> None:
        """Only the validated extension acknowledgement may retire an outstanding obligation."""
        await self._execute(
            """UPDATE plugin_event_periods SET reconciled_at=greatest($3,revoked_at),updated_at=greatest($3,revoked_at)
               WHERE organization_id=$1 AND id=ANY($2::uuid[]) AND revoked_at IS NOT NULL AND reconciled_at IS NULL""",
            (organization, periods, at),
        )

    event_directory = PluginEventStorage.event_directory
    event_rules = PluginEventStorage.event_rules
    plugin_lock = PluginsStorage.plugin_lock
    organization_lock = PluginsStorage.organization_lock
    version_lock = PluginsStorage.version_lock
    locked_installation_version = PluginsStorage.locked_installation_version
    try_hold = PluginsStorage.try_hold
    release = PluginsStorage.release
    try_claim = PluginsStorage.try_claim
    service_target = PluginsStorage.service_target
    event_writer = PluginEventStorage.event_writer
    event_process_key = PluginEventStorage.event_process_key
    plugin_histories = PluginsStorage.plugin_histories
    plugin_for = PluginsStorage.plugin_for
    installed = PluginsStorage.installed
    offered = PluginsStorage.offered
    private_pending = PluginsStorage.private_pending
    live_states = PluginsStorage.live_states
    dependencies = PluginsStorage.dependencies
    sections = PluginsStorage.sections
    deployment_guard = PluginsStorage.deployment_guard
    event_inventory = PluginEventStorage.event_inventory
    event_versions = PluginEventStorage.event_versions
    visible_event_writers = PluginEventStorage.visible_event_writers
    event_links = PluginEventStorage.event_links
    event_periods = PluginsStorage.event_periods

    event_sources = PluginsStorage.event_sources
    public_offers = PluginsStorage.public_offers
    last_journal_grant = PluginsStorage.last_journal_grant
    journal_access = PluginsStorage.journal_access
    save_journal_grant = PluginsStorage.save_journal_grant
    end_journal_grant = PluginsStorage.end_journal_grant
    journal_generation = PluginsStorage.journal_generation
    active_extensions = PluginsStorage.active_extensions
    selected_extensions = PluginsStorage.selected_extensions
    extension_requirements = PluginsStorage.extension_requirements
    enabled_dependents = PluginsStorage.enabled_dependents
    plugin_by_passport = PluginsStorage.plugin_by_passport
    plugin_by_name = PluginsStorage.plugin_by_name
    version = PluginsStorage.version
    row = PluginsStorage.row
    build = PluginsStorage.build
    lifecycle_guard = PluginsStorage.lifecycle_guard

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[None]:
        """Release transaction locks before a sender pause or after the guarded switch."""
        await self.begin()
        try:
            yield
            await self.commit()
        except BaseException:
            await self.rollback()
            raise

    # A normal loss and a revocation both close coverage at the organization change time.
    # Only revocation leaves work for the reconciler, even if the same scope reopens first.
    async def open_event_period(self, period: PluginEventPeriodCoreEntity) -> None:
        """Insert only the columns available to both lifecycle owners."""
        await self._execute(
            """INSERT INTO plugin_event_periods
               (id,organization_id,subscriber_organization_plugin_id,provider_organization_plugin_id,
                event_name,channel_code,level_code,full_input,started_at,created_at)
               VALUES ($1,$2,$3::text::uuid,$4::text::uuid,$5,$6,$7,$8,$9,$9)""",
            (period.id, period.organization_id, period.subscriber.id, period.provider.id,
             period.event_name, period.channel.id, period.level.id, period.full_input, period.started_at),
        )

    async def end_event_periods(self, organization: UUID, ids: tuple[UUID, ...], at: datetime) -> None:
        """End the lost scopes of the selection on the same transaction."""
        await self._execute(
            """UPDATE plugin_event_periods SET ended_at=$3,updated_at=$3
               WHERE organization_id=$1 AND id=ANY($2::uuid[]) AND ended_at IS NULL""",
            (organization, ids, at),
        )

    async def revoke_event_period(self, organization: UUID, period_id: UUID, at: datetime) -> None:
        """The core records the obligation to reconcile before releasing the lifecycle guard."""
        await self._execute(
            """UPDATE plugin_event_periods SET ended_at=$3,revoked_at=$3,updated_at=$3
               WHERE organization_id=$1 AND id=$2 AND ended_at IS NULL""",
            (organization, period_id, at),
        )

    async def register_events(
        self, version_id: str, passport: dict[str, Any], contract: dict[str, Any] | None, at: datetime, operation: str
    ) -> None:
        """Write declarations with their history in the existing review transaction."""
        for table, row in declaration_rows(version_id, passport, contract, at):
            await self.insert(table, row, at, None, operation)

    async def publish_release(
        self, found: dict[str, Any], target: str, contents: WheelContents, nodes: list[Node], operation: str
    ) -> None:
        """Record a reviewed release and all its declarations under the same plugin lock and change time."""
        passport = contents.passport
        changed = await self.plugin_lock(target)
        await self.register_events(found["id"], passport, contents.contract, changed, operation)
        if target == found["plugin_id"]:
            await self.update(
                "plugin",
                {"id": target},
                {
                    "passport_id": passport["id"],
                    "name": passport["name"],
                    "title": passport["title"],
                    "description": passport["description"],
                    "updated_at": changed,
                },
                changed,
                None,
                operation,
            )
        else:
            await self.update(
                "plugin", {"id": found["plugin_id"]}, {"state": "withdrawn", "updated_at": changed}, changed, None, operation
            )
        for dependency in passport.get("dependencies") or []:
            extension = "extension" in dependency
            optional = dependency.get("optional", False)
            table = "plugin_extension_requirements" if extension else "plugin_dependency"
            await self.insert(
                "plugin_optional_dependencies" if optional else table,
                {
                    "id": str(uuid4()),
                    "plugin_version_id": found["id"],
                    ("extension_key" if extension else "passport_id"): dependency["extension" if extension else "id"],
                    **({"provider_name": dependency["name"]} if optional else {}),
                    "version_range": dependency["version"],
                    "created_at": changed,
                    "updated_at": None,
                },
                changed,
                None,
                operation,
            )
        references = contents.references
        for target_type in references.targets:
            await self.insert(
                "plugin_reference_targets",
                {
                    "id": str(uuid4()),
                    "plugin_version_id": found["id"],
                    "target_type": target_type,
                    "contract_version": references.version,
                    "created_at": changed,
                    "updated_at": None,
                },
                changed,
                None,
                operation,
            )
        for use in references.uses:
            await self.insert(
                "plugin_reference_uses",
                {
                    "id": str(uuid4()),
                    "plugin_version_id": found["id"],
                    "owner_passport_id": use.owner,
                    "target_type": use.target,
                    "source_type": use.source,
                    "relation": use.relation,
                    "contract_version": references.version,
                    "created_at": changed,
                    "updated_at": None,
                },
                changed,
                None,
                operation,
            )
        for node in nodes:
            await self.insert(
                "plugin_node",
                {
                    "id": str(uuid4()),
                    "plugin_version_id": found["id"],
                    "full_name": node.full_name,
                    "parent": node.parent,
                    "position": node.position,
                    "node_order": node.order,
                    "title": node.title,
                    "icon": node.icon,
                    "page": node.page,
                    "each_source": node.each_source,
                    "each_key": node.each_key,
                    "roles": list(node.roles),
                    "opens": node.opens,
                    "created_at": changed,
                    "updated_at": None,
                },
                changed,
                None,
                operation,
            )
        await self.update(
            "plugin_version",
            {"id": found["id"]},
            {
                "plugin_id": target,
                "version": passport["version"],
                "core_range": passport["requires"]["maxitor"],
                # What a page's history is checked against when the page gives it (spec 082).
                "history_actions": sorted(contents.actions),
                "history_compare": list((passport.get("history") or {}).get("compare") or []),
                "state": "active",
                "reason": None,
                "checked_at": changed,
                "updated_at": changed,
            },
            changed,
            None,
            operation,
        )

    async def fail_installation(self, organization: str, row_id: str, reason: str, operation: str) -> None:
        """Persist a failure on the attempt already claimed by the installer."""
        changed = await self.organization_lock(organization)
        await self.update(
            "organization_plugin",
            {"organization_id": organization, "id": row_id},
            {"state": "failed", "reason": reason, "updated_at": changed},
            changed, None, operation,
        )

    async def build_version(
        self,
        schema_name: str,
        user: str,
        verifier: str,
        plugin_schema: PluginSchema,
        core_keys: tuple[CoreKey, ...],
    ) -> None:
        """Create the version's user, schema, tables, keys to the core and rights; inside the caller's transaction."""
        if not verifier.startswith("SCRAM-SHA-256$"):
            raise ValueError("Only a SCRAM verifier is sent, never a password.")
        schemas, schema, role = self._schemas, identifier(schema_name), identifier(user)
        await self._execute(
            f"CREATE ROLE {role} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE INHERIT"
            f" CONNECTION LIMIT {CONNECTION_LIMIT} PASSWORD {literal(verifier)}",
            (),
        )
        await self._execute(f"GRANT maxitor_plugin TO {role}", ())
        await self._execute(f"CREATE SCHEMA {schema}", ())
        await self._execute(f"SET LOCAL search_path TO {schema}, {identifier(schemas.extensions)}", ())
        for statement in build_statements(plugin_schema):
            await self._execute(statement, ())
        for key in core_keys:
            await self._execute(
                f"ALTER TABLE {identifier(key.table)} ADD CONSTRAINT {identifier(key.name)}"
                f" FOREIGN KEY ({', '.join(identifier(c) for c in key.columns)})"
                f" REFERENCES {identifier(schemas.organization)}.{identifier(key.target)}"
                f" ({', '.join(identifier(c) for c in key.references)}) ON DELETE RESTRICT ON UPDATE RESTRICT",
                (),
            )
        await self._execute(f"GRANT USAGE ON SCHEMA {schema} TO {role}", ())
        for grant in version_grants(plugin_schema, schema_name, user):
            await self._execute(grant, ())
        await self._execute(
            f"ALTER ROLE {role} SET search_path TO {schema}, {identifier(schemas.organization)},"
            f" {identifier(schemas.extensions)}",
            (),
        )
        await self._execute(
            f"SET LOCAL search_path TO {identifier(schemas.plugins)}, {identifier(schemas.organization)},"
            f" {identifier(schemas.extensions)}",
            (),
        )

    async def activate_references(
        self, namespace: str, roles: tuple[str, ...], organization: str, installation: str, changed: datetime
    ) -> None:
        """Admit one new installation atomically with selection. Never reopen a maintenance hold."""
        expected = reference_layout(roles)
        if not expected:
            raise ValueError("missing reference roles")
        layout = await self._fetch(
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
        await self._execute(
            "SELECT pg_advisory_xact_lock(hashtextextended($1::text,0))",
            (f"admission:{organization}:{installation}",),
        )
        await self._execute(
            f"""INSERT INTO {table}
                (id,organization_id,organization_plugin_id,reference_admission_state,admission_epoch,created_at)
                VALUES ($1,$2::text::uuid,$3::text::uuid,'held',0,$4)""",
            (uuid4(), organization, installation, changed),
        )
        await self._execute(
            f"""UPDATE {table} SET reference_admission_state='open',admission_epoch=1,updated_at=$3
                WHERE organization_id=$1::text::uuid AND organization_plugin_id=$2::text::uuid
                  AND reference_admission_state='held' AND maintenance_operation_id IS NULL AND admission_epoch=0""",
            (organization, installation, changed),
        )

    async def handover_installation(self, organization: UUID, installation: UUID) -> OrganizationPluginCoreEntity:
        row = await self._fetchrow(
            """SELECT id::text,organization_id::text,plugin_id::text,plugin_version_id::text,updated_at
               FROM organization_plugin WHERE organization_id=$1 AND id=$2 AND state='enabled'""",
            (organization, installation),
        )
        if not row:
            raise ValueError("installation unavailable")
        return OrganizationPluginCoreEntity.partial(**row)

    async def reference_versions(self) -> tuple[PluginVersionCoreEntity, ...]:
        """Discover only deployed reference releases, including inactive copies awaiting quarantine."""
        rows = await self._fetch(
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

    async def reference_gates(self, namespace: str, organization: UUID | None = None) -> tuple[ReferenceAdmissionCoreEntity, ...]:
        rows = await self._fetch(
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

    async def lock_reference_gate(self, organization: UUID, installation: UUID) -> None:
        await self._execute(
            "SELECT pg_advisory_xact_lock(hashtextextended($1::text,0))",
            (f"admission:{organization}:{installation}",),
        )

    async def close_reference_gate(
        self, namespace: str, gate: ReferenceAdmissionCoreEntity, operation: UUID, *, minimum_epoch: int = 0,
    ) -> None:
        updated = await self._execute(
            f"""UPDATE {identifier(namespace)}.reference_admissions SET reference_admission_state='held',
                     maintenance_operation_id=$3,admission_epoch=greatest(admission_epoch,$5)+1,updated_at=clock_timestamp()
               WHERE organization_id=$1 AND organization_plugin_id=$2 AND admission_epoch=$4 AND id=$6""",
            (gate.organization_id, gate.organization_plugin_id, operation, gate.admission_epoch, minimum_epoch, gate.id),
        )
        if updated != "UPDATE 1":
            raise ValueError("stale reference admission")

    async def open_reference_gate(self, namespace: str, gate: ReferenceAdmissionCoreEntity) -> None:
        updated = await self._execute(
            f"""UPDATE {identifier(namespace)}.reference_admissions SET reference_admission_state='open',
                     maintenance_operation_id=NULL,admission_epoch=admission_epoch+1,updated_at=clock_timestamp()
               WHERE organization_id=$1 AND organization_plugin_id=$2 AND maintenance_operation_id=$3
                 AND admission_epoch=$4 AND reference_admission_state='held' AND id=$5""",
            (gate.organization_id, gate.organization_plugin_id, gate.maintenance_operation_id, gate.admission_epoch, gate.id),
        )
        if updated != "UPDATE 1":
            raise ValueError("stale reference admission")

    async def active_period(self, organization: UUID, installation: UUID) -> EventInstallationCoreEntity:
        row = await self._fetchrow(
            ENABLED_PERIODS + "SELECT id,since FROM starts WHERE id=$2", (organization, installation)
        )
        if not row:
            raise ValueError("missing installation period")
        return EventInstallationCoreEntity.partial(**row)

    async def handover_version(self, version: UUID, plugin: str, *, lock: bool = False) -> PluginVersionCoreEntity:
        row = await self._fetchrow(
            """SELECT p.id::text AS owner,p.name,p.passport_id,v.id::text,v.version,v.sha256,v.schema_name
               FROM plugin_version v JOIN plugin p ON p.id=v.plugin_id
               WHERE v.id=$1 AND p.id=$2::text::uuid AND v.state='active' AND v.deployed_at IS NOT NULL
               AND v.service_key_hash IS NOT NULL"""
            + (" FOR SHARE OF v" if lock else ""),
            (version, plugin),
        )
        if not row:
            raise ValueError("incompatible or undeployed release")
        parent = PluginCoreEntity.partial(id=plugin, name=row["name"], passport_id=row["passport_id"])
        schema = row["schema_name"]
        if schema is not None and schema != schema_name_of(parent.name, row["version"]):
            raise ValueError("unverified version schema")
        return PluginVersionCoreEntity.partial(
            id=str(version),
            version=row["version"],
            sha256=row["sha256"],
            schema_name=schema,
            plugin=AssociationOne(id=plugin, entity=parent),
        )

    async def copy_organization(
        self, organization: UUID, source: PluginVersionCoreEntity, target: PluginVersionCoreEntity
    ) -> None:
        """Only identically structured, installer-owned fixtures can switch in place."""
        left, right = source.schema_name, target.schema_name
        if left is None and right is None:
            return
        if not left or not right or left == right:
            raise ValueError("incompatible version storage")
        layouts = await self._version_layouts((left, right))
        tables = {r["relname"]: r for r in layouts if r["nspname"] == right}
        originals = {r["relname"]: r["layout"] for r in layouts if r["nspname"] == left}
        if not tables or originals != {key: r["layout"] for key, r in tables.items()}:
            raise ValueError("incompatible version layout")
        await self._copy_verified_tables(organization, left, right, tables)

    async def _version_layouts(self, schemas: tuple[str, ...]) -> list[Any]:
        return await self._fetch(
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

    async def _copy_verified_tables(self, organization: UUID, left: str, right: str, tables: dict[str, Any]) -> None:
        todo = set(tables)
        while todo:
            table = next((key for key in sorted(todo) if todo.isdisjoint(tables[key]["parents"])), None)
            if not table or "organization_id" not in tables[table]["writable"]:
                raise ValueError("unsupported fixture layout")
            todo.remove(table)
            columns = ", ".join(identifier(k) for k in tables[table]["writable"])
            old = f"{identifier(left)}.{identifier(table)}"
            new = f"{identifier(right)}.{identifier(table)}"
            if await self._fetchval(f"SELECT EXISTS(SELECT 1 FROM {new} WHERE organization_id=$1)", (organization,)):
                raise ValueError("target already has organization data")
            await self._execute(
                f"INSERT INTO {new} ({columns}) SELECT {columns} FROM {old} WHERE organization_id=$1", (organization,)
            )
        await self._compare_tables(organization, left, right, tables)

    async def _compare_tables(self, organization: UUID, left: str, right: str, tables: dict[str, Any]) -> None:
        for table in tables:
            columns = ", ".join(identifier(key) for key in tables[table]["columns"])
            old = f"SELECT {columns} FROM {identifier(left)}.{identifier(table)} WHERE organization_id=$1"
            new = f"SELECT {columns} FROM {identifier(right)}.{identifier(table)} WHERE organization_id=$1"
            if await self._fetchval(
                f"SELECT EXISTS(({old} EXCEPT ALL {new}) UNION ALL ({new} EXCEPT ALL {old}))", (organization,)
            ):
                raise ValueError("copied organization data differs")

    async def transfer_references(
        self, organization: UUID, installation: UUID, operation: UUID, source: PluginVersionCoreEntity,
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
        prior = await self.reference_gates(left, organization) if old else ()
        if old and (len(prior) != 1 or prior[0].organization_plugin_id != installation or (
            prior[0].state.current_state != "held" or prior[0].maintenance_operation_id != operation
        )):
            raise ValueError("source reference gate not held")
        existing = await self.reference_gates(right, organization)
        if existing and (len(existing) != 1 or existing[0].organization_plugin_id != installation
                         or existing[0].state.current_state != "held"):
            raise ValueError("unverified inactive destination")
        if verify_only and (not existing or existing[0].maintenance_operation_id != operation):
            raise ValueError("destination reference gate not held")
        scoped, copied = await self._reference_layout(left, right, old, new, proposed_roles, verify_only)
        if verify_only:
            await self._compare_tables(organization, left, right, copied)
            return
        await self._prepare_destination(organization, operation, right, scoped, occupied=bool(existing))
        await self._copy_verified_tables(organization, left, right, copied)
        epoch = max((gate.admission_epoch for gate in (*prior, *existing)), default=0) + 1
        await self._execute(
            f"""INSERT INTO {identifier(right)}.reference_admissions
                (id,organization_id,organization_plugin_id,reference_admission_state,maintenance_operation_id,
                 admission_epoch,created_at,updated_at) VALUES ($1,$2,$3,'held',$4,$5,$6,clock_timestamp())""",
            (prior[0].id if prior else uuid4(), organization, installation, operation, epoch,
             prior[0].created_at if prior else datetime.now().astimezone()),
        )

    async def _reference_layout(
        self, left: str, right: str, old: dict[str, tuple[str, ...]], new: dict[str, tuple[str, ...]],
        proposed_roles: tuple[str, ...], verify_only: bool,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        # Compare the actual SDK constraints and dictionaries against the installed, trusted manifest.
        template = "reference_check_" + uuid4().hex
        if not verify_only:
            path = await self._fetchval("SELECT current_setting('search_path')", ())
            await self._execute(f"CREATE SCHEMA {identifier(template)}")
            await self._execute(f"SET LOCAL search_path TO {identifier(template)}")
            for statement in reference_statements(proposed_roles):
                await self._execute(statement)
            await self._execute("SELECT set_config('search_path',$1,true)", (path,))
        layouts = await self._version_layouts((left, right, template))
        src = {r["relname"]: r for r in layouts if r["nspname"] == left}
        dst = {r["relname"]: r for r in layouts if r["nspname"] == right}
        trusted = {r["relname"]: r for r in layouts if r["nspname"] == template}
        business = src.keys() - old.keys()
        if not src or dst.keys() != business | new.keys() or not old.keys() <= src.keys() or business & new.keys():
            raise ValueError("incompatible reference layout")
        for table in src:
            if any(src[table][field] != dst[table][field] for field in ("layout", "constraints", "indexes")):
                raise ValueError("incompatible reference layout")
        if not verify_only:
            await self._compare_reference_template(left, right, template, dst, trusted, old, new)
            await self._execute(f"DROP SCHEMA {identifier(template)} CASCADE")
        scoped = {t: r for t, r in dst.items() if "organization_id" in r["writable"]}
        if not business <= scoped.keys():
            raise ValueError("unscoped business layout")
        copied = {t: r for t, r in scoped.items() if t in src and t != "reference_admissions"}
        return scoped, copied

    async def _compare_reference_template(
        self, left: str, right: str, template: str, dst: dict[str, Any], trusted: dict[str, Any],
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
                    if await self._fetchval(
                        f"SELECT EXISTS(({expected} EXCEPT ALL {current}) UNION ALL ({current} EXCEPT ALL {expected}))", (),
                    ):
                        raise ValueError("unverified SDK dictionary")

    async def _prepare_destination(
        self, organization: UUID, operation: UUID, right: str, scoped: dict[str, Any], *, occupied: bool,
    ) -> None:
        if occupied:
            # This backup remains private even if the switch or the subsequent admission check fails.
            backup = identifier("reference_backup_" + operation.hex)
            await self._execute(f"CREATE SCHEMA {backup}")
            await self._execute(f"REVOKE ALL ON SCHEMA {backup} FROM PUBLIC")
            todo, ordered = set(scoped), []
            while todo:
                table = next((t for t in sorted(todo) if todo.isdisjoint(scoped[t]["parents"])), None)
                if not table:
                    raise ValueError("unsupported reference layout")
                todo.remove(table)
                ordered.append(table)
                projection = ", ".join(identifier(c) for c in scoped[table]["columns"])
                await self._execute(
                    f"CREATE TABLE {backup}.{identifier(table)} AS SELECT {projection} FROM {identifier(right)}.{identifier(table)}"
                    " WHERE organization_id=$1", (organization,),
                )
            for table in reversed(ordered):
                await self._execute(f"DELETE FROM {identifier(right)}.{identifier(table)} WHERE organization_id=$1", (organization,))
        else:
            for table in scoped:
                if await self._fetchval(
                    f"SELECT EXISTS(SELECT 1 FROM {identifier(right)}.{identifier(table)} WHERE organization_id=$1)", (organization,),
                ):
                    raise ValueError("unverified populated destination")

    async def update(
        self,
        table: str,
        key: Mapping[str, Any],
        changes: Mapping[str, Any],
        changed_at: datetime,
        author: str | None,
        operation: str,
    ) -> None:
        """Close and reopen the selected period with only its versioned columns."""
        fields = {
            "plugin": "id,passport_id,name,title,description,owner_organization_id,state,created_at,updated_at",
            "plugin_version": "id,plugin_id,version,purl,sha256,core_range,state,reason,schema_name,database_user,"
            "deployed_at,checked_at,created_at,updated_at,history_actions,history_compare,service_key_hash",
            "organization_plugin": "organization_id,id,plugin_id,plugin_version_id,state,reason,installed_by,created_at,updated_at",
            "organization_journal_grants": "id,organization_id,organization_plugin_id,plugin_version_id,approved_by,ended_by,"
            "wheel_digest,generation,started_at,ended_at,created_at,updated_at",
        }[table]
        await self._close_version(table, key, changed_at, author, operation)
        sets = ", ".join(f"{column} = ${i}" for i, column in enumerate(changes, start=1))
        where = " AND ".join(f"{column} = ${i}" for i, column in enumerate(key, start=len(changes) + 1))
        row = await self._fetchrow(
            f"UPDATE {table} SET {sets} WHERE {where} RETURNING {fields}", (*changes.values(), *key.values())
        )
        if row is None:
            raise ValueError("registry row disappeared")
        await self._open_version(table, dict(row), changed_at, author, operation)

    @asynccontextmanager
    async def read_period(self, code: str, *, if_missing: CoreRefusalError | None = None) -> AsyncIterator[str]:
        """Hold one shared lifecycle guard only for the local snapshot."""
        async with self.transaction():
            await self.deployment_guard()
            owner = await self.gateway_organization(code)
            if not owner:
                # A plugin bearer must give the same refusal for unknown and foreign organizations.
                raise if_missing or OrganizationNotFoundError("not_found")
            await self.lifecycle_guard(owner.id, exclusive=False)
            yield owner.id

    async def reference_organization(self, organization: UUID) -> OrganizationCoreEntity | None:
        """Resolve an owner locator to the core's address before checking the active member."""
        row = await self._fetchrow("SELECT id::text,code FROM organization WHERE id=$1", (organization,))
        return OrganizationCoreEntity.partial(**row) if row else None

    async def gateway_organization(self, code: str) -> OrganizationCoreEntity | None:
        row = await self._fetchrow("SELECT id::text,code FROM organization WHERE code=$1", (code,))
        return OrganizationCoreEntity.partial(**row) if row else None

    async def active_member(self, organization: str, account: str) -> UserCoreEntity | None:
        """Read the open membership period, including its exact opening time."""
        row = await self._fetchrow(
            """SELECT u.id::text,u.is_admin,h.created_at,h.updated_at
               FROM "user" u JOIN user_versions h ON u.organization_id=h.organization_id AND u.id=h.id
                 AND h.valid_to_at IS NULL AND h.status=u.status AND h.is_admin=u.is_admin
                 AND h.valid_from_at=coalesce(u.updated_at,u.created_at)
               WHERE u.organization_id=$1::text::uuid AND u.account_id=$2::text::uuid AND u.status='active'""",
            (organization, account),
        )
        return UserCoreEntity.partial(**row) if row else None

    async def running(self, version: str, kind: str) -> PluginProcessCoreEntity | None:
        row = await self._fetchrow(
            "SELECT kind,address FROM plugin_process WHERE plugin_version_id=$1::text::uuid AND kind=$2",
            (version, kind),
        )
        return PluginProcessCoreEntity.partial(**row) if row else None

    async def keyed_release(self, digest: str) -> PluginVersionCoreEntity | None:
        row = await self._fetchrow("SELECT id::text FROM plugin_version WHERE service_key_hash=$1", (digest,))
        return PluginVersionCoreEntity.partial(**row) if row else None

    async def selections(self, organization: str, at: datetime | None = None) -> list[OrganizationPluginCoreEntity]:
        """Read one organization at a precise instant or match each current selection to its open period."""
        rows = await self._fetch(
            """WITH registry AS (
                 SELECT o.id,o.organization_id,o.plugin_id,o.plugin_version_id,o.state,h.created_at,h.updated_at,h.valid_from_at AS since
                 FROM organization_plugin o LEFT JOIN organization_plugin_versions h
                   ON h.organization_id=o.organization_id AND h.id=o.id AND h.plugin_version_id=o.plugin_version_id
                   AND h.state=o.state AND h.valid_to_at IS NULL
                 WHERE o.organization_id=$1::text::uuid AND $2::timestamptz IS NULL
                 UNION ALL
                 SELECT h.id,h.organization_id,h.plugin_id,h.plugin_version_id,h.state,h.created_at,h.updated_at,h.valid_from_at
                 FROM organization_plugin_versions h
                 WHERE h.organization_id=$1::text::uuid AND h.valid_from_at<=$2 AND (h.valid_to_at IS NULL OR h.valid_to_at>$2)
               )
               SELECT id::text,organization_id::text,plugin_id::text,plugin_version_id::text,state,created_at,updated_at,since
               FROM registry AS registry_period WHERE state<>'removed' ORDER BY id""",
            (organization, at),
        )
        return [
            OrganizationPluginCoreEntity.partial(
                id=r["id"],
                organization_id=r["organization_id"],
                plugin_id=r["plugin_id"],
                plugin_version_id=r["plugin_version_id"],
                state=OrganizationPluginLifecycle(r["state"]),
                **(
                    {"created_at": r["created_at"], "updated_at": r["updated_at"]}
                    if r["since"] is not None and r["since"] == (r["updated_at"] or r["created_at"])
                    else {}
                ),
            )
            for r in rows
        ]

    async def approval_facts(
        self,
        organization: str,
        attempt: str,
        started: datetime,
        subset: Literal["all", "approved_at_review", "approved_now", "same_generation"],
    ) -> list[OrganizationPluginCoreEntity]:
        """Filter the narrow core projection by the full installation period key."""
        clause = {
            "all": "",
            "approved_at_review": " AND approved_at_review",
            "approved_now": " AND approved_now",
            "same_generation": " AND same_generation",
        }[subset]
        rows = await self._fetch(
            """SELECT organization_id::text,organization_plugin_id::text AS id,plugin_version_id::text
               FROM installing_approvals_view WHERE organization_id=$1::text::uuid AND attempt_id=$2::text::uuid
               AND attempt_started_at=$3"""
            + clause,
            (organization, attempt, started),
        )
        return [OrganizationPluginCoreEntity.partial(**r) for r in rows]

    async def reference_owner_releases(
        self, organization: str | None, passports: list[str]
    ) -> list[PluginVersionCoreEntity]:
        """Read the visible active wheels of just the named owners in the locked publication inventory."""
        rows = await self._fetch(
            """SELECT v.id::text AS id, v.plugin_id::text AS plugin_id, p.passport_id, v.version, v.sha256
               FROM plugin p JOIN plugin_version v ON v.plugin_id = p.id
               WHERE p.passport_id = ANY($2::text[]) AND p.state = 'listed' AND v.state = 'active'
                 AND (p.owner_organization_id IS NULL OR p.owner_organization_id = $1::text::uuid)
               ORDER BY p.passport_id, v.id""",
            (organization, passports),
        )
        result = []
        for row in rows:
            plugin = PluginCoreEntity.partial(id=row["plugin_id"], passport_id=row["passport_id"])
            result.append(PluginVersionCoreEntity.partial(
                id=row["id"], plugin=AssociationOne(id=plugin.id, entity=plugin),
                version=row["version"], sha256=row["sha256"],
            ))
        return result

    async def releases(self, versions: list[str]) -> list[PluginVersionCoreEntity]:
        """Batch-load the linked declarations. Empty collections are loaded, including for older releases."""
        if not versions:
            return []
        rows = await self._fetch(
            """SELECT v.id::text,v.plugin_id::text,p.passport_id,p.name,p.title,v.version,v.sha256,v.state,v.core_range,
                      j.id AS protected,
                      (SELECT json_agg(json_build_object(
                           'id',t.id,'target_type',t.target_type,'contract_version',t.contract_version)
                           ORDER BY t.target_type)
                       FROM plugin_reference_targets t WHERE t.plugin_version_id=v.id) AS reference_targets,
                      (SELECT json_agg(json_build_object(
                           'id',u.id,'owner_passport_id',u.owner_passport_id,'target_type',u.target_type,
                           'source_type',u.source_type,'relation',u.relation,'contract_version',u.contract_version)
                           ORDER BY u.owner_passport_id,u.target_type,u.source_type,u.relation)
                       FROM plugin_reference_uses u WHERE u.plugin_version_id=v.id) AS reference_uses,
                      ARRAY(SELECT s.id FROM plugin_event_subscriptions s
                            WHERE s.plugin_version_id=v.id ORDER BY s.ordinal) AS subscription_ids,
                      ARRAY(SELECT s.writer_key FROM plugin_event_subscriptions s
                            WHERE s.plugin_version_id=v.id ORDER BY s.ordinal) AS subscription_writers
               FROM plugin_version v JOIN plugin p ON p.id=v.plugin_id
               LEFT JOIN plugin_event_journals j ON j.plugin_version_id=v.id AND j.scope='organization'
               WHERE v.id=ANY($1::text[]::uuid[]) ORDER BY p.passport_id""",
            (versions,),
        )
        required = await self._children(versions, PluginDependencyCoreEntity)
        optional = await self._children(versions, PluginOptionalDependencyCoreEntity)
        nodes = await self._children(versions, PluginNodeCoreEntity)
        result = []
        for row in rows:
            owner = PluginCoreEntity.partial(
                id=row["plugin_id"], passport_id=row["passport_id"], name=row["name"], title=row["title"]
            )
            key = row["id"]
            targets = tuple(
                PluginReferenceTargetCoreEntity.partial(
                    id=UUID(t["id"]), plugin_version=AssociationOne(id=key),
                    target_type=t["target_type"], contract_version=t["contract_version"],
                )
                for t in json.loads(row.get("reference_targets") or "[]")
            )
            uses = tuple(
                PluginReferenceUseCoreEntity.partial(
                    id=UUID(u["id"]), plugin_version=AssociationOne(id=key),
                    owner_passport_id=u["owner_passport_id"], target_type=u["target_type"],
                    source_type=u["source_type"], relation=u["relation"], contract_version=u["contract_version"],
                )
                for u in json.loads(row.get("reference_uses") or "[]")
            )
            # Selection planning needs only the direct writers. The full receiver contracts stay
            # in event_versions, where the caller has scoped the read to the affected releases.
            subscriptions = tuple(
                PluginEventSubscriptionCoreEntity.partial(id=identity, writer_key=writer)
                for identity, writer in zip(row.get("subscription_ids", ()), row.get("subscription_writers", ()), strict=True)
            )
            result.append(
                PluginVersionCoreEntity.partial(
                    id=key,
                    plugin=AssociationOne(id=owner.id, entity=owner),
                    version=row["version"],
                    sha256=row["sha256"],
                    state=PluginVersionLifecycle(row["state"]),
                    core_range=row["core_range"],
                    event_journals=CompositeMany(ids=(row["protected"],) if row["protected"] else ()),
                    event_subscriptions=CompositeMany(
                        ids=tuple(s.id for s in subscriptions), entities=subscriptions, entities_loaded=True,
                    ),
                    dependencies=required.get(key, CompositeMany(entities_loaded=True)),
                    optional_dependencies=optional.get(key, CompositeMany(entities_loaded=True)),
                    reference_targets=AssociationMany(
                        ids=tuple(t.id for t in targets), entities=targets, entities_loaded=True,
                    ),
                    reference_uses=AssociationMany(
                        ids=tuple(u.id for u in uses), entities=uses, entities_loaded=True,
                    ),
                    nodes=nodes.get(key, CompositeMany(entities_loaded=True)),
                )
            )
        return result

    async def _children[T: (PluginDependencyCoreEntity, PluginOptionalDependencyCoreEntity, PluginNodeCoreEntity)](
        self, versions: list[str], model: type[T]
    ) -> dict[str, CompositeMany[T]]:
        statements = {
            PluginDependencyCoreEntity: """SELECT id::text,plugin_version_id::text AS version_id,passport_id,version_range
                FROM plugin_dependency WHERE plugin_version_id=ANY($1::text[]::uuid[]) ORDER BY passport_id""",
            PluginOptionalDependencyCoreEntity: """SELECT id,plugin_version_id::text AS version_id,passport_id,provider_name,
                version_range,created_at,updated_at FROM plugin_optional_dependencies
                WHERE plugin_version_id=ANY($1::text[]::uuid[]) ORDER BY passport_id""",
            PluginNodeCoreEntity: """SELECT id::text,plugin_version_id::text AS version_id,full_name,parent,position,node_order,
                title,icon,page,each_source,each_key,roles,opens FROM plugin_node
                WHERE plugin_version_id=ANY($1::text[]::uuid[]) ORDER BY plugin_version_id,position""",
        }
        groups: dict[str, list[T]] = {}
        for row in await self._fetch(statements[model], (versions,)):
            data = dict(row)
            owner = data.pop("version_id")
            groups.setdefault(owner, []).append(model.partial(plugin_version=AssociationOne(id=owner), **data))
        return {
            key: CompositeMany(ids=tuple(item.id for item in values), entities=tuple(values))
            for key, values in groups.items()
        }
