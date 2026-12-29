"""Single PostgreSQL owner for registry review, lifecycle transitions and prepared releases."""

from __future__ import annotations

import asyncio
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
from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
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
    PluginRemovalScopeCoreEntity,
    PluginVersionCoreEntity,
    PluginVersionLifecycle,
)
from maxitor.core.plugins.event_registry import declaration_rows
from maxitor.core.plugins.removal_target import RemovalTarget
from maxitor.core.plugins.schema_name import schema_name_of
from maxitor.core.plugins.storage import registry_handover
from maxitor.core.plugins.storage.deploy_storage import CONNECTION_LIMIT, CoreKey
from maxitor.core.plugins.storage.plugin_event_storage import ENABLED_PERIODS, PluginEventStorage
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import REGISTRY_ENTITIES, PluginRegistryStorageWrapper
from maxitor.core.plugins.storage.plugins_storage import PLUGIN_VERSIONED, PluginsStorage
from maxitor.core.plugins.tree_builder import Node
from maxitor.core.plugins.wheel import WheelContents
from maxitor.core.schemas import CoreSchemas, identifier
from maxitor.core.storage.core_storage import CoreStorage
from maxitor.core.storage.deployment_guard import DEPLOYMENT_LOCK
from maxitor.core.storage.organization_lifecycle_guard import LIFECYCLE_LOCK
from maxitor_plugin_sdk.plugin_schema import PluginSchema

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
        self, *, schemas: CoreSchemas | None = None, selection_link: Path | None = None,
        removal_dsn: str | None = None, **connection: Any
    ) -> None:
        super().__init__(**connection)
        self._schemas = schemas or CoreSchemas()
        self._selection_link = selection_link
        self._removal_dsn = removal_dsn or connection.get("connection_params")
        self._worker_backend: tuple[int, str] | None = None
        self._removal_owner: tuple[UUID, UUID, tuple[UUID, ...], int] | None = None

    @classmethod
    def get_wrapper_class(cls) -> type[PluginRegistryStorageWrapper]:
        return PluginRegistryStorageWrapper

    # Share the existing statements, never a storage instance, transaction or connection.
    activate_references = registry_handover.activate_references
    reference_versions = registry_handover.reference_versions
    reference_gates = registry_handover.reference_gates
    lock_reference_gate = registry_handover.lock_reference_gate
    close_reference_gate = registry_handover.close_reference_gate
    open_reference_gate = registry_handover.open_reference_gate
    copy_organization = registry_handover.copy_organization
    transfer_references = registry_handover.transfer_references
    _subscription = staticmethod(PluginEventStorage._subscription)
    lock = CoreStorage.lock
    insert = CoreStorage.insert
    _open_version = CoreStorage._open_version
    _close_version = CoreStorage._close_version
    in_transaction = CoreStorage.in_transaction
    organization_for = CoreStorage.organization_for
    event_installations = PluginEventStorage.event_installations
    unsettled_event_losses = PluginEventStorage.unsettled_event_losses
    removal_event_losses = PluginEventStorage.removal_event_losses
    removed_event_recipients = PluginEventStorage.removed_event_recipients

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

    @property
    def removal_pid(self) -> int:
        """Identify the exact backend holding the admission keys for the private reader."""
        owner = self._removal_owner
        if not owner or self._require_connection().get_server_pid() != owner[3]:
            raise ValueError("unbound removal backend")
        return owner[3]

    @asynccontextmanager
    async def removal_session(
        self, organization: UUID, operation: UUID, installations: tuple[UUID, ...], *, timeout: float = 4,
    ) -> AsyncIterator[PluginRegistryStorage]:
        """Pin one fresh, unpooled session across private reads and the final transaction."""
        if not self._removal_dsn or len(set(installations)) != len(installations) or self._removal_owner:
            raise ValueError("invalid removal binding")
        keys = tuple(sorted(installations))
        session = PluginRegistryStorage(
            connection_params=self._removal_dsn, schemas=self._schemas, selection_link=self._selection_link,
        )
        identities = [f"admission:{organization}:{key}" for key in keys]
        identities.append(f"removal:{organization}:{operation}")
        try:
            async with asyncio.timeout(timeout):
                await session.open()
                conn = session._require_connection()
                await conn.execute(f"SET search_path TO {self._schemas.search_path('plugins')}")
                await conn.execute("SELECT pg_advisory_lock_shared($1,$2)", *DEPLOYMENT_LOCK)
                await conn.execute("SELECT pg_advisory_lock($1,hashtext($2))", LIFECYCLE_LOCK, str(organization))
                for identity in identities:
                    await conn.execute("SELECT pg_advisory_lock(hashtextextended($1,0))", identity)
                session._removal_owner = (organization, operation, keys, conn.get_server_pid())
            try:
                yield session
            finally:
                session._removal_owner = None
                if not conn.is_closed() and not conn.is_in_transaction():
                    for identity in reversed(identities):
                        await conn.execute("SELECT pg_advisory_unlock(hashtextextended($1,0))", identity)
                    await conn.execute("SELECT pg_advisory_unlock($1,hashtext($2))", LIFECYCLE_LOCK, str(organization))
                    await conn.execute("SELECT pg_advisory_unlock_shared($1,$2)", *DEPLOYMENT_LOCK)
        finally:
            # Closing the dedicated backend also releases a partial acquisition on timeout.
            await session.close()

    async def verify_removal_guards(
        self, organization: UUID, operation: UUID, installations: tuple[UUID, ...], pid: int,
    ) -> None:
        """Check all caller-owned keys on this database before admitting an irreversible transition."""
        identities = [f"admission:{organization}:{key}" for key in installations]
        identities.append(f"removal:{organization}:{operation}")
        verified = await self._fetchval(
            """WITH held AS (
                 SELECT classid::bigint AS hi,objid::bigint AS lo,objsubid,mode FROM pg_locks
                 WHERE pid=$6 AND locktype='advisory' AND granted
                   AND database=(SELECT oid FROM pg_database WHERE datname=current_database())
               )
               SELECT EXISTS(SELECT FROM held WHERE objsubid=2 AND hi=$1 AND lo=$2 AND mode='ShareLock')
                 AND EXISTS(SELECT FROM held WHERE objsubid=2 AND hi=$3 AND lo=(hashtext($4)::bigint & 4294967295)
                             AND mode='ExclusiveLock')
                 AND NOT EXISTS (
                   SELECT FROM unnest($5::text[]) k WHERE NOT EXISTS (
                     SELECT FROM held WHERE objsubid=1 AND mode='ExclusiveLock'
                       AND hi=((hashtextextended(k,0) >> 32) & 4294967295)
                       AND lo=(hashtextextended(k,0) & 4294967295)))""",
            (*DEPLOYMENT_LOCK, LIFECYCLE_LOCK, str(organization), identities, pid),
        )
        if not verified:
            raise ValueError("lost removal guards")

    @asynccontextmanager
    async def removal_transaction(
        self, organization: UUID, operation: UUID, installations: tuple[UUID, ...], *, timeout: float = 4,
    ) -> AsyncIterator[datetime]:
        """Recheck the session locks and acquire the ordinary organization write lock last."""
        if self._removal_owner != (organization, operation, tuple(sorted(installations)), self.removal_pid):
            raise ValueError("changed removal participants")
        conn = self._require_connection()
        if conn.is_in_transaction():
            raise ValueError("nested removal transaction")
        async with self.transaction():
            async with asyncio.timeout(timeout):
                await self.verify_removal_guards(organization, operation, installations, self.removal_pid)
                changed = await self.organization_lock(str(organization))
            yield changed
            if self._require_connection() is not conn or self.removal_pid != conn.get_server_pid():
                raise ValueError("changed removal backend")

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

    async def access_periods(self, organization: UUID) -> list[OrganizationPluginCoreEntity]:
        """Read the opening interval of each enabled installation and one predecessor per removed plugin."""
        rows = await self._fetch(
            ENABLED_PERIODS + """
                SELECT h.id::text, h.plugin_id::text, h.state, h.valid_from_at
                FROM starts s JOIN organization_plugin_versions h
                  ON h.organization_id=$1 AND h.id=s.id AND h.valid_from_at=s.since
                UNION ALL
                SELECT DISTINCT ON (o.plugin_id) o.id::text, o.plugin_id::text, o.state, NULL::timestamptz
                FROM organization_plugin o WHERE o.organization_id=$1 AND o.state='removed'
            """,
            (organization,),
        )
        return [
            OrganizationPluginCoreEntity.partial(
                id=row["id"], plugin_id=row["plugin_id"], state=OrganizationPluginLifecycle(row["state"]),
                **({"valid_from_at": row["valid_from_at"]} if row["valid_from_at"] is not None else {}),
            )
            for row in rows
        ]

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

    async def preceding_installations(
        self, organization: UUID, plugin: str, installation: UUID
    ) -> list[OrganizationPluginCoreEntity]:
        """Include prior removals, failed Drops and any competing owner for the exact organization."""
        rows = await self._fetch(
            """SELECT id::text,state,created_at,updated_at FROM organization_plugin
               WHERE organization_id=$1 AND plugin_id=$2::text::uuid AND id<>$3 ORDER BY created_at,id""",
            (organization, plugin, installation),
        )
        return [
            OrganizationPluginCoreEntity.partial(
                id=row["id"], state=OrganizationPluginLifecycle(row["state"]),
                created_at=row["created_at"], updated_at=row["updated_at"],
            )
            for row in rows
        ]

    @asynccontextmanager
    async def removal_snapshot(self) -> AsyncIterator[None]:
        """Keep placement, history and physical evidence on one read-only snapshot."""
        async with self.transaction():
            await self._execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY", ())
            yield

    async def removal_releases(self, plugin: str) -> list[PluginVersionCoreEntity]:
        """Include withdrawn deployments and incomplete metadata for the owning plugin."""
        rows = await self._fetch(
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

    async def removal_layout(self, release: UUID) -> tuple[RemovalTableCoreEntity, ...]:
        """Read catalog facts through the installer login, using the registered namespace and role."""
        rows = await self._fetch(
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
            (release, self._schemas.organization),
        )
        return tuple(RemovalTableCoreEntity(**row) for row in rows)

    async def populated_tables(
        self, organization: UUID, release: PluginVersionCoreEntity, tables: tuple[str, ...]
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
        rows = await self._fetch(" UNION ALL ".join(probes), (organization,))
        return [RemovalTableCoreEntity.partial(id=row["id"]) for row in rows]

    async def removal_candidates(self) -> list[OrganizationPluginCoreEntity]:
        """List unfinished work without a claim or a durable polling cursor."""
        rows = await self._fetch(
            """SELECT id::text,organization_id::text,plugin_id::text,plugin_version_id::text
               FROM organization_plugin WHERE state='removing' ORDER BY updated_at,id""", (),
        )
        return [OrganizationPluginCoreEntity.partial(**row) for row in rows]

    async def removal_passports(self, plugins: tuple[UUID, ...]) -> list[PluginCoreEntity]:
        rows = await self._fetch(
            "SELECT id::text,passport_id FROM plugin WHERE id=ANY($1::uuid[])", (plugins,),
        )
        return [PluginCoreEntity.partial(**row) for row in rows]

    @asynccontextmanager
    async def removal_claim(self, organization: UUID, plugin: UUID) -> AsyncIterator[PluginRegistryStorage | None]:
        """Use an unpooled per-call connection. Its session, not a row, owns the pair across commits."""
        if self._pool is not None or self._worker_backend is not None:
            raise ValueError("removal requires a dedicated connection")
        await self.open()
        conn = self._require_connection()
        if conn.is_in_transaction():
            raise ValueError("removal cannot inherit an open transaction")
        key = f"plugin-removal:{organization}:{plugin}"
        try:
            await self._execute(f"SET search_path TO {self._schemas.search_path('plugins')}", ())
            if not await self.try_hold(key):
                yield None
                return
            self._worker_backend = (conn.get_server_pid(), key)
            try:
                yield self
            finally:
                self._worker_backend = None
                if not conn.is_closed() and not conn.is_in_transaction() and self._require_connection() is conn:
                    await self.release(key, verify=True)
        except BaseException:
            # Close even if cancellation raced the lock acknowledgement or the unlock failed.
            if not conn.is_closed():
                conn.terminate()
            raise

    async def verify_worker_claim(self) -> None:
        """A live connection alone is insufficient if a session-level hold was released."""
        conn = self._require_connection()
        owner = self._worker_backend
        if not owner or conn.is_closed() or owner[0] != conn.get_server_pid():
            raise ValueError("missing removal claim")
        held = await self._fetchval(
            """SELECT EXISTS (
                 SELECT 1 FROM pg_locks WHERE locktype='advisory' AND granted AND mode='ExclusiveLock'
                   AND pid=pg_backend_pid() AND database=(SELECT oid FROM pg_database WHERE datname=current_database())
                   AND objsubid=1 AND classid::bigint=((hashtext($1)::bigint >> 32) & 4294967295)
                   AND objid::bigint=(hashtext($1)::bigint & 4294967295)
               )""", (owner[1],),
        )
        if held is not True:
            raise ValueError("lost removal claim")

    @asynccontextmanager
    async def claim_transaction(self) -> AsyncIterator[None]:
        """Never replace a lost claim by acquiring another connection inside a running job."""
        conn = self._require_connection()
        if conn.is_closed() or conn.is_in_transaction():
            raise ValueError("missing removal claim")
        async with self.transaction():
            await self.verify_worker_claim()
            yield
            if self._require_connection() is not conn:
                raise ValueError("lost removal claim")
            await self.verify_worker_claim()

    async def record_removal(
        self, target: RemovalTarget, at: datetime, operation: str, *, complete: bool = False,
    ) -> None:
        """Write a system version. Only a verified finalization changes state."""
        values: dict[str, Any] = {"updated_at": at}
        if complete:
            values.update(state="removed", reason=None)
        await self.update(
            "organization_plugin",
            {"organization_id": str(target.organization), "id": str(target.installation)},
            values, at, None, operation,
        )

    async def lock_removal(self, organization: UUID) -> datetime:
        """Acquire the transaction-scoped deployment and organization guards in lifecycle order."""
        await self.deployment_guard(organization=str(organization))
        return await self.organization_lock(str(organization))

    @staticmethod
    def removal_batch_sql(table: RemovalTableCoreEntity) -> str:
        """Bind only the tenant and the limit. The validated catalog supplies the complete key."""
        if not table.namespace or not table.primary_key or table.primary_key[0] != "organization_id":
            raise ValueError("unscoped removal table")
        relation = f"{identifier(table.namespace)}.{identifier(table.id)}"
        keys = tuple(identifier(key) for key in table.primary_key)
        columns = ", ".join(keys)
        predicate = " AND ".join(f"t.{key}=k.{key}" for key in keys)
        return (
            f"WITH keys AS MATERIALIZED (SELECT {columns} FROM {relation} WHERE organization_id=$1 "
            f"ORDER BY {columns} LIMIT $2 FOR UPDATE), "
            f"deleted AS (DELETE FROM {relation} t USING keys k WHERE t.organization_id=$1 AND {predicate} RETURNING 1) "
            "SELECT (SELECT count(*) FROM keys) AS selected, (SELECT count(*) FROM deleted) AS deleted"
        )

    async def delete_removal_rows(self, organization: UUID, table: RemovalTableCoreEntity, limit: int) -> int:
        """Delete at most one batch inside the installer's current transaction."""
        if limit < 1 or not self._require_connection().is_in_transaction():
            raise ValueError("bounded removal transaction required")
        row = await self._fetchrow(self.removal_batch_sql(table), (organization, limit))
        if not row or row["selected"] != row["deleted"] or not 0 < row["deleted"] <= limit:
            raise ValueError("inconsistent removal count")
        return int(row["deleted"])

    async def has_removal_rows(self, organization: UUID, table: RemovalTableCoreEntity) -> bool:
        """Check the verified organization-leading index without enumerating rows."""
        relation = f"{identifier(table.namespace)}.{identifier(table.id)}"
        present = await self._fetchval(f"SELECT EXISTS (SELECT 1 FROM {relation} WHERE organization_id=$1)", (organization,))
        if not isinstance(present, bool):
            raise ValueError("incomplete removal probe")
        return present

    async def count_removal_rows(self, organization: UUID, tables: tuple[RemovalTableCoreEntity, ...]) -> int:
        """Read a complete count from the caller's consistent snapshot. Empty verified sets contribute zero."""
        total = 0
        for table in tables:
            relation = f"{identifier(table.namespace)}.{identifier(table.id)}"
            amount = await self._fetchval(f"SELECT count(*) FROM {relation} WHERE organization_id=$1", (organization,))
            if not isinstance(amount, int) or isinstance(amount, bool) or amount < 0:
                raise ValueError("incomplete removal count")
            total += amount
        return total

    async def removal_installation(
        self, organization: UUID, installation: UUID
    ) -> OrganizationPluginCoreEntity | None:
        """Resolve the exact installation, including disabled, in-progress and historical rows."""
        row = await self._fetchrow(
            """SELECT id::text,organization_id::text,plugin_id::text,plugin_version_id::text,
                      state,installed_by::text,created_at,updated_at
               FROM organization_plugin WHERE organization_id=$1 AND id=$2""",
            (organization, installation),
        )
        if row is None:
            return None
        return OrganizationPluginCoreEntity.partial(
            id=row["id"], organization_id=row["organization_id"], plugin_id=row["plugin_id"],
            plugin_version_id=row["plugin_version_id"], state=OrganizationPluginLifecycle(row["state"]),
            installed_by=row["installed_by"], created_at=row["created_at"], updated_at=row["updated_at"],
        )

    async def installation_intervals(
        self, organization: UUID, installation: UUID
    ) -> list[OrganizationPluginCoreEntity]:
        """Keep every interval, including repeated selections of the same release."""
        rows = await self._fetch(
            """SELECT id::text,organization_id::text,plugin_id::text,plugin_version_id::text,state,
                      installed_by::text,created_at,updated_at,valid_from_at,valid_to_at,operation,author_id::text
               FROM organization_plugin_versions
               WHERE organization_id=$1 AND id=$2 ORDER BY valid_from_at""",
            (organization, installation),
        )
        return [
            OrganizationPluginCoreEntity.partial(
                id=row["id"], organization_id=row["organization_id"], plugin_id=row["plugin_id"],
                plugin_version_id=row["plugin_version_id"], state=OrganizationPluginLifecycle(row["state"]),
                installed_by=row["installed_by"], created_at=row["created_at"], updated_at=row["updated_at"],
                valid_from_at=row["valid_from_at"], valid_to_at=row["valid_to_at"], operation=row["operation"],
                author=AssociationOne(id=row["author_id"]) if row["author_id"] is not None else None,
            )
            for row in rows
        ]

    async def removal_scopes(
        self, organization: UUID, installation: UUID
    ) -> list[PluginRemovalScopeCoreEntity]:
        """Return the accepted set separately from the mutable marketplace selection."""
        rows = await self._fetch(
            """SELECT id,organization_id,organization_plugin_id,plugin_version_id,
                      wheel_digest,layout_digest,created_at,updated_at
               FROM plugin_removal_scopes WHERE organization_id=$1 AND organization_plugin_id=$2
               ORDER BY plugin_version_id""",
            (organization, installation),
        )
        return [
            PluginRemovalScopeCoreEntity(
                id=row["id"], organization_id=row["organization_id"],
                installation=AssociationOne(id=str(row["organization_plugin_id"])),
                plugin_version=AssociationOne(id=str(row["plugin_version_id"])),
                wheel_digest=row["wheel_digest"], layout_digest=row["layout_digest"],
                created_at=row["created_at"], updated_at=row["updated_at"],
            )
            for row in rows
        ]

    async def insert_removal_scope(self, scope: PluginRemovalScopeCoreEntity) -> None:
        """Append one verified release on the caller's acceptance transaction."""
        await self._execute(
            """INSERT INTO plugin_removal_scopes
                  (id,organization_id,organization_plugin_id,plugin_version_id,wheel_digest,layout_digest,created_at)
               VALUES ($1,$2,$3,$4,$5,$6,$7)""",
            (scope.id, scope.organization_id, UUID(str(scope.installation.id)), UUID(str(scope.plugin_version.id)),
             scope.wheel_digest, scope.layout_digest, scope.created_at),
        )

    async def handover_installation(self, organization: UUID, installation: UUID) -> OrganizationPluginCoreEntity:
        row = await self._fetchrow(
            """SELECT id::text,organization_id::text,plugin_id::text,plugin_version_id::text,updated_at,state
               FROM organization_plugin WHERE organization_id=$1 AND id=$2 AND state='enabled'""",
            (organization, installation),
        )
        if not row:
            raise ValueError("installation unavailable")
        return OrganizationPluginCoreEntity.partial(**{**row, "state": OrganizationPluginLifecycle(row["state"])})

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
