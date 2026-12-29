"""Read the physical inventory on the registry connection holding the inspection snapshot."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING
from uuid import UUID

from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
from maxitor.core.plugins.ddl import literal
from maxitor.core.plugins.entities import (
    PluginCoreEntity,
    PluginVersionCoreEntity,
    PluginVersionLifecycle,
)
from maxitor.core.plugins.schema_name import schema_name_of
from maxitor.core.schemas import identifier

from aoa.action_machine.domain import AssociationOne

if TYPE_CHECKING:
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage


@asynccontextmanager
async def removal_snapshot(store: PluginRegistryStorage) -> AsyncIterator[None]:
    """Keep placement, history and physical evidence on one read-only snapshot."""
    async with store.transaction():
        await store._execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY", ())
        yield


async def removal_releases(store: PluginRegistryStorage, plugin: str) -> list[PluginVersionCoreEntity]:
    """Include withdrawn deployments and incomplete metadata for the owning plugin."""
    rows = await store._fetch(
        """SELECT p.id::text AS owner,p.name,p.passport_id,v.id::text,v.version,v.sha256,v.state,
                  v.schema_name,v.database_user,v.deployed_at
           FROM plugin_version v JOIN plugin p ON p.id=v.plugin_id
           WHERE p.id=$1::text::uuid AND (v.deployed_at IS NOT NULL OR v.schema_name IS NOT NULL
                  OR v.database_user IS NOT NULL) ORDER BY v.id""",
        (plugin,),
    )
    return [
        PluginVersionCoreEntity.partial(
            id=row["id"], version=row["version"], sha256=row["sha256"], state=PluginVersionLifecycle(row["state"]),
            schema_name=row["schema_name"], database_user=row["database_user"], deployed_at=row["deployed_at"],
            plugin=AssociationOne(id=row["owner"], entity=PluginCoreEntity.partial(
                id=row["owner"], name=row["name"], passport_id=row["passport_id"],
            )),
        )
        for row in rows
    ]


async def removal_layout(store: PluginRegistryStorage, release: UUID) -> tuple[RemovalTableCoreEntity, ...]:
    """Read catalog facts through the installer login, using the registered namespace and role."""
    rows = await store._fetch(
        """SELECT c.relname AS id,n.nspname AS namespace,
                  ARRAY(SELECT concat(
                              (SELECT string_agg(a.attname,',' ORDER BY k.pos)
                               FROM unnest(fk.conkey) WITH ORDINALITY AS k(num,pos)
                               JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum=k.num),
                              '->', parent.relname, ':',
                              (SELECT string_agg(a.attname,',' ORDER BY k.pos)
                               FROM unnest(fk.confkey) WITH ORDINALITY AS k(num,pos)
                               JOIN pg_attribute a ON a.attrelid=parent.oid AND a.attnum=k.num))
                        FROM pg_constraint fk JOIN pg_class parent ON parent.oid=fk.confrelid
                        WHERE fk.conrelid=c.oid AND fk.contype='f' AND parent.relnamespace=n.oid
                        ORDER BY 1) AS foreign_keys,
                  ARRAY(SELECT concat(
                              (SELECT string_agg(a.attname,',' ORDER BY k.pos)
                               FROM unnest(fk.conkey) WITH ORDINALITY AS k(num,pos)
                               JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum=k.num),
                              '->', parent.relname, ':',
                              (SELECT string_agg(a.attname,',' ORDER BY k.pos)
                               FROM unnest(fk.confkey) WITH ORDINALITY AS k(num,pos)
                               JOIN pg_attribute a ON a.attrelid=parent.oid AND a.attnum=k.num))
                        FROM pg_constraint fk JOIN pg_class parent ON parent.oid=fk.confrelid
                        WHERE fk.conrelid=c.oid AND fk.contype='f' AND parent.relnamespace<>n.oid
                        ORDER BY 1) AS core_keys,
                  ARRAY(SELECT a.attname FROM pg_attribute a WHERE a.attrelid=c.oid
                        AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum) AS columns,
                  ARRAY(SELECT typ.typname FROM pg_attribute a JOIN pg_type typ ON typ.oid=a.atttypid
                        WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
                        AND typ.typnamespace='pg_catalog'::regnamespace ORDER BY a.attnum) AS kinds,
                  ARRAY(SELECT a.attname FROM pg_attribute a
                        WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
                        AND NOT has_table_privilege(deployment.oid,c.oid,'UPDATE')
                        AND has_column_privilege(deployment.oid,c.oid,a.attnum,'UPDATE')
                        ORDER BY a.attname) AS update_columns,
                  ARRAY(SELECT a.attname FROM pg_index i
                        CROSS JOIN LATERAL unnest(i.indkey) WITH ORDINALITY AS k(num,pos)
                        JOIN pg_attribute a ON a.attrelid=i.indrelid AND a.attnum=k.num
                        WHERE i.indrelid=c.oid AND i.indisprimary AND k.pos<=i.indnkeyatts ORDER BY k.pos) AS primary_key,
                  ARRAY(SELECT DISTINCT parent.relname FROM pg_constraint fk
                        JOIN pg_class parent ON parent.oid=fk.confrelid
                        WHERE fk.conrelid=c.oid AND fk.contype='f' AND parent.relnamespace=n.oid
                        ORDER BY parent.relname) AS parents,
                  EXISTS(SELECT 1 FROM pg_index i WHERE i.indrelid=c.oid AND i.indisprimary AND i.indisvalid
                         AND i.indisready AND i.indpred IS NULL) AS indexed,
                  (c.relkind='r' AND n.nspowner='maxitor_installer'::regrole AND c.relowner=n.nspowner
                   AND deployment.rolcanlogin AND NOT deployment.rolsuper AND NOT deployment.rolcreaterole
                   AND pg_has_role(deployment.oid,'maxitor_plugin','MEMBER')
                   AND has_schema_privilege(deployment.oid,n.oid,'USAGE')) AS owned,
                  (NOT c.relrowsecurity AND NOT c.relispartition AND NOT c.relhassubclass
                   AND NOT EXISTS(SELECT 1 FROM pg_trigger tr WHERE tr.tgrelid=c.oid AND NOT tr.tgisinternal)
                   AND NOT EXISTS(SELECT 1 FROM pg_constraint fk JOIN pg_class parent ON parent.oid=fk.confrelid
                                  JOIN pg_namespace pn ON pn.oid=parent.relnamespace
                                  WHERE fk.conrelid=c.oid AND fk.contype='f' AND pn.oid<>n.oid
                                  AND (pn.nspname<>$2 OR fk.confdeltype<>'r' OR NOT fk.convalidated))
                   AND NOT EXISTS(SELECT 1 FROM pg_constraint fk JOIN pg_class child ON child.oid=fk.conrelid
                                  WHERE fk.confrelid=c.oid AND fk.contype='f'
                                  AND (child.relnamespace<>n.oid OR fk.confdeltype NOT IN ('a','r')
                                       OR NOT fk.convalidated))) AS restricted,
                  ARRAY(SELECT privilege FROM unnest(ARRAY['DELETE','INSERT','SELECT','TRUNCATE','UPDATE']) privilege
                        WHERE has_table_privilege(deployment.oid,c.oid,privilege) ORDER BY privilege) AS rights,
                  ARRAY(SELECT concat_ws(':',a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull,
                                         a.attgenerated,has_column_privilege(deployment.oid,c.oid,a.attnum,'UPDATE'))
                        FROM pg_attribute a WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum)
                  || ARRAY(SELECT pg_get_constraintdef(k.oid) FROM pg_constraint k
                           WHERE k.conrelid=c.oid ORDER BY k.conname)
                  || ARRAY(SELECT pg_get_indexdef(i.indexrelid) FROM pg_index i
                           WHERE i.indrelid=c.oid AND i.indisvalid ORDER BY 1) AS definition,
                  NOT EXISTS(
                      SELECT 1 FROM pg_constraint fk WHERE fk.contype='f' AND fk.confrelid=c.oid
                      AND NOT EXISTS(SELECT 1 FROM pg_index ix WHERE ix.indrelid=fk.conrelid
                                     AND ix.indisvalid AND ix.indisready AND ix.indpred IS NULL
                                     AND ix.indkey[0]=fk.conkey[1])) AS foreign_access
           FROM plugin_version v
           JOIN pg_namespace n ON n.nspname=v.schema_name
           JOIN pg_roles deployment ON deployment.rolname=v.database_user
           JOIN pg_class c ON c.relnamespace=n.oid AND c.relkind IN ('r','p','f','m','v')
           WHERE current_user='maxitor_installer' AND v.id=$1 ORDER BY c.relname""",
        (release, store._schemas.organization),
    )
    return tuple(RemovalTableCoreEntity(**row) for row in rows)


async def populated_tables(
    store: PluginRegistryStorage, organization: UUID, release: PluginVersionCoreEntity, tables: tuple[str, ...]
) -> list[RemovalTableCoreEntity]:
    """Probe one organization in each reviewed table without returning its rows."""
    if not tables:
        return []
    namespace = release.schema_name
    owner = release.plugin.entity
    if owner is None or not namespace or namespace != schema_name_of(owner.name, release.version):
        raise ValueError("unverified release namespace")
    probes = [
        f"SELECT {literal(name)}::text AS id WHERE EXISTS (SELECT 1 FROM "
        f"{identifier(namespace)}.{identifier(name)} WHERE organization_id=$1)"
        for name in tables
    ]
    rows = await store._fetch(" UNION ALL ".join(probes), (organization,))
    return [RemovalTableCoreEntity.partial(id=row["id"]) for row in rows]
