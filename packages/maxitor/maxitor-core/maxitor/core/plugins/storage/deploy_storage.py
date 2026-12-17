# packages/maxitor/maxitor-core/maxitor/core/plugins/storage/deploy_storage.py
"""
DeployStorage — the installer's connection, as the role maxitor_installer: the schema plugins, and building a version.

Building a version is part of one transaction with writing its row: the database user with its SCRAM verifier, its
schema, the tables of its ``schema.yaml``, its keys to the core, its rights. A failure anywhere rolls back all of it,
so the database never holds half a version (FR-016).

The version's user gets ``USAGE`` on its schema, ``SELECT, INSERT, UPDATE, DELETE`` on its tables, membership of
``maxitor_plugin`` — which may execute the core's three functions — and nothing else (FR-024). The installer owns the
schema and the tables, so the plugin can never change them.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from maxitor.core.datamodel.platform.enabled_extension import EnabledExtension
from maxitor.core.datamodel.plugins.channel_enum_entity import ChannelEnumEntity
from maxitor.core.datamodel.plugins.event_installation import EventInstallationCoreEntity
from maxitor.core.datamodel.plugins.level_enum_entity import LevelEnumEntity
from maxitor.core.datamodel.plugins.plugin_event_capture import PluginEventCaptureCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_journal import PluginEventJournalCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_name import PluginEventNameCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_offer import PluginEventOfferCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_subscription import PluginEventSubscriptionCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_type import PluginEventTypeCoreEntity
from maxitor.core.datamodel.plugins.plugin_extension_requirement import PluginExtensionRequirementCoreEntity
from maxitor.core.plugins.ddl import build_statements, literal
from maxitor.core.plugins.entities import OrganizationPluginCoreEntity, PluginCoreEntity, PluginVersionCoreEntity
from maxitor.core.plugins.event_registry import declaration_rows
from maxitor.core.plugins.schema_name import schema_name_of
from maxitor.core.plugins.storage.plugin_event_storage import ENABLED_PERIODS
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor.core.schemas import CoreSchemas, identifier
from maxitor_plugin_sdk.plugin_schema import PluginSchema

from aoa.action_machine.domain import AssociationOne
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta

#: Connection key under which the installer's actions receive this storage.
DEPLOY_CONNECTION_KEY = "deploy"
#: How many connections one version's user may hold at once.
CONNECTION_LIMIT = 20


@dataclass(frozen=True)
class CoreKey:
    """A key from a plugin's table to a table of the core, from ``foreign-keys.yaml``, already checked."""

    table: str
    columns: tuple[str, ...]
    target: str
    references: tuple[str, ...]

    @property
    def name(self) -> str:
        """``xfk_`` and 16 characters of the declaration's hash: the same declaration, the same name."""
        text = f"{self.table}({','.join(self.columns)})->{self.target}({','.join(self.references)})"
        return "xfk_" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


@meta(description="The installer's connection: the schema plugins, and building a plugin version as maxitor_installer")
@entities(
    EventInstallationCoreEntity,
    PluginCoreEntity,
    PluginVersionCoreEntity,
    OrganizationPluginCoreEntity,
    PluginExtensionRequirementCoreEntity,
    EnabledExtension,
    PluginEventTypeCoreEntity,
    PluginEventOfferCoreEntity,
    PluginEventSubscriptionCoreEntity,
    PluginEventNameCoreEntity,
    PluginEventCaptureCoreEntity,
    PluginEventJournalCoreEntity,
    ChannelEnumEntity,
    LevelEnumEntity,
)
class DeployStorage(PluginsStorage):
    """
    AI-CORE-BEGIN
    ROLE: Build a plugin version inside the installer's transaction.
    CONTRACT: ``build_version`` runs inside the caller's transaction and builds everything of one version; the
        inherited writers move its rows.
    INVARIANTS: Every name enters SQL through ``identifier``; the password is never sent, only its verifier.
    AI-CORE-END
    """

    def __init__(self, *, schemas: CoreSchemas | None = None, **connection: Any) -> None:
        super().__init__(**connection)
        self._schemas = schemas or CoreSchemas()

    async def register_events(
        self, version_id: str, passport: dict[str, Any], contract: dict[str, Any] | None, at: datetime, operation: str
    ) -> None:
        """Write declarations with their history in the existing review transaction."""
        for table, row in declaration_rows(version_id, passport, contract, at):
            await self.insert(table, row, at, None, operation)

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
        await self._execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {schema} TO {role}", ())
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

    async def handover_installation(self, organization: UUID, installation: UUID) -> OrganizationPluginCoreEntity:
        row = await self._fetchrow(
            """SELECT id::text,organization_id::text,plugin_id::text,plugin_version_id::text,updated_at
               FROM organization_plugin WHERE organization_id=$1 AND id=$2 AND state='enabled'""",
            (organization, installation),
        )
        if not row:
            raise ValueError("installation unavailable")
        return OrganizationPluginCoreEntity.partial(**row)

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
        layouts = await self._fetch(
            """SELECT n.nspname,c.relname,array_agg(a.attname ORDER BY a.attnum) AS columns,array_agg(a.attname ORDER BY a.attnum)
                  FILTER (WHERE a.attgenerated='') AS writable,
                  array_agg(ROW(a.attname,a.atttypid,a.atttypmod,a.attgenerated,a.attnotnull)::text
                            ORDER BY a.attnum) AS layout,
                  ARRAY(SELECT f.relname FROM pg_constraint k JOIN pg_class f ON f.oid=k.confrelid
                        WHERE k.conrelid=c.oid AND k.contype='f' AND f.relnamespace=c.relnamespace
                          AND f.oid<>c.oid) AS parents
               FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid
               JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
               WHERE n.nspname IN ($1,$2) AND c.relkind='r' AND n.nspowner='maxitor_installer'::regrole
                 AND c.relowner=n.nspowner
               GROUP BY n.nspname,c.oid,c.relname""",
            (left, right),
        )
        tables = {r["relname"]: r for r in layouts if r["nspname"] == right}
        originals = {r["relname"]: r["layout"] for r in layouts if r["nspname"] == left}
        if not tables or originals != {key: r["layout"] for key, r in tables.items()}:
            raise ValueError("incompatible version layout")
        await self._copy_verified_tables(organization, left, right, tables)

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
        for table in tables:
            columns = ", ".join(identifier(key) for key in tables[table]["columns"])
            old = f"SELECT {columns} FROM {identifier(left)}.{identifier(table)} WHERE organization_id=$1"
            new = f"SELECT {columns} FROM {identifier(right)}.{identifier(table)} WHERE organization_id=$1"
            if await self._fetchval(
                f"SELECT EXISTS(({old} EXCEPT ALL {new}) UNION ALL ({new} EXCEPT ALL {old}))", (organization,)
            ):
                raise ValueError("copied organization data differs")
