"""Event sources and journal grants for the in-memory marketplace."""

from maxitor.core.plugins.entities import OrganizationJournalGrantCoreEntity


class MemoryEventReadings:
    """Resolve event access against the same tables the organization actions update."""

    async def removal_event_losses(self, organization, provider):
        return [p for p in self.intervals if p.organization_id == organization and p.provider.id == str(provider)
                and p.revoked_at is not None and p.reconciled_at is None]

    async def removed_event_recipients(self, after, limit):
        return []

    async def unsettled_event_losses(self, organization=None, subscriber=None):
        return []

    async def event_sources(self, organization):
        from maxitor.core.plugins.entities import PluginCoreEntity, PluginVersionCoreEntity

        from aoa.action_machine.domain import AssociationOne, CompositeMany

        return [
            PluginVersionCoreEntity.partial(
                id=row["version_id"],
                version=self._version_of(row["version_id"])["version"],
                plugin=AssociationOne(
                    id=row["passport_id"], entity=PluginCoreEntity.partial(passport_id=row["passport_id"])
                ),
                event_captures=CompositeMany(ids=()),
            )
            for row in await self.enabled_plugins(organization)
        ]

    async def event_installations(self, organization, writer, *, recipient=None):
        from types import SimpleNamespace
        from uuid import UUID

        return [
            SimpleNamespace(id=UUID(row["id"]), since=row["created_at"], grant=None)
            for row in self.tables["organization_plugin"]
            if row["organization_id"] == str(organization)
            and row["state"] == "enabled"
            and self._plugin_by("id", row["plugin_id"])["passport_id"] == (recipient or writer)
        ]

    async def last_journal_grant(self, organization):
        from uuid import UUID

        from aoa.action_machine.domain import AssociationOne

        for row in reversed(self.tables["organization_journal_grants"]):
            if row["organization_id"] == organization:
                return OrganizationJournalGrantCoreEntity.partial(
                    id=UUID(row["id"]),
                    organization_id=UUID(organization),
                    organization_plugin=AssociationOne(id=row["organization_plugin_id"]),
                    plugin_version=AssociationOne(id=row["plugin_version_id"]),
                    generation=UUID(row["generation"]),
                    wheel_digest=row["wheel_digest"],
                    started_at=row["started_at"],
                    ended_at=row["ended_at"],
                )
        return None

    async def journal_generation(self, organization, installation, version, digest):
        for row in self.tables["organization_plugin"]:
            if (row["organization_id"], row["id"], row["plugin_version_id"], row["state"]) == (
                organization,
                installation,
                version,
                "enabled",
            ) and self._version_of(version)["sha256"] == digest:
                grant = await self.last_journal_grant(organization)
                if grant and not grant.ended_at and grant.wheel_digest == digest:
                    return str(grant.generation)
        return None

    async def event_versions(self, versions):
        return [self.contracts[key] for key in versions if key in self.contracts]

    async def event_inventory(self, *, writing=False):
        return list(self.contracts.values())

    async def visible_event_writers(self, organization, writers):
        from maxitor.core.plugins.entities import PluginCoreEntity

        return [
            PluginCoreEntity.partial(passport_id=p["passport_id"])
            for p in self.tables["plugin"]
            if p["passport_id"] in writers and p["state"] == "listed" and self._visible(p, str(organization))
        ]

    async def event_rules(self, release, writer):
        contract = self.contracts[release]
        optional = {d.passport_id for d in contract.optional_dependencies.entities}
        return [
            r
            for r in contract.event_subscriptions.entities
            if r.writer_key not in optional and (writer is None or r.writer_key == writer)
        ]

    async def event_periods(self, organization, writer, subscriber, *, endpoint=None, at=None):
        return [
            p
            for p in self.intervals
            if p.organization_id == organization
            and str(endpoint) in (p.subscriber.id, p.provider.id)
            and p.ended_at is None
        ]

    async def active_period(self, organization, installation):
        from maxitor.core.datamodel.plugins.event_installation import EventInstallationCoreEntity

        (row,) = [
            r
            for r in self.tables["organization_plugin"]
            if r["id"] == str(installation) and r["organization_id"] == str(organization)
        ]
        return EventInstallationCoreEntity.partial(id=installation, since=row["created_at"])

    async def open_event_period(self, period):
        self.intervals.append(period)

    async def end_event_periods(self, organization, ids, at):
        self.intervals[:] = [
            p.model_copy(update={"ended_at": at}) if p.id in ids and p.organization_id == organization else p
            for p in self.intervals
        ]
