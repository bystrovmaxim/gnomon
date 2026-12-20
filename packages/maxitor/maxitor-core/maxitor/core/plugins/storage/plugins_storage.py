# packages/maxitor/maxitor-core/maxitor/core/plugins/storage/plugins_storage.py
"""
PluginsStorage — the schema plugins: the marketplace and the plugins of each organization.

═══════════════════════════════════════════════════════════════════════════════
VERSIONED STORAGE
═══════════════════════════════════════════════════════════════════════════════
The same mechanics as the core's storage: one transaction, a lock, one change time, the row and its version. A
plugin and everything of its versions change under the plugin's lock (``plugin:<id>``); a plugin in an
organization under the organization's lock (``organization:<id>``), shared with the core's tables of that
organization.

The core's web process connects as ``maxitor_core``; the installer as ``maxitor_installer``, which may read and
write these tables and nothing else of the core. No SQL names a schema: the role's search_path finds the tables.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterable, Mapping
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, cast
from uuid import UUID

from maxitor.core.datamodel.platform.enabled_extension import EnabledExtension
from maxitor.core.datamodel.platform.event_service_key import EventServiceKeyCoreEntity
from maxitor.core.datamodel.plugins.channel_enum_entity import ChannelEnumEntity
from maxitor.core.datamodel.plugins.event_installation import EventInstallationCoreEntity
from maxitor.core.datamodel.plugins.level_enum_entity import LevelEnumEntity
from maxitor.core.datamodel.plugins.organization_journal_grant import OrganizationJournalGrantCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_capture import PluginEventCaptureCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_journal import PluginEventJournalCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_name import PluginEventNameCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_offer import PluginEventOfferCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_period_core_entity import PluginEventPeriodCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_subscription import PluginEventSubscriptionCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_type import PluginEventTypeCoreEntity
from maxitor.core.datamodel.plugins.plugin_extension_requirement import PluginExtensionRequirementCoreEntity
from maxitor.core.datamodel.plugins.plugin_optional_dependency_core_entity import PluginOptionalDependencyCoreEntity
from maxitor.core.entities import OrganizationCoreEntity
from maxitor.core.extensions.selection import selected
from maxitor.core.plugins.entities import (
    FrontendGenerationCoreEntity,
    OrganizationPluginCoreEntity,
    OrganizationPluginLifecycle,
    PluginBuildCoreEntity,
    PluginCoreEntity,
    PluginDependencyCoreEntity,
    PluginNodeCoreEntity,
    PluginProcessCoreEntity,
    PluginVersionCoreEntity,
    PluginVersionLifecycle,
)
from maxitor.core.plugins.event_inventory import inventory_sql
from maxitor.core.plugins.storage.plugin_event_storage import PluginEventStorage
from maxitor.core.storage.core_storage import VERSIONED
from maxitor.core.storage.deployment_guard import shared
from maxitor.core.storage.organization_lifecycle_guard import lifecycle_lock
from maxitor_plugin_sdk.events.journal_policy import approved
from maxitor_plugin_sdk.extensions.release import Release as ExtensionRelease

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, CompositeMany
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.sql.sql_storage_wrapper import SqlStorageWrapper

if TYPE_CHECKING:
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage

#: Connection key under which actions receive this storage.
PLUGINS_CONNECTION_KEY = "plugins"

#: The version tables of the schema plugins, beside the core's.
PLUGIN_VERSIONED: Mapping[str, tuple[str, tuple[str, ...]]] = {
    **VERSIONED,
    "plugin": ("plugin_versions", ("id",)),
    "plugin_version": ("plugin_version_versions", ("id",)),
    "plugin_extension_requirements": ("plugin_extension_requirement_versions", ("id",)),
    "plugin_event_types": ("plugin_event_type_versions", ("id",)),
    "plugin_event_offers": ("plugin_event_offer_versions", ("id",)),
    "plugin_event_subscriptions": ("plugin_event_subscription_versions", ("id",)),
    "plugin_event_names": ("plugin_event_name_versions", ("id",)),
    "plugin_event_channels": ("plugin_event_channel_versions", ("id",)),
    "plugin_event_levels": ("plugin_event_level_versions", ("id",)),
    "plugin_event_captures": ("plugin_event_capture_versions", ("id",)),
    "plugin_event_journals": ("plugin_event_journal_versions", ("id",)),
    "organization_journal_grants": ("organization_journal_grant_versions", ("id",)),
    "plugin_dependency": ("plugin_dependency_versions", ("id",)),
    "plugin_node": ("plugin_node_versions", ("id",)),
    "organization_plugin": ("organization_plugin_versions", ("organization_id", "id")),
}

#: A version's numbers as a sortable array, highest version first in ORDER BY ... DESC.
_VERSION_ORDER = "string_to_array(v.version, '.')::int[]"

#: The active version of each listed plugin an organization may see: public or its own.
_OFFERED = f"""
SELECT DISTINCT ON (p.id)
    p.id::text AS plugin_id, p.passport_id, p.name, p.title, p.description,
    p.owner_organization_id::text AS owner_organization_id,
    v.id::text AS version_id, v.version, v.purl, v.sha256, v.core_range, v.schema_name, v.database_user
FROM plugin p JOIN plugin_version v ON v.plugin_id = p.id
WHERE p.state = 'listed' AND v.state = 'active'
    AND (p.owner_organization_id IS NULL OR p.owner_organization_id = $1::text::uuid)
ORDER BY p.id, {_VERSION_ORDER} DESC
"""

#: The words a search looks through, and the condition that matches them.
_MATCH = (
    "($2 = '' OR p.title ILIKE $2 ESCAPE '\\' OR p.name ILIKE $2 ESCAPE '\\'"
    " OR p.passport_id ILIKE $2 ESCAPE '\\' OR p.description ILIKE $2 ESCAPE '\\')"
)


def _loaded[T: BaseCoreEntity](items: Iterable[T]) -> CompositeMany[T]:
    children = tuple(items)
    return CompositeMany(ids=tuple(child.id for child in children), entities=children)


def like_pattern(query: str) -> str:
    """``query`` as an ILIKE pattern that matches it anywhere, its ``%``, ``_`` and ``\\`` taken literally."""
    text = query.strip()
    if not text:
        return ""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@meta(description="The schema plugins: the marketplace and the plugins of each organization")
@entities(
    EventInstallationCoreEntity, EventServiceKeyCoreEntity,
    OrganizationCoreEntity,
    PluginEventTypeCoreEntity,
    PluginEventOfferCoreEntity,
    PluginEventPeriodCoreEntity,
    PluginEventSubscriptionCoreEntity,
    PluginEventNameCoreEntity,
    PluginEventCaptureCoreEntity,
    PluginEventJournalCoreEntity,
    OrganizationJournalGrantCoreEntity,
    ChannelEnumEntity,
    LevelEnumEntity,
    PluginCoreEntity,
    PluginVersionCoreEntity,
    PluginExtensionRequirementCoreEntity,
    EnabledExtension,
    PluginDependencyCoreEntity,
    PluginOptionalDependencyCoreEntity,
    PluginNodeCoreEntity,
    OrganizationPluginCoreEntity,
    PluginProcessCoreEntity,
    PluginBuildCoreEntity,
    FrontendGenerationCoreEntity,
)
class PluginsStorage(PluginEventStorage):
    """
    AI-CORE-BEGIN
    ROLE: Every read and write of the marketplace and of the plugins of an organization.
    CONTRACT: ``plugin_lock`` and ``organization_lock`` take the lock and answer the change time; the core's
        ``insert`` and ``update`` write a row with its version; the readers answer what one page or one step needs.
    INVARIANTS: Names no schema in SQL; every reading of organization_plugin names its organization; a private plugin
        is read only for its owner; plugin_process is mechanics of work, written without versions by the runner only; so are plugin_build and frontend_generation, by the installer.
    AI-CORE-END
    """

    versioned: ClassVar[Mapping[str, tuple[str, tuple[str, ...]]]] = PLUGIN_VERSIONED

    @classmethod
    def get_wrapper_class(cls) -> type[SqlStorageWrapper]:
        return EventRegistryStorageWrapper

    async def administration_snapshot(self, organization_id: str, section: str, at: datetime) -> list[dict[str, Any]]:
        """Read only persisted fields valid at the selected instant; never join current display values."""
        valid = "v.organization_id = $1::text::uuid AND v.valid_from_at <= $2 AND (v.valid_to_at IS NULL OR $2 < v.valid_to_at)"
        author = "(SELECT a.name FROM account_versions a WHERE a.id = v.author_id AND a.valid_from_at <= v.valid_from_at AND (a.valid_to_at IS NULL OR v.valid_from_at < a.valid_to_at))"
        if section == "organization":
            sql = f"SELECT v.code AS id, v.name AS title, v.code, v.who_may_invite, v.valid_from_at AS changed_at, {author} AS author FROM organization_versions v WHERE {valid}"
        elif section == "users":
            sql = f"SELECT v.id::text AS id, v.name AS title, a.email, v.status, v.is_admin, v.job_title, v.account_id::text AS account_id, v.created_at, i.invited_by::text AS invited_by, ib.name AS invited_by_name, v.valid_from_at AS changed_at, {author} AS author FROM user_versions v LEFT JOIN invitation_versions i ON i.organization_id = v.organization_id AND i.accepted_user_id = v.id AND i.valid_from_at <= $2 AND (i.valid_to_at IS NULL OR $2 < i.valid_to_at) LEFT JOIN user_versions ib ON ib.organization_id = i.organization_id AND ib.id = i.invited_by AND ib.valid_from_at <= $2 AND (ib.valid_to_at IS NULL OR $2 < ib.valid_to_at) LEFT JOIN account_versions a ON a.id = v.account_id AND a.valid_from_at <= $2 AND (a.valid_to_at IS NULL OR $2 < a.valid_to_at) WHERE {valid}"
        elif section == "invitations":
            sql = f"SELECT v.id::text AS id, v.email AS title, v.status, v.is_admin, v.job_title, v.sent_at, v.letter_sent_at, v.expires_at, v.decided_at, v.by_setting, v.invited_by::text AS invited_by, ib.name AS invited_by_name, v.decided_by::text AS decided_by, db.name AS decided_by_name, v.accepted_user_id::text AS accepted_user_id, au.name AS accepted_user_id_name, v.valid_from_at AS changed_at, {author} AS author FROM invitation_versions v LEFT JOIN user_versions ib ON ib.organization_id = v.organization_id AND ib.id = v.invited_by AND ib.valid_from_at <= $2 AND (ib.valid_to_at IS NULL OR $2 < ib.valid_to_at) LEFT JOIN user_versions db ON db.organization_id = v.organization_id AND db.id = v.decided_by AND db.valid_from_at <= $2 AND (db.valid_to_at IS NULL OR $2 < db.valid_to_at) LEFT JOIN user_versions au ON au.organization_id = v.organization_id AND au.id = v.accepted_user_id AND au.valid_from_at <= $2 AND (au.valid_to_at IS NULL OR $2 < au.valid_to_at) WHERE {valid}"
        elif section == "plugins":
            sql = f"SELECT p.passport_id AS id, p.title, p.passport_id, pv.version, v.state AS status, v.reason, v.valid_from_at AS changed_at, {author} AS author FROM organization_plugin_versions v JOIN plugin_versions p ON p.id = v.plugin_id AND p.valid_from_at <= $2 AND (p.valid_to_at IS NULL OR $2 < p.valid_to_at) JOIN plugin_version_versions pv ON pv.id = v.plugin_version_id AND pv.valid_from_at <= $2 AND (pv.valid_to_at IS NULL OR $2 < pv.valid_to_at) WHERE {valid}"
        else:
            raise ValueError("Unknown administration section")
        return [dict(row) for row in await self._fetch(sql + " ORDER BY title, id", (organization_id, at))]

    async def administration_bars(
        self, organization_id: str, section: str, start: datetime, end: datetime, width: int
    ) -> list[dict[str, Any]]:
        """Aggregate actual version openings into UTC epoch-aligned bars, scoped to one organization."""
        table, key = {
            "organization": ("organization_versions", "organization_id"),
            "users": ("user_versions", "id"),
            "invitations": ("invitation_versions", "id"),
            "plugins": ("organization_plugin_versions", "id"),
        }[section]
        rows = await self._fetch(
            f"WITH versions AS (SELECT valid_from_at AS t, row_number() OVER (PARTITION BY {key} ORDER BY valid_from_at) AS n FROM {table} WHERE organization_id = $1::text::uuid) "
            "SELECT to_timestamp(floor(extract(epoch FROM t) / $4) * $4) AS start, count(*) FILTER (WHERE n = 1) AS added, count(*) FILTER (WHERE n > 1) AS changed, 0 AS removed FROM versions WHERE t >= $2 AND t < $3 GROUP BY start ORDER BY start",
            (organization_id, start, end, width),
        )
        return [dict(row) for row in rows]

    # ── locks ─────────────────────────────────────────────────────────────────

    async def plugin_lock(self: PluginsStorage | PluginRegistryStorage, plugin_id: str) -> datetime:
        """The lock and change time of one plugin and all of its versions."""
        return await self.lock(
            f"plugin:{plugin_id}",
            [("plugin_versions", "id", plugin_id), ("plugin_version_versions", "plugin_id", plugin_id)],
        )

    async def organization_lock(self: PluginsStorage | PluginRegistryStorage, organization_id: str) -> datetime:
        """The organization's lock, its change time following its plugins' rows too."""
        return await self.lock(
            f"organization:{organization_id}",
            [
                ("organization_versions", "organization_id", organization_id),
                ("user_versions", "organization_id", organization_id),
                ("boundary_versions", "organization_id", organization_id),
                ("boundary_user_versions", "organization_id", organization_id),
                (
                    "(SELECT organization_id,valid_from_at,valid_to_at FROM organization_plugin_versions "
                    "UNION ALL SELECT organization_id,started_at,ended_at FROM plugin_event_periods) AS changes",
                    "organization_id", organization_id,
                ),
            ],
        )

    async def version_lock(self: PluginsStorage | PluginRegistryStorage, version_id: str) -> None:
        """Deploying one version: two installs of it never build it twice."""
        await self._fetchval("SELECT pg_advisory_xact_lock(hashtext($1))", (f"version:{version_id}",))

    async def try_hold(self: PluginsStorage | PluginRegistryStorage, key: str) -> bool:
        """Hold ``key`` for this connection until ``release``; ``False`` when another process holds it."""
        return bool(await self._fetchval("SELECT pg_try_advisory_lock(hashtext($1))", (key,)))

    async def release(self: PluginsStorage | PluginRegistryStorage, key: str) -> None:
        """Let go of a key held by ``try_hold``: a pooled connection would keep it otherwise."""
        await self._fetchval("SELECT pg_advisory_unlock(hashtext($1))", (key,))

    async def try_claim(self: PluginsStorage | PluginRegistryStorage, key: str) -> bool:
        """Claim a row for the rest of the transaction; ``False`` when another process holds it."""
        return bool(await self._fetchval("SELECT pg_try_advisory_xact_lock(hashtext($1))", (key,)))

    # ── the page ──────────────────────────────────────────────────────────────

    async def installed(self: PluginsStorage | PluginRegistryStorage, organization_id: str, query: str) -> list[dict[str, Any]]:
        """The organization's plugins not removed, then the removed ones, matching ``query``."""
        rows = await self._fetch(
            "SELECT op.id::text AS row_id, op.state, op.reason, op.created_at AS installed_at, op.updated_at,"
            " u.name AS installed_by_name, p.id::text AS plugin_id, p.passport_id, p.name, p.title, p.description,"
            " p.state AS plugin_state, p.owner_organization_id IS NOT NULL AS private,"
            " v.id::text AS version_id, v.version, v.purl, v.sha256"
            " FROM organization_plugin op JOIN plugin p ON p.id = op.plugin_id"
            " JOIN plugin_version v ON v.id = op.plugin_version_id"
            ' JOIN "user" u ON u.organization_id = op.organization_id AND u.id = op.installed_by'
            f" WHERE op.organization_id = $1::text::uuid AND {_MATCH}"
            " ORDER BY op.state = 'removed', p.title, op.created_at",
            (organization_id, like_pattern(query)),
        )
        return [dict(row) for row in rows]

    async def offered(self: PluginsStorage | PluginRegistryStorage, organization_id: str, query: str) -> list[dict[str, Any]]:
        """The marketplace's active versions the organization may install and does not run, matching ``query``."""
        rows = await self._fetch(
            "SELECT o.plugin_id, o.passport_id, o.name, o.title, o.description, o.owner_organization_id, o.version_id,"
            " o.version, o.purl, o.sha256, o.core_range, o.schema_name, o.database_user"
            f" FROM ({_OFFERED}) o JOIN plugin p ON p.id = o.plugin_id::uuid WHERE {_MATCH}"
            " AND NOT EXISTS (SELECT 1 FROM organization_plugin op WHERE op.organization_id = $1::text::uuid"
            " AND op.plugin_id = p.id AND op.state <> 'removed')"
            " ORDER BY o.owner_organization_id IS NULL, o.title",
            (organization_id, like_pattern(query)),
        )
        return [dict(row) for row in rows]

    async def private_pending(self: PluginsStorage | PluginRegistryStorage, organization_id: str, query: str) -> list[dict[str, Any]]:
        """The organization's private versions not yet active: draft or rejected, newest first."""
        rows = await self._fetch(
            "SELECT p.id::text AS plugin_id, p.passport_id, p.name, p.title, p.description,"
            " v.id::text AS version_id, v.version, v.purl, v.sha256, v.state, v.reason"
            " FROM plugin p JOIN plugin_version v ON v.plugin_id = p.id"
            f" WHERE p.owner_organization_id = $1::text::uuid AND v.state IN ('draft', 'rejected') AND {_MATCH}"
            " ORDER BY v.created_at DESC",
            (organization_id, like_pattern(query)),
        )
        return [dict(row) for row in rows]

    async def plugin_for(self: PluginsStorage | PluginRegistryStorage, organization_id: str, passport_id: str) -> dict[str, Any] | None:
        """A plugin the organization may see, with its offered or installed version; ``None`` for another's private one."""
        row = await self._fetchrow(
            "SELECT p.id::text AS plugin_id, p.passport_id, p.name, p.title, p.description, p.state AS plugin_state,"
            " p.owner_organization_id::text AS owner_organization_id,"
            " v.id::text AS version_id, v.version, v.purl, v.sha256, v.core_range, v.state AS version_state,"
            " v.schema_name, v.database_user, v.deployed_at, op.id::text AS row_id, op.state AS row_state, op.reason AS row_reason"
            " FROM plugin p"
            " LEFT JOIN organization_plugin op ON op.plugin_id = p.id AND op.organization_id = $1::text::uuid"
            " AND op.state <> 'removed'"
            " JOIN plugin_version v ON v.id = coalesce(op.plugin_version_id,"
            f" (SELECT o.version_id::uuid FROM ({_OFFERED}) o WHERE o.plugin_id = p.id::text))"
            " WHERE p.passport_id = $2"
            " AND (p.owner_organization_id IS NULL OR p.owner_organization_id = $1::text::uuid)",
            (organization_id, passport_id),
        )
        return None if row is None else dict(row)

    def __init__(self, *, selection_link: Path | None = None, **connection: Any) -> None:
        super().__init__(**connection)
        self._selection_link = selection_link

    async def deployment_guard(self: PluginsStorage | PluginRegistryStorage, *, organization: str | None = None) -> None:
        """Acquire before every claim and organization or version lock in a lifecycle transaction."""
        await shared(self._require_connection())
        if organization is not None:
            await self.lifecycle_guard(organization, exclusive=True)

    @staticmethod
    def _inventory_release(row: Mapping[str, Any]) -> PluginVersionCoreEntity:
        data = json.loads(row["declarations"])
        plugin = PluginCoreEntity.partial(id=row["plugin_id"], passport_id=row["passport_id"], name=row["name"])
        required = _loaded(
            PluginDependencyCoreEntity.partial(id=d["key"], passport_id=d["id"], version_range=d["version"])
            for d in data["dependencies"] or ()
        )
        optional = _loaded(
            PluginOptionalDependencyCoreEntity.partial(
                id=UUID(d["key"]), passport_id=d["id"], provider_name=d["name"], version_range=d["version"]
            )
            for d in data["optional"] or ()
        )
        catalog = []
        for event in data["catalog"] or ():
            offers = _loaded(
                PluginEventOfferCoreEntity.partial(
                    id=UUID(pair["id"]),
                    channel=AssociationOne[ChannelEnumEntity](id=pair["channel"]),
                    level=AssociationOne[LevelEnumEntity](id=pair["level"]),
                )
                for pair in event["pairs"] or ()
            )
            catalog.append(PluginEventTypeCoreEntity.partial(
                id=UUID(event["id"]), name=event["name"], payload_schema=event["payload"],
                schema_digest=event["digest"], offers=offers,
            ))
        rules = []
        for rule in data["rules"] or ():
            rules.append(PluginEventStorage._subscription({
                "id": UUID(rule["id"]), "ordinal": rule["ordinal"], "writer_key": rule["from"],
                "receiver": rule["receiver"], "receiver_schema": rule["schema"],
                "any_event": rule["events"] == "any", "any_channel": rule["channels"] == "any",
                "any_level": rule["levels"] == "any",
                "names": () if rule["events"] == "any" else rule["events"] or (),
                "name_ids": tuple(UUID(key) for key in rule["name_ids"] or ()),
                "channels": () if rule["channels"] == "any" else rule["channels"] or (),
                "levels": () if rule["levels"] == "any" else rule["levels"] or (),
            }))
        capture = data["capture"]
        journal = data["journal"]
        return PluginVersionCoreEntity.partial(
            **({"state": PluginVersionLifecycle(row["release_state"])} if "release_state" in row else {}),
            id=row["version_id"], version=row["version"], core_range=row["core_range"], sha256=row["sha256"],
            plugin=AssociationOne(id=plugin.id, entity=plugin), dependencies=required, optional_dependencies=optional,
            event_types=_loaded(catalog), event_subscriptions=_loaded(rules),
            event_captures=_loaded([PluginEventCaptureCoreEntity.partial(id=UUID(capture))] if capture else []),
            event_journals=_loaded([PluginEventJournalCoreEntity.partial(
                id=UUID(journal["id"]), receiver=journal["receiver"], scope=journal["scope"],
                receiver_schema=journal["schema"],
            )] if journal else []),
        )

    async def event_inventory(
        self: PluginsStorage | PluginRegistryStorage, *, writing: bool = False
    ) -> list[PluginVersionCoreEntity]:
        """Serialize release changes with final admission and re-read all affected versions."""
        lock = "pg_advisory_xact_lock" if writing else "pg_advisory_xact_lock_shared"
        await self._fetchval(f"SELECT {lock}(hashtext($1))", ("plugins:event-inventory",))
        return [PluginsStorage._inventory_release(row) for row in await self._fetch(inventory_sql(), ())]

    async def event_links(
        self: PluginsStorage | PluginRegistryStorage, organization: UUID, writer: str | None, subscriber: UUID | None,
    ) -> list[tuple[OrganizationPluginCoreEntity, PluginVersionCoreEntity]]:
        """Read selected participants of direct optional subscriptions, never the global catalog."""
        rows = await self._fetch(inventory_sql(scoped=True), (organization, writer, subscriber))
        return [
            (
                OrganizationPluginCoreEntity.partial(
                    id=row["installation"], organization_id=row["organization_id"], plugin_id=row["plugin_id"],
                    plugin_version_id=row["version_id"], state=OrganizationPluginLifecycle(row["installation_state"]),
                ),
                PluginsStorage._inventory_release(row),
            )
            for row in rows
        ]

    async def event_periods(
        self: PluginsStorage | PluginRegistryStorage, organization: UUID, writer: str | None, subscriber: UUID | None,
        *, endpoint: UUID | None = None, at: datetime | None = None,
    ) -> list[PluginEventPeriodCoreEntity]:
        """The latest interval per concrete scope, including a loss until superseded."""
        rows = await self._fetch(
            """SELECT DISTINCT ON (e.subscriber_organization_plugin_id, e.provider_organization_plugin_id,
                   e.event_name, e.channel_code, e.level_code, e.full_input)
                   e.id, e.organization_id, e.subscriber_organization_plugin_id::text AS subscriber,
                   e.provider_organization_plugin_id::text AS provider, e.event_name, e.channel_code, e.level_code,
                   e.full_input, e.started_at, e.ended_at, e.revoked_at, e.reconciled_at, e.created_at, e.updated_at
               FROM plugin_event_periods e
               JOIN organization_plugin op ON op.organization_id=e.organization_id AND op.id=e.provider_organization_plugin_id
               JOIN plugin p ON p.id=op.plugin_id
               WHERE e.organization_id=$1 AND ($2::text IS NULL OR p.passport_id=$2)
                   AND ($3::uuid IS NULL OR e.subscriber_organization_plugin_id=$3)
                   AND ($4::uuid IS NULL OR $4 IN (e.provider_organization_plugin_id,e.subscriber_organization_plugin_id))
                   AND ($5::timestamptz IS NULL OR e.started_at <= $5)
               ORDER BY e.subscriber_organization_plugin_id, e.provider_organization_plugin_id,
                   e.event_name, e.channel_code, e.level_code, e.full_input, e.started_at DESC""",
            (organization, writer, subscriber, endpoint, at),
        )
        periods = []
        for row in rows:
            data = dict(row)
            periods.append(PluginEventPeriodCoreEntity(
                subscriber=AssociationOne(id=data.pop("subscriber")), provider=AssociationOne(id=data.pop("provider")),
                channel=AssociationOne(id=data.pop("channel_code")), level=AssociationOne(id=data.pop("level_code")),
                **data,
            ))
        return periods

    async def event_sources(self: PluginsStorage | PluginRegistryStorage, organization: str) -> list[PluginVersionCoreEntity]:
        rows = await self._fetch(
            """SELECT v.id::text AS release, v.version,p.id::text AS owner,p.passport_id,c.id AS capture
            FROM organization_plugin op JOIN plugin_version v ON v.id=op.plugin_version_id
            JOIN plugin p ON p.id=v.plugin_id
            LEFT JOIN plugin_event_captures c ON c.plugin_version_id=v.id
            WHERE op.organization_id=$1::text::uuid AND op.state='enabled' ORDER BY p.passport_id""",
            (organization,),
        )
        result = []
        for row in rows:
            plugin = PluginCoreEntity.partial(id=row["owner"], passport_id=row["passport_id"])
            result.append(
                PluginVersionCoreEntity.partial(
                    id=row["release"],
                    version=row["version"],
                    plugin=AssociationOne(id=plugin.id, entity=plugin),
                    event_captures=CompositeMany(ids=(row["capture"],) if row["capture"] else ()),
                )
            )
        return result

    async def public_offers(self: PluginsStorage | PluginRegistryStorage, release: str) -> list[PluginEventOfferCoreEntity]:
        rows = await self._fetch(
            """SELECT o.id,o.channel_code,o.level_code,t.id AS type_id,t.name FROM plugin_event_types t
               JOIN plugin_event_offers o ON o.plugin_event_type_id=t.id WHERE t.plugin_version_id=$1::text::uuid""",
            (release,),
        )
        return [
            PluginEventOfferCoreEntity.partial(
                id=row["id"],
                channel=AssociationOne(id=row["channel_code"]),
                level=AssociationOne(id=row["level_code"]),
                plugin_event_type=AssociationOne(
                    id=row["type_id"], entity=PluginEventTypeCoreEntity.partial(id=row["type_id"], name=row["name"])
                ),
            )
            for row in rows
        ]

    async def last_journal_grant(self: PluginsStorage | PluginRegistryStorage, organization: str) -> OrganizationJournalGrantCoreEntity | None:
        row = await self._fetchrow(
            """SELECT id,organization_id,organization_plugin_id::text AS installation,
                plugin_version_id::text AS release,generation,started_at,ended_at,wheel_digest
            FROM organization_journal_grants WHERE organization_id=$1::text::uuid
            ORDER BY started_at DESC,ended_at DESC NULLS FIRST LIMIT 1""",
            (organization,),
        )
        if not row:
            return None
        return OrganizationJournalGrantCoreEntity.partial(
            id=row["id"],
            organization_id=row["organization_id"],
            organization_plugin=AssociationOne(id=row["installation"]),
            plugin_version=AssociationOne(id=row["release"]),
            generation=row["generation"],
            started_at=row["started_at"],
            ended_at=row["ended_at"],
            wheel_digest=row["wheel_digest"],
        )

    async def journal_access(self: PluginsStorage | PluginRegistryStorage, organization: str) -> OrganizationJournalGrantCoreEntity | None:
        grant = await self.last_journal_grant(organization)
        if not grant or grant.ended_at is not None:
            return None
        active = await self.journal_generation(
            organization, str(grant.organization_plugin.id), str(grant.plugin_version.id), grant.wheel_digest
        )
        return grant if active == str(grant.generation) else None

    async def save_journal_grant(self: PluginsStorage | PluginRegistryStorage, grant: OrganizationJournalGrantCoreEntity, account: str) -> None:
        await self.insert(
            "organization_journal_grants",
            {
                "id": str(grant.id),
                "organization_id": str(grant.organization_id),
                "organization_plugin_id": str(grant.organization_plugin.id),
                "plugin_version_id": str(grant.plugin_version.id),
                "approved_by": str(grant.approved_by),
                "ended_by": None,
                "wheel_digest": grant.wheel_digest,
                "generation": str(grant.generation),
                "started_at": grant.started_at,
                "ended_at": None,
                "created_at": grant.created_at,
                "updated_at": None,
            },
            grant.started_at,
            account,
            "GrantJournalAction",
        )

    async def end_journal_grant(
        self: PluginsStorage | PluginRegistryStorage, grant: OrganizationJournalGrantCoreEntity, user: str, account: str, when: datetime
    ) -> None:
        await self.update(
            "organization_journal_grants",
            {"id": str(grant.id)},
            {"ended_by": user, "ended_at": when, "updated_at": when},
            when,
            account,
            "RevokeJournalAction",
        )

    async def journal_generation(self: PluginsStorage | PluginRegistryStorage, organization: str, installation: str, version: str, digest: str) -> str | None:
        """Resolve an enabled installation under the core role. No wheel can supply this fact."""
        row = await self._fetchrow(
            "SELECT g.organization_id, g.organization_plugin_id, g.plugin_version_id, g.wheel_digest, g.generation, g.ended_at"
            " FROM organization_journal_grants g JOIN organization_plugin op"
            " ON (op.organization_id,op.id,op.plugin_version_id) = (g.organization_id,g.organization_plugin_id,g.plugin_version_id)"
            " JOIN plugin_version v ON v.id=g.plugin_version_id AND v.sha256=g.wheel_digest"
            " JOIN plugin_event_journals j ON j.plugin_version_id=v.id"
            " WHERE g.organization_id=$1::text::uuid AND g.started_at<=now() AND g.ended_at IS NULL AND op.state='enabled'",
            (organization,),
        )
        if row and approved(row, organization=organization, installation=installation, version=version, digest=digest):
            return str(row["generation"])
        return None

    async def active_extensions(self: PluginsStorage | PluginRegistryStorage) -> tuple[EnabledExtension, ...]:
        """Both roles can read the same public projection in the plugins search path."""
        rows = await self._fetch(
            "SELECT extension_key, version FROM enabled_extensions_view ORDER BY extension_key", ()
        )
        return tuple(EnabledExtension.partial(**dict(row)) for row in rows)

    def selected_extensions(self: PluginsStorage | PluginRegistryStorage) -> tuple[ExtensionRelease, ...] | None:
        """Follow the stable selection only while holding the transaction guard."""
        if self._selection_link is None:
            return None
        lock = selected(self._selection_link)
        if lock is None:
            return None
        return tuple(ExtensionRelease(item.id, item.version) for item in lock.extensions)

    async def extension_requirements(self: PluginsStorage | PluginRegistryStorage, version_ids: list[str]) -> list[PluginExtensionRequirementCoreEntity]:
        """Read all declared targets, even when no activated release exists."""
        if not version_ids:
            return []
        rows = await self._fetch(
            "SELECT plugin_version_id::text AS version_id, extension_key, version_range FROM plugin_extension_requirements"
            " WHERE plugin_version_id = ANY($1::text[]::uuid[]) ORDER BY plugin_version_id, extension_key",
            (version_ids,),
        )
        return [
            PluginExtensionRequirementCoreEntity.partial(
                plugin_version=AssociationOne[PluginVersionCoreEntity](id=row["version_id"]),
                extension_key=row["extension_key"],
                version_range=row["version_range"],
            )
            for row in rows
        ]

    async def dependencies(self: PluginsStorage | PluginRegistryStorage, version_ids: list[str]) -> list[dict[str, Any]]:
        """The dependencies of the versions ``version_ids``."""
        if not version_ids:
            return []
        rows = await self._fetch(
            "SELECT plugin_version_id::text AS version_id, passport_id, version_range FROM plugin_dependency"
            " WHERE plugin_version_id = ANY($1::text[]::uuid[]) ORDER BY passport_id",
            (version_ids,),
        )
        return [dict(row) for row in rows]

    async def sections(self: PluginsStorage | PluginRegistryStorage, version_ids: list[str]) -> list[dict[str, Any]]:
        """The nodes the versions ``version_ids`` attach outside their own plugin, by their order: what each adds."""
        if not version_ids:
            return []
        rows = await self._fetch(
            "SELECT n.plugin_version_id::text AS version_id, n.position, coalesce(n.title, '') AS title,"
            " coalesce(n.page, '') AS path FROM plugin_node n JOIN plugin_version v ON v.id = n.plugin_version_id"
            " JOIN plugin p ON p.id = v.plugin_id"
            " WHERE n.plugin_version_id = ANY($1::text[]::uuid[]) AND split_part(n.parent, ':', 1) <> p.name"
            " ORDER BY n.plugin_version_id, n.node_order, n.position",
            (version_ids,),
        )
        return [dict(row) for row in rows]

    async def nodes(self, version_ids: list[str]) -> list[dict[str, Any]]:
        """Every node of the versions ``version_ids``, each version's in the order of its file."""
        if not version_ids:
            return []
        rows = await self._fetch(
            "SELECT plugin_version_id::text AS version_id, full_name, parent, position, node_order, title, icon, page,"
            " each_source, each_key, roles, opens FROM plugin_node"
            " WHERE plugin_version_id = ANY($1::text[]::uuid[]) ORDER BY plugin_version_id, position",
            (version_ids,),
        )
        return [dict(row) for row in rows]

    async def live_states(self: PluginsStorage | PluginRegistryStorage, organization_id: str) -> dict[str, str]:
        """The state of every plugin of the organization not removed, by passport id."""
        rows = await self._fetch(
            "SELECT p.passport_id, op.state FROM organization_plugin op JOIN plugin p ON p.id = op.plugin_id"
            " WHERE op.organization_id = $1::text::uuid AND op.state <> 'removed'",
            (organization_id,),
        )
        return {row["passport_id"]: row["state"] for row in rows}

    async def enabled_dependents(self: PluginsStorage | PluginRegistryStorage, organization_id: str, passport_id: str) -> list[dict[str, Any]]:
        """The organization's enabled plugins whose version needs ``passport_id``."""
        rows = await self._fetch(
            "SELECT p.passport_id, p.title FROM organization_plugin op JOIN plugin p ON p.id = op.plugin_id"
            " JOIN plugin_dependency d ON d.plugin_version_id = op.plugin_version_id"
            " WHERE op.organization_id = $1::text::uuid AND op.state = 'enabled' AND d.passport_id = $2"
            " ORDER BY p.title",
            (organization_id, passport_id),
        )
        return [dict(row) for row in rows]

    async def enabled_plugins(self, organization_id: str) -> list[dict[str, Any]]:
        """The organization's enabled plugins with their version, by title — the groups of its tree."""
        rows = await self._fetch(
            "SELECT p.passport_id, p.name, p.title, op.plugin_version_id::text AS version_id"
            " FROM organization_plugin op JOIN plugin p ON p.id = op.plugin_id"
            " WHERE op.organization_id = $1::text::uuid AND op.state = 'enabled' ORDER BY p.title",
            (organization_id,),
        )
        return [dict(row) for row in rows]

    async def plugin_histories(self: PluginsStorage | PluginRegistryStorage, organization_id: str) -> dict[str, dict[str, list[str]]]:
        """Each enabled plugin's history actions and comparisons, by its name: what its pages' histories are checked against."""
        rows = await self._fetch(
            "SELECT p.name, v.history_actions, v.history_compare"
            " FROM organization_plugin op JOIN plugin p ON p.id = op.plugin_id"
            " JOIN plugin_version v ON v.id = op.plugin_version_id"
            " WHERE op.organization_id = $1::text::uuid AND op.state = 'enabled'",
            (organization_id,),
        )
        return {
            str(row["name"]): {
                "actions": list(row["history_actions"] or []),
                "compare": list(row["history_compare"] or []),
            }
            for row in rows
        }

    # ── the marketplace's rows ────────────────────────────────────────────────

    async def plugin_by_passport(self: PluginsStorage | PluginRegistryStorage, passport_id: str) -> dict[str, Any] | None:
        """The plugin with ``passport_id``, whoever owns it."""
        row = await self._fetchrow(
            "SELECT id::text AS id, name, owner_organization_id::text AS owner_organization_id FROM plugin"
            " WHERE passport_id = $1",
            (passport_id,),
        )
        return None if row is None else dict(row)

    async def plugin_by_name(self: PluginsStorage | PluginRegistryStorage, name: str) -> dict[str, Any] | None:
        """The plugin named ``name``, whoever owns it."""
        row = await self._fetchrow(
            "SELECT id::text AS id, passport_id, owner_organization_id::text AS owner_organization_id FROM plugin"
            " WHERE name = $1",
            (name,),
        )
        return None if row is None else dict(row)

    async def version(self: PluginsStorage | PluginRegistryStorage, version_id: str) -> dict[str, Any] | None:
        """One version with its plugin."""
        row = await self._fetchrow(
            "SELECT v.id::text AS id, v.plugin_id::text AS plugin_id, v.version, v.purl, v.sha256, v.state, v.reason,"
            " v.core_range, v.schema_name, v.database_user, v.deployed_at, p.passport_id, p.name, p.title,"
            " p.owner_organization_id::text AS owner_organization_id"
            " FROM plugin_version v JOIN plugin p ON p.id = v.plugin_id WHERE v.id = $1::text::uuid",
            (version_id,),
        )
        return None if row is None else dict(row)

    async def row(self: PluginsStorage | PluginRegistryStorage, organization_id: str, row_id: str) -> dict[str, Any] | None:
        """One plugin of an organization with its version."""
        found = await self._fetchrow(
            "SELECT op.id::text AS id, op.organization_id::text AS organization_id, op.state, op.updated_at,"
            " op.plugin_id::text AS plugin_id, op.plugin_version_id::text AS version_id, p.passport_id, v.version,"
            " v.schema_name, v.database_user"
            " FROM organization_plugin op JOIN plugin p ON p.id = op.plugin_id"
            " JOIN plugin_version v ON v.id = op.plugin_version_id"
            " WHERE op.organization_id = $1::text::uuid AND op.id = $2::text::uuid",
            (organization_id, row_id),
        )
        return None if found is None else dict(found)

    # ── the installer's queue ─────────────────────────────────────────────────

    async def pending_versions(self) -> list[str]:
        """The versions waiting for their check, oldest first."""
        rows = await self._fetch(
            "SELECT id::text AS id FROM plugin_version WHERE state = 'draft' ORDER BY created_at", ()
        )
        return [row["id"] for row in rows]

    async def pending_installs(self) -> list[tuple[str, str, str]]:
        """The installs waiting for the installer, oldest first: (organization id, row id, version id)."""
        rows = await self._fetch(
            "SELECT organization_id::text AS organization_id, id::text AS id, plugin_version_id::text AS version_id"
            " FROM organization_plugin WHERE state = 'installing' ORDER BY created_at",
            (),
        )
        return [(row["organization_id"], row["id"], row["version_id"]) for row in rows]

    # ── the runner ────────────────────────────────────────────────────────────

    async def runnable_versions(self) -> list[dict[str, Any]]:
        """The deployed versions enabled in at least one organization: what the runner keeps running."""
        rows = await self._fetch(
            "SELECT v.id::text AS version_id, v.version, v.sha256, v.schema_name, p.passport_id, p.name"
            " FROM plugin_version v JOIN plugin p ON p.id = v.plugin_id"
            " WHERE v.deployed_at IS NOT NULL AND EXISTS (SELECT 1 FROM organization_plugin op"
            " WHERE op.plugin_version_id = v.id AND op.state = 'enabled')"
            " ORDER BY p.passport_id, v.version",
            (),
        )
        return [dict(row) for row in rows]

    async def processes(self) -> list[dict[str, Any]]:
        """Every process row the runner keeps."""
        rows = await self._fetch(
            "SELECT id::text AS id, plugin_version_id::text AS version_id, kind, address, container, started_at, failures,"
            " next_start_at FROM plugin_process ORDER BY plugin_version_id, kind",
            (),
        )
        return [dict(row) for row in rows]

    async def put_process(self, row: Mapping[str, Any]) -> None:
        """Write a version's process row: its address, its container and how its starts went."""
        await self._execute(
            "INSERT INTO plugin_process (id, plugin_version_id, kind, address, container, started_at, failures,"
            " next_start_at, updated_at) VALUES ($1::text::uuid, $2::text::uuid, $3, $4, $5, $6, $7, $8, $9)"
            " ON CONFLICT (plugin_version_id, kind) DO UPDATE SET address = EXCLUDED.address, container = EXCLUDED.container,"
            " started_at = EXCLUDED.started_at, failures = EXCLUDED.failures, next_start_at = EXCLUDED.next_start_at,"
            " updated_at = EXCLUDED.updated_at",
            (
                row["id"],
                row["version_id"],
                row["kind"],
                row["address"],
                row["container"],
                row["started_at"],
                row["failures"],
                row["next_start_at"],
                row["updated_at"],
            ),
        )

    async def forget_processes(self, version_id: str | None = None) -> None:
        """Remove the process rows of one version, or of every version when ``version_id`` is empty."""
        if version_id is None:
            await self._execute("DELETE FROM plugin_process", ())
        else:
            await self._execute("DELETE FROM plugin_process WHERE plugin_version_id = $1::text::uuid", (version_id,))

    # ── builds ────────────────────────────────────────────────────────────────

    async def build(self: PluginsStorage | PluginRegistryStorage, version_id: str, core_version: str) -> dict[str, Any] | None:
        """The build of a version's frontend for a core version, or ``None`` when it was never started."""
        row = await self._fetchrow(
            "SELECT id::text AS id, plugin_version_id::text AS version_id, core_version, state, image, error, started_at,"
            " finished_at FROM plugin_build WHERE plugin_version_id = $1::text::uuid AND core_version = $2",
            (version_id, core_version),
        )
        return None if row is None else dict(row)

    async def put_build(self, row: Mapping[str, Any]) -> None:
        """Write a build: started, built with its image, or failed with its error."""
        await self._execute(
            "INSERT INTO plugin_build (id, plugin_version_id, core_version, state, image, error, started_at, finished_at)"
            " VALUES ($1::text::uuid, $2::text::uuid, $3, $4, $5, $6, $7, $8)"
            " ON CONFLICT (plugin_version_id, core_version) DO UPDATE SET state = EXCLUDED.state, image = EXCLUDED.image,"
            " error = EXCLUDED.error, started_at = EXCLUDED.started_at, finished_at = EXCLUDED.finished_at",
            (
                row["id"],
                row["version_id"],
                row["core_version"],
                row["state"],
                row["image"],
                row["error"],
                row["started_at"],
                row["finished_at"],
            ),
        )

    async def generation(self) -> dict[str, Any] | None:
        """The serving core version and the upgrade's target; ``None`` before the installer's first round."""
        row = await self._fetchrow(
            "SELECT serving_core_version, target_core_version, moved_at FROM frontend_generation WHERE id = 1", ()
        )
        return None if row is None else dict(row)

    async def put_generation(self, serving: str, target: str | None, moved_at: datetime) -> None:
        """Set the serving core version and the upgrade's target."""
        await self._execute(
            "INSERT INTO frontend_generation (id, serving_core_version, target_core_version, moved_at) VALUES (1, $1, $2, $3)"
            " ON CONFLICT (id) DO UPDATE SET serving_core_version = EXCLUDED.serving_core_version,"
            " target_core_version = EXCLUDED.target_core_version, moved_at = EXCLUDED.moved_at",
            (serving, target, moved_at),
        )

    async def generation_lock(self) -> None:
        """Moving the serving core version: two installers never move it at once."""
        await self._fetchval("SELECT pg_advisory_xact_lock(hashtext($1))", ("frontend-generation",))

    # ── the gateway ───────────────────────────────────────────────────────────

    async def pass_target(self, code: str, account_id: str, name: str, kind: str) -> dict[str, Any] | None:
        """
        The plugin ``name`` enabled in the organization ``code`` for an active user of ``account_id`` there, with the
        user's administration and the address of the version's ``kind`` process; ``None`` when any of it is missing.
        """
        row = await self._fetchrow(
            "SELECT o.id::text AS organization_id, u.is_admin, p.passport_id, v.id::text AS version_id, v.version,"
            " pr.address"
            ' FROM organization o JOIN "user" u ON u.organization_id = o.id'
            " AND u.account_id = $2::text::uuid AND u.status = 'active'"
            " JOIN organization_plugin op ON op.organization_id = o.id AND op.state = 'enabled'"
            " JOIN plugin p ON p.id = op.plugin_id AND p.name = $3"
            " JOIN plugin_version v ON v.id = op.plugin_version_id"
            " LEFT JOIN plugin_process pr ON pr.plugin_version_id = v.id AND pr.kind = $4"
            " WHERE o.code = $1",
            (code, account_id, name, kind),
        )
        return None if row is None else dict(row)

    async def exchange_target(self, code: str, caller: str, name: str, kind: str) -> dict[str, Any] | None:
        """
        The plugin ``name`` when the organization ``code`` has it enabled and it is a direct dependency of the version
        of ``caller`` (a passport id) enabled there, with the address of its ``kind`` process; ``None`` otherwise.
        """
        row = await self._fetchrow(
            "SELECT callee.passport_id, pr.address"
            " FROM organization o"
            " JOIN organization_plugin mine ON mine.organization_id = o.id AND mine.state = 'enabled'"
            " JOIN plugin caller ON caller.id = mine.plugin_id AND caller.passport_id = $2"
            " JOIN plugin_dependency d ON d.plugin_version_id = mine.plugin_version_id"
            " JOIN plugin callee ON callee.passport_id = d.passport_id AND callee.name = $3"
            " JOIN organization_plugin theirs ON theirs.organization_id = o.id AND theirs.plugin_id = callee.id"
            " AND theirs.state = 'enabled'"
            " LEFT JOIN plugin_process pr ON pr.plugin_version_id = theirs.plugin_version_id AND pr.kind = $4"
            " WHERE o.code = $1",
            (code, caller, name, kind),
        )
        return None if row is None else dict(row)

    async def lifecycle_guard(self: PluginsStorage | PluginRegistryStorage, organization: str, *, exclusive: bool) -> None:
        await lifecycle_lock(self._require_connection(), organization, exclusive=exclusive)

    @asynccontextmanager
    async def event_period(self, organization: str, *, activating: bool = False) -> AsyncIterator[None]:
        """Keep both private reads and the durable decision inside one lifecycle interval."""
        await self.begin()
        try:
            # Startup already owns the exclusive deployment guard on its dedicated session.
            if not activating:
                await self.deployment_guard()
            await self.lifecycle_guard(organization, exclusive=False)
            yield
            await self.commit()
        except BaseException:
            await self.rollback()
            raise

    async def service_target(self: PluginsStorage | PluginRegistryStorage, key_hash: str, code: str) -> PluginCoreEntity | None:
        """The plugin whose version has the service key ``key_hash`` when that version is the one enabled in ``code``."""
        row = await self._fetchrow(
            "SELECT p.passport_id FROM plugin_version v JOIN plugin p ON p.id = v.plugin_id"
            " JOIN organization_plugin op ON op.plugin_version_id = v.id AND op.state = 'enabled'"
            " JOIN organization o ON o.id = op.organization_id AND o.code = $2"
            " WHERE v.service_key_hash = $1",
            (key_hash, code),
        )
        return None if row is None else PluginCoreEntity.partial(passport_id=row["passport_id"])


@meta(description="Guarded event registry reads for nested actions")
@entities(EventInstallationCoreEntity, PluginEventSubscriptionCoreEntity, PluginEventTypeCoreEntity,
          OrganizationPluginCoreEntity, PluginEventPeriodCoreEntity,
          OrganizationCoreEntity, PluginEventCaptureCoreEntity, PluginVersionCoreEntity)
class EventRegistryStorageWrapper(SqlStorageWrapper):
    """Allow nested registry reads without handing the child transaction control."""

    @classmethod
    def get_wrapper_class(cls) -> type[EventRegistryStorageWrapper]:
        return cls

    async def event_directory(self, organization: UUID, writer: str) -> OrganizationCoreEntity | None:
        return await cast(PluginsStorage, self._connection_manager).event_directory(organization, writer)

    async def event_receiver(self, release: str, writer: str, ordinals: tuple[int, ...] = ()) -> PluginVersionCoreEntity | None:
        store = cast(PluginsStorage, self._connection_manager)
        if ordinals:
            return await store.event_receiver(release, writer, ordinals)
        return await store.event_receiver(release, writer)

    async def event_links(
        self, organization: UUID, writer: str | None, subscriber: UUID | None,
    ) -> list[tuple[OrganizationPluginCoreEntity, PluginVersionCoreEntity]]:
        return await cast(PluginsStorage, self._connection_manager).event_links(organization, writer, subscriber)

    async def event_periods(
        self, organization: UUID, writer: str | None, subscriber: UUID | None,
    ) -> list[PluginEventPeriodCoreEntity]:
        return await cast(PluginsStorage, self._connection_manager).event_periods(organization, writer, subscriber)

    async def event_organization(self, organization: str) -> OrganizationCoreEntity | None:
        return await cast(PluginsStorage, self._connection_manager).event_organization(organization)

    async def event_capture(self, release: str) -> PluginEventCaptureCoreEntity | None:
        return await cast(PluginsStorage, self._connection_manager).event_capture(release)

    async def event_installations(
        self, organization: UUID, writer: str, *, recipient: str | None = None
    ) -> list[EventInstallationCoreEntity]:
        return await cast(PluginsStorage, self._connection_manager).event_installations(
            organization, writer, recipient=recipient
        )

    async def event_period_evidence(
        self, organization: UUID, subscriber: str, writer: str, identity: UUID,
    ) -> PluginEventPeriodCoreEntity | None:
        return await cast(PluginsStorage, self._connection_manager).event_period_evidence(
            organization, subscriber, writer, identity
        )

    async def unsettled_event_losses(
        self, organization: UUID, subscriber: str
    ) -> list[tuple[PluginEventPeriodCoreEntity, PluginCoreEntity]]:
        return await cast(PluginsStorage, self._connection_manager).unsettled_event_losses(organization, subscriber)

    async def journal_access(self, organization: str) -> OrganizationJournalGrantCoreEntity | None:
        return await cast(PluginsStorage, self._connection_manager).journal_access(organization)

    async def event_rules(self, release: str, writer: str | None) -> list[PluginEventSubscriptionCoreEntity]:
        return await cast(PluginsStorage, self._connection_manager).event_rules(release, writer)

    async def event_declaration(
        self, release: str, event: str, channel: str, level: str,
    ) -> PluginEventTypeCoreEntity | None:
        return await cast(PluginsStorage, self._connection_manager).event_declaration(release, event, channel, level)
