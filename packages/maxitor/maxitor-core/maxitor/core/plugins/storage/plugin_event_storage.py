"""Delivery lookups and service identities on the current plugin transaction."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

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
from maxitor.core.datamodel.plugins.plugin_optional_dependency_core_entity import PluginOptionalDependencyCoreEntity
from maxitor.core.entities import OrganizationCoreEntity
from maxitor.core.plugins.entities import (
    OrganizationPluginCoreEntity,
    OrganizationPluginLifecycle,
    PluginCoreEntity,
    PluginDependencyCoreEntity,
    PluginProcessCoreEntity,
    PluginVersionCoreEntity,
    PluginVersionLifecycle,
)
from maxitor.core.plugins.event_inventory import inventory_sql
from maxitor.core.schemas import CoreSchemas, identifier
from maxitor.core.storage.core_storage import CoreStorage

from aoa.action_machine.domain import AssociationMany, AssociationOne, BaseCoreEntity, CompositeMany
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta

if TYPE_CHECKING:
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage

# Follow contiguous enabled versions back to the start of this installation period.
ENABLED_PERIODS = """
            WITH RECURSIVE periods AS (
                SELECT op.id, h.valid_from_at, h.valid_to_at, h.plugin_version_id
                FROM organization_plugin op
                JOIN organization_plugin_versions h ON h.id=op.id AND h.organization_id=op.organization_id
                  AND h.plugin_version_id=op.plugin_version_id AND h.valid_to_at IS NULL
                WHERE op.organization_id=$1 AND op.state='enabled' AND h.state='enabled'
              UNION ALL
                SELECT t.id, h.valid_from_at, h.valid_to_at, h.plugin_version_id FROM periods t
                JOIN organization_plugin_versions h ON h.id=t.id AND h.organization_id=$1
                  AND h.valid_to_at=t.valid_from_at AND h.valid_from_at<t.valid_from_at AND h.state='enabled'
            ), starts AS (SELECT id, min(valid_from_at) AS since FROM periods GROUP BY id)
            """

_DELIVERABLE = """(s.writer_key='core' OR EXISTS (
    SELECT 1 FROM plugin_dependency dep
    WHERE dep.plugin_version_id=s.plugin_version_id AND dep.passport_id=s.writer_key))"""

_SUBSCRIPTION_FIELDS = """
               s.id, s.ordinal, s.writer_key, s.receiver, s.receiver_schema, s.any_event, s.any_channel, s.any_level,
               ARRAY(SELECT name FROM plugin_event_names n WHERE n.plugin_event_subscription_id=s.id ORDER BY n.id) AS names,
               ARRAY(SELECT id FROM plugin_event_names n WHERE n.plugin_event_subscription_id=s.id ORDER BY n.id) AS name_ids,
               ARRAY(SELECT channel_code FROM plugin_event_channels c WHERE c.plugin_event_subscription_id=s.id) AS channels,
               ARRAY(SELECT level_code FROM plugin_event_levels l WHERE l.plugin_event_subscription_id=s.id) AS levels
               """


def _loaded[T: BaseCoreEntity](items: Iterable[T]) -> CompositeMany[T]:
    children = tuple(items)
    return CompositeMany(ids=tuple(child.id for child in children), entities=children)


@meta(description="The event directory, subscriptions and service identities used for plugin delivery")
@entities(
    OrganizationCoreEntity,
    OrganizationPluginCoreEntity,
    OrganizationJournalGrantCoreEntity,
    PluginCoreEntity,
    PluginVersionCoreEntity,
    PluginProcessCoreEntity,
    EventInstallationCoreEntity,
    PluginEventPeriodCoreEntity,
    EventServiceKeyCoreEntity,
    PluginEventCaptureCoreEntity,
    PluginEventSubscriptionCoreEntity,
    PluginEventNameCoreEntity,
    PluginEventOfferCoreEntity,
    PluginEventTypeCoreEntity,
    PluginEventJournalCoreEntity,
    PluginDependencyCoreEntity,
    PluginOptionalDependencyCoreEntity,
    ChannelEnumEntity,
    LevelEnumEntity,
)
class PluginEventStorage(CoreStorage):
    """Resolve delivery targets and contracts within the caller's transaction and lifecycle locks."""

    @staticmethod
    def _inventory_subscription(rule: Mapping[str, Any]) -> PluginEventSubscriptionCoreEntity:
        """Normalize the JSON inventory to the same fields used by the live receiver lookup."""
        return PluginEventStorage._subscription({
            "id": UUID(rule["id"]), "ordinal": rule["ordinal"], "writer_key": rule["from"],
            "receiver": rule["receiver"], "receiver_schema": rule["schema"],
            "any_event": rule["events"] == "any", "any_channel": rule["channels"] == "any",
            "any_level": rule["levels"] == "any",
            "names": () if rule["events"] == "any" else rule["events"] or (),
            "name_ids": tuple(UUID(key) for key in rule["name_ids"] or ()),
            "channels": () if rule["channels"] == "any" else rule["channels"] or (),
            "levels": () if rule["levels"] == "any" else rule["levels"] or (),
        })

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
        capture = data["capture"]
        journal = data["journal"]
        return PluginVersionCoreEntity.partial(
            **({"state": PluginVersionLifecycle(row["release_state"])} if "release_state" in row else {}),
            id=row["version_id"], version=row["version"], core_range=row["core_range"], sha256=row["sha256"],
            plugin=AssociationOne(id=plugin.id, entity=plugin), dependencies=required, optional_dependencies=optional,
            event_types=_loaded(catalog),
            event_subscriptions=_loaded(PluginEventStorage._inventory_subscription(rule) for rule in data["rules"] or ()),
            event_captures=_loaded([PluginEventCaptureCoreEntity.partial(id=UUID(capture))] if capture else []),
            event_journals=_loaded([PluginEventJournalCoreEntity.partial(
                id=UUID(journal["id"]), receiver=journal["receiver"], scope=journal["scope"],
                receiver_schema=journal["schema"],
            )] if journal else []),
        )

    async def event_inventory(
        self: PluginEventStorage | PluginRegistryStorage, *, writing: bool = False
    ) -> list[PluginVersionCoreEntity]:
        """Serialize release changes with final admission and re-read all affected versions."""
        lock = "pg_advisory_xact_lock" if writing else "pg_advisory_xact_lock_shared"
        await self._fetchval(f"SELECT {lock}(hashtext($1))", ("plugins:event-inventory",))
        return [PluginEventStorage._inventory_release(row) for row in await self._fetch(inventory_sql(), ())]

    async def event_links(
        self: PluginEventStorage | PluginRegistryStorage, organization: UUID, writer: str | None, subscriber: UUID | None,
    ) -> list[tuple[OrganizationPluginCoreEntity, PluginVersionCoreEntity]]:
        """Read selected participants of direct optional subscriptions, never the global catalog."""
        rows = await self._fetch(inventory_sql(scoped=True), (organization, writer, subscriber))
        return [
            (
                OrganizationPluginCoreEntity.partial(
                    id=row["installation"], organization_id=row["organization_id"], plugin_id=row["plugin_id"],
                    plugin_version_id=row["version_id"], state=OrganizationPluginLifecycle(row["installation_state"]),
                ),
                PluginEventStorage._inventory_release(row),
            )
            for row in rows
        ]

    @staticmethod
    async def setup_inventory(session: Any, schemas: CoreSchemas) -> list[PluginVersionCoreEntity]:
        """The caller already holds the exclusive deployment guard on this setup session."""
        rows = await session.fetch(inventory_sql(identifier(schemas.plugins)))
        return [PluginEventStorage._inventory_release(row) for row in rows]

    async def event_versions(self: PluginEventStorage | PluginRegistryStorage, versions: list[str]) -> list[PluginVersionCoreEntity]:
        """Bind the exact contract of each affected installed or explicitly reviewed release."""
        if not versions:
            return []
        rows = await self._fetch(inventory_sql(selected=True), (versions,))
        return [PluginEventStorage._inventory_release(row) for row in rows]

    async def visible_event_writers(
        self: PluginEventStorage | PluginRegistryStorage, organization: UUID, writers: list[str]
    ) -> list[PluginCoreEntity]:
        """Separate an uninstalled public offer from pending verification without revealing a private catalog."""
        rows = await self._fetch(
            """SELECT p.id::text, p.passport_id FROM plugin p
               WHERE p.passport_id=ANY($2::text[]) AND p.state='listed'
               AND (p.owner_organization_id IS NULL OR p.owner_organization_id=$1)
               AND EXISTS (SELECT 1 FROM plugin_version v WHERE v.plugin_id=p.id AND v.state='active')""",
            (organization, writers),
        )
        return [PluginCoreEntity.partial(**row) for row in rows]

    async def event_period_evidence(
        self, organization: UUID, subscriber: str, writer: str, identity: UUID,
    ) -> PluginEventPeriodCoreEntity | None:
        """Identify the immutable authorization, including an older, superseded revocation."""
        row = await self._fetchrow(
            """SELECT ep.id, ep.event_name, ep.channel_code, ep.level_code, ep.full_input,
                      ep.started_at, ep.ended_at, ep.revoked_at, ep.subscriber_organization_plugin_id,
                      ep.provider_organization_plugin_id
                 FROM plugin_event_periods ep
                 JOIN organization_plugin sub ON sub.organization_id=ep.organization_id
                     AND sub.id=ep.subscriber_organization_plugin_id
                 JOIN plugin reader ON reader.id=sub.plugin_id AND reader.passport_id=$2
                 JOIN organization_plugin src ON src.organization_id=ep.organization_id
                     AND src.id=ep.provider_organization_plugin_id
                 JOIN plugin owner ON owner.id=src.plugin_id AND owner.passport_id=$3
                WHERE ep.organization_id=$1 AND ep.id=$4""",
            (organization, subscriber, writer, identity),
        )
        if not row:
            return None
        return PluginEventPeriodCoreEntity.partial(
            id=row["id"], organization_id=organization, event_name=row["event_name"], full_input=row["full_input"],
            started_at=row["started_at"], ended_at=row["ended_at"], revoked_at=row["revoked_at"],
            subscriber=AssociationOne(id=str(row["subscriber_organization_plugin_id"])),
            provider=AssociationOne(id=str(row["provider_organization_plugin_id"])),
            channel=AssociationOne(id=row["channel_code"]), level=AssociationOne(id=row["level_code"]),
        )

    async def removal_event_losses(
        self: PluginEventStorage | PluginRegistryStorage, organization: UUID, provider: UUID,
    ) -> list[PluginEventPeriodCoreEntity]:
        """Include every outstanding revocation even after the same authority was granted again."""
        rows = await self._fetch(
            """SELECT id,subscriber_organization_plugin_id,revoked_at FROM plugin_event_periods
               WHERE organization_id=$1 AND provider_organization_plugin_id=$2
                 AND revoked_at IS NOT NULL AND reconciled_at IS NULL ORDER BY id""",
            (organization, provider),
        )
        return [
            PluginEventPeriodCoreEntity.partial(
                id=row["id"], organization_id=organization, provider=AssociationOne(id=str(provider)),
                subscriber=AssociationOne(id=str(row["subscriber_organization_plugin_id"])),
                revoked_at=row["revoked_at"], reconciled_at=None,
            )
            for row in rows
        ]

    async def removed_event_recipients(
        self: PluginEventStorage | PluginRegistryStorage, after: tuple[UUID, UUID] | None, limit: int,
    ) -> list[tuple[OrganizationCoreEntity, EventInstallationCoreEntity, PluginCoreEntity]]:
        """Page by installation identity, preserving the original subscriber interval after reinstallation."""
        rows = await self._fetch(
            """WITH RECURSIVE departed AS (
                 SELECT r.organization_id,r.id,h.valid_from_at,h.plugin_version_id,
                        g.id AS grant_id,g.generation
                 FROM organization_plugin_versions r
                 JOIN LATERAL (
                    SELECT v.valid_from_at,v.valid_to_at,v.plugin_version_id
                    FROM organization_plugin_versions v
                    WHERE v.organization_id=r.organization_id AND v.id=r.id AND v.state='enabled'
                      AND v.valid_to_at <= r.valid_from_at ORDER BY v.valid_to_at DESC LIMIT 1
                 ) h ON true
                 LEFT JOIN organization_journal_grants g ON g.organization_id=r.organization_id
                      AND g.organization_plugin_id=r.id AND g.ended_at=h.valid_to_at
                 WHERE r.state='removing' AND ($1::uuid IS NULL OR (r.organization_id,r.id)>($1,$2::uuid))
                   AND (g.id IS NOT NULL OR EXISTS (
                        SELECT FROM plugin_event_subscriptions s WHERE s.plugin_version_id=h.plugin_version_id))
                 ORDER BY r.organization_id,r.id LIMIT $3
               ), contiguous AS (
                 SELECT organization_id,id,valid_from_at FROM departed
                 UNION ALL
                 SELECT t.organization_id,t.id,v.valid_from_at FROM contiguous t
                 JOIN organization_plugin_versions v ON v.organization_id=t.organization_id AND v.id=t.id
                   AND v.valid_to_at=t.valid_from_at AND v.valid_from_at<t.valid_from_at AND v.state='enabled'
               ), starts AS (
                 SELECT organization_id,id,min(valid_from_at) AS since FROM contiguous GROUP BY organization_id,id
               )
               SELECT d.organization_id,d.id,v.plugin_id,p.passport_id,d.grant_id,d.generation,s.since
               FROM departed d JOIN starts s USING(organization_id,id)
               JOIN plugin_version v ON v.id=d.plugin_version_id JOIN plugin p ON p.id=v.plugin_id
               ORDER BY d.organization_id,d.id""",
            (after[0] if after else None, after[1] if after else None, limit),
        )
        result = []
        for row in rows:
            approval = None
            if row["grant_id"]:
                grant = OrganizationJournalGrantCoreEntity.partial(id=row["grant_id"], generation=row["generation"])
                approval = AssociationOne[OrganizationJournalGrantCoreEntity](id=grant.id, entity=grant)
            result.append((
                OrganizationCoreEntity.partial(id=str(row["organization_id"])),
                EventInstallationCoreEntity.partial(id=row["id"], since=row["since"], grant=approval),
                PluginCoreEntity.partial(id=str(row["plugin_id"]), passport_id=row["passport_id"]),
            ))
        return result

    async def unsettled_event_losses(
        self: PluginEventStorage | PluginRegistryStorage, organization: UUID | None = None, subscriber: str | None = None,
    ) -> list[tuple[PluginEventPeriodCoreEntity, PluginCoreEntity]]:
        """Read a bounded batch of durable closure obligations in commit order."""
        rows = await self._fetch(
            """SELECT ep.id,ep.organization_id,ep.revoked_at,p.id::text AS plugin_id,p.passport_id
                 FROM plugin_event_periods ep
                 JOIN organization_plugin sub ON sub.organization_id=ep.organization_id
                     AND sub.id=ep.subscriber_organization_plugin_id
                 JOIN plugin p ON p.id=sub.plugin_id
                WHERE ep.revoked_at IS NOT NULL AND ep.reconciled_at IS NULL
                  AND ($1::uuid IS NULL OR ep.organization_id=$1)
                  AND ($2::text IS NULL OR p.passport_id=$2)
                ORDER BY ep.revoked_at,ep.id LIMIT 100""",
            (organization, subscriber),
        )
        return [
            (PluginEventPeriodCoreEntity.partial(id=row["id"], organization_id=row["organization_id"],
                                                 revoked_at=row["revoked_at"]),
             PluginCoreEntity.partial(id=row["plugin_id"], passport_id=row["passport_id"]))
            for row in rows
        ]

    async def event_installations(self: PluginEventStorage | PluginRegistryStorage, organization: UUID, writer: str, *, recipient: str | None = None) -> list[EventInstallationCoreEntity]:
        directory = await self.event_directory(organization, writer, recipient=recipient)
        return list(directory.event_installations.entities) if directory else []

    async def event_directory(
        self: PluginEventStorage | PluginRegistryStorage, organization: UUID, writer: str, *, recipient: str | None = None
    ) -> OrganizationCoreEntity | None:
        """Read the address and eligible periods together, including an organization without recipients."""
        rows = await self._fetch(
            ENABLED_PERIODS + """, eligible AS (
            SELECT op.id, p.id::text AS plugin_id, p.passport_id, v.id::text AS release, h.since,
                   subs.subscriber, subs.optional,
                   CASE WHEN subs.subscriber AND $2 <> 'core' THEN COALESCE((
                       SELECT max(pr.valid_to_at) FROM periods pr
                       WHERE pr.id=op.id AND pr.valid_to_at IS NOT NULL AND NOT EXISTS (
                           SELECT 1 FROM plugin_dependency d
                           WHERE d.plugin_version_id=pr.plugin_version_id AND d.passport_id=$2
                       )
                   ), h.since) END AS required_since,
                   g.id AS grant_id, g.generation, g.started_at
            FROM starts h JOIN organization_plugin op ON op.id=h.id AND op.organization_id=$1
            JOIN plugin_version v ON v.id=op.plugin_version_id JOIN plugin p ON p.id=v.plugin_id
            CROSS JOIN LATERAL (
                SELECT EXISTS (SELECT 1 FROM plugin_event_subscriptions s
                    WHERE s.plugin_version_id=v.id AND s.writer_key=$2
                      AND ($2='core' OR EXISTS (SELECT 1 FROM plugin_dependency dep
                           WHERE dep.plugin_version_id=v.id AND dep.passport_id=$2))) AS subscriber,
                       $2 <> 'core' AND EXISTS (
                           SELECT 1 FROM plugin_optional_dependencies d
                           JOIN plugin writer ON writer.passport_id=d.passport_id
                           JOIN organization_plugin source ON source.plugin_id=writer.id
                             AND source.organization_id=op.organization_id AND source.state='enabled'
                           JOIN plugin_event_periods ep ON ep.organization_id=op.organization_id
                             AND ep.subscriber_organization_plugin_id=op.id
                             AND ep.provider_organization_plugin_id=source.id AND ep.ended_at IS NULL
                           WHERE d.plugin_version_id=v.id AND d.passport_id=$2
                       ) AS optional
            ) subs
            LEFT JOIN plugin_event_journals j ON j.plugin_version_id=v.id AND j.scope='organization'
            LEFT JOIN organization_journal_grants g ON g.organization_id=op.organization_id
                AND g.organization_plugin_id=op.id AND g.plugin_version_id=j.plugin_version_id
                AND g.wheel_digest=v.sha256 AND g.ended_at IS NULL
            WHERE ($3::text IS NULL AND (p.passport_id=$2 OR subs.subscriber OR subs.optional OR g.id IS NOT NULL)) OR p.passport_id=$3
            )
            SELECT o.id::text AS organization_id, o.code, e.id, e.plugin_id, e.passport_id, e.release, e.since,
                   e.subscriber, e.optional, e.required_since, e.grant_id, e.generation, e.started_at
            FROM organization o LEFT JOIN eligible e ON true
            WHERE o.id=$1 ORDER BY e.passport_id
            """, (organization, writer, recipient),
        )
        if not rows:
            return None
        result = []
        for row in rows:
            if row["id"] is None:
                continue
            plugin = PluginCoreEntity.partial(id=row["plugin_id"], passport_id=row["passport_id"])
            release = PluginVersionCoreEntity.partial(id=row["release"], plugin=AssociationOne(id=plugin.id, entity=plugin))
            grant = None
            if row["grant_id"]:
                approval = OrganizationJournalGrantCoreEntity.partial(
                    id=row["grant_id"], generation=row["generation"], started_at=row["started_at"],
                )
                grant = AssociationOne[OrganizationJournalGrantCoreEntity](id=approval.id, entity=approval)
            result.append(EventInstallationCoreEntity.partial(
                id=row["id"], since=row["since"], subscriber=row["subscriber"], grant=grant,
                optional=row["optional"], required_since=row["required_since"],
                release=AssociationOne(id=release.id, entity=release),
            ))
        return OrganizationCoreEntity.partial(
            id=rows[0]["organization_id"], code=rows[0]["code"],
            event_installations=AssociationMany(ids=tuple(r.id for r in result), entities=tuple(result)),
        )

    @staticmethod
    def _subscription(row: Mapping[str, Any]) -> PluginEventSubscriptionCoreEntity:
        names = tuple(PluginEventNameCoreEntity.partial(id=key, name=name)
                      for key, name in zip(row["name_ids"], row["names"], strict=True))
        return PluginEventSubscriptionCoreEntity.partial(
            id=row["id"], ordinal=row["ordinal"], writer_key=row["writer_key"], receiver=row["receiver"], receiver_schema=row["receiver_schema"],
            any_event=row["any_event"], any_channel=row["any_channel"], any_level=row["any_level"],
            names=CompositeMany(ids=tuple(row["name_ids"]), entities=names),
            channels=AssociationMany(ids=tuple(row["channels"])), levels=AssociationMany(ids=tuple(row["levels"])),
        )

    async def event_rules(self: PluginEventStorage | PluginRegistryStorage, release: str, writer: str | None) -> list[PluginEventSubscriptionCoreEntity]:
        """Read only deliverable rules, including when handover checks every writer."""
        rows = await self._fetch(
            f"""SELECT {_SUBSCRIPTION_FIELDS}
                FROM plugin_event_subscriptions s
                WHERE s.plugin_version_id=$1::text::uuid
                  AND ($2::text IS NULL OR s.writer_key=$2)
                  AND {_DELIVERABLE}
                ORDER BY s.ordinal""",
            (release, writer),
        )
        return [self._subscription(row) for row in rows]

    async def event_receiver(
        self, release: str, writer: str, ordinals: tuple[int, ...] = ()
    ) -> PluginVersionCoreEntity | None:
        """Load the capture declaration and the scoped subscriptions of the same exact release."""
        rows = await self._fetch(
            f"""
            SELECT v.id::text AS release, c.id AS capture_id, {_SUBSCRIPTION_FIELDS}
            FROM plugin_version v
            LEFT JOIN plugin_event_captures c ON c.plugin_version_id=v.id
            LEFT JOIN plugin_event_subscriptions s ON s.plugin_version_id=v.id
                AND s.writer_key=$2 AND ({_DELIVERABLE} OR s.ordinal=ANY($3::integer[]))
            WHERE v.id=$1::text::uuid ORDER BY s.ordinal
            """, (release, writer, ordinals),
        )
        if not rows:
            return None
        capture_id = rows[0]["capture_id"]
        captures = (PluginEventCaptureCoreEntity.partial(id=capture_id),) if capture_id else ()
        rules = tuple(self._subscription(row) for row in rows if row["id"] is not None)
        return PluginVersionCoreEntity.partial(
            id=rows[0]["release"],
            event_captures=CompositeMany(ids=tuple(c.id for c in captures), entities=captures),
            event_subscriptions=CompositeMany(ids=tuple(r.id for r in rules), entities=rules),
        )

    async def delivery_process(self, organization: UUID, release: str) -> PluginProcessCoreEntity | None:
        row = await self._fetchrow(
            """SELECT pr.id::text, pr.address, p.id::text AS owner, p.name, p.passport_id
               FROM organization_plugin op
               JOIN plugin_version v ON v.id=op.plugin_version_id
               JOIN plugin p ON p.id=v.plugin_id
               JOIN plugin_process pr ON pr.plugin_version_id=v.id AND pr.kind='backend'
               WHERE op.organization_id=$1 AND op.state='enabled' AND v.id=$2::text::uuid""",
            (organization,release))
        if not row:
            return None
        plugin = PluginCoreEntity.partial(id=row["owner"], name=row["name"], passport_id=row["passport_id"])
        active = PluginVersionCoreEntity.partial(id=release,plugin=AssociationOne(id=plugin.id,entity=plugin))
        return PluginProcessCoreEntity.partial(id=row["id"],address=row["address"],
                                                 plugin_version=AssociationOne(id=release,entity=active))

    async def event_process_key(self: PluginEventStorage | PluginRegistryStorage, process: str) -> EventServiceKeyCoreEntity | None:
        row = await self._fetchrow("SELECT id, process_name, key_hash, revoked_at FROM event_service_keys WHERE process_name=$1", (process,))
        return EventServiceKeyCoreEntity.partial(**row) if row else None

    async def revoke_event_key(self, process: str, now: datetime) -> None:
        await self._execute(
            "UPDATE event_service_keys SET revoked_at=$2, updated_at=$2 WHERE process_name=$1 AND revoked_at IS NULL",
            (process, now),
        )

    async def save_event_key(self, item: EventServiceKeyCoreEntity) -> None:
        await self._execute(
            """INSERT INTO event_service_keys (id,process_name,key_hash,revoked_at,created_at,updated_at)
               VALUES ($1,$2,$3,$4,$5,$6)
               ON CONFLICT (process_name) DO UPDATE SET key_hash=EXCLUDED.key_hash, revoked_at=EXCLUDED.revoked_at,
               updated_at=EXCLUDED.created_at WHERE event_service_keys.key_hash<>EXCLUDED.key_hash""",
            (item.id, item.process_name, item.key_hash, item.revoked_at, item.created_at, item.updated_at),
        )

    async def event_writer(self: PluginEventStorage | PluginRegistryStorage, key_hash: str | None, release_id: str | None = None) -> PluginVersionCoreEntity | None:
        """Load one exact release and its plugin from the reviewed capture registry."""
        rows = await self._fetch(
            "SELECT p.id::text AS plugin_id, p.passport_id, v.id::text AS id, v.service_key_hash"
            " FROM plugin_version v JOIN plugin p ON p.id=v.plugin_id"
            " JOIN plugin_event_captures c ON c.plugin_version_id=v.id"
            " WHERE v.service_key_hash IS NOT NULL AND (v.service_key_hash=$1 OR v.id=$2::text::uuid)"
            " AND EXISTS (SELECT 1 FROM organization_plugin op WHERE op.plugin_version_id=v.id"
            " AND op.state IN ('enabled', 'disabled')) LIMIT 2", (key_hash, release_id),
        )
        if len(rows) != 1:
            return None
        row = rows[0]
        plugin = PluginCoreEntity.partial(id=row["plugin_id"], passport_id=row["passport_id"])
        return PluginVersionCoreEntity.partial(
            id=row["id"], service_key_hash=row["service_key_hash"],
            plugin=AssociationOne[PluginCoreEntity](id=plugin.id, entity=plugin),
        )

    async def event_organization(self, organization: str) -> OrganizationCoreEntity | None:
        row = await self._fetchrow("SELECT id::text, code FROM organization WHERE id=$1::text::uuid", (organization,))
        return OrganizationCoreEntity.partial(**row) if row else None

    async def event_capture(self, release: str) -> PluginEventCaptureCoreEntity | None:
        row = await self._fetchrow("SELECT id FROM plugin_event_captures WHERE plugin_version_id=$1::text::uuid", (release,))
        return PluginEventCaptureCoreEntity.partial(**row) if row else None

    async def enabled_event_writer(self, organization: str, release: str) -> OrganizationPluginCoreEntity | None:
        row = await self._fetchrow(
            "SELECT id::text FROM organization_plugin WHERE organization_id=$1::text::uuid"
            " AND plugin_version_id=$2::text::uuid AND state='enabled'", (organization, release),
        )
        return OrganizationPluginCoreEntity.partial(id=row["id"]) if row else None

    async def event_declaration(
        self, release: str, event: str, channel: str, level: str,
    ) -> PluginEventTypeCoreEntity | None:
        row = await self._fetchrow(
            "SELECT t.id, t.payload_schema, offer.id AS offer_id FROM plugin_event_types t"
            " LEFT JOIN plugin_event_offers offer ON offer.plugin_event_type_id=t.id"
            " AND offer.channel_code=$3 AND offer.level_code=$4"
            " WHERE t.plugin_version_id=$1::text::uuid AND t.name=$2", (release, event, channel, level),
        )
        if not row:
            return None
        ids = (row["offer_id"],) if row["offer_id"] else ()
        return PluginEventTypeCoreEntity.partial(
            id=row["id"], payload_schema=row["payload_schema"], offers=CompositeMany[PluginEventOfferCoreEntity](ids=ids),
        )
