"""Event sources and journal grants for the in-memory marketplace."""

from maxitor.core.plugins.entities import OrganizationJournalGrantCoreEntity


class MemoryEventReadings:
    """Resolve event access against the same tables the organization actions update."""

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
