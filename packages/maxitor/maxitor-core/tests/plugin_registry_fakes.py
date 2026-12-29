"""Registry queries for the same in-memory releases and runtime processes as the plugin gateway."""

from __future__ import annotations

import uuid
from datetime import datetime

from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage

from tests.plugin_runtime_fakes import MemoryRuntimeReadings


class MemoryRegistryReadings(MemoryRuntimeReadings):
    """Use the real registry projections over rows supplied by the test organization."""

    clock: datetime

    async def reference_organization(self, organization):
        for row in self.core.tables["organization"]:
            if row["id"] == str(organization):
                return await self.gateway_organization(row["code"])
        return None

    async def gateway_organization(self, code):
        from maxitor.core.entities import OrganizationCoreEntity

        return next(
            (
                OrganizationCoreEntity.partial(id=o["id"], code=code)
                for o in self.core.tables["organization"]
                if o["code"] == code
            ),
            None,
        )

    async def active_member(self, organization, account):
        from maxitor.core.entities import UserCoreEntity

        for user in self.core.tables['"user"']:
            if user["organization_id"] == organization and user["account_id"] == account and user["status"] == "active":
                return UserCoreEntity.partial(
                    id=user["id"],
                    is_admin=user["is_admin"],
                    created_at=user["created_at"],
                    updated_at=user.get("updated_at"),
                )
        return None

    async def running(self, version, kind):
        from maxitor.core.plugins.entities import PluginProcessCoreEntity

        return next(
            (
                PluginProcessCoreEntity.partial(kind=kind, address=p["address"])
                for p in self.tables["plugin_process"]
                if p["version_id"] == version and p["kind"] == kind
            ),
            None,
        )

    async def keyed_release(self, digest):
        from maxitor.core.plugins.entities import PluginVersionCoreEntity

        return next(
            (
                PluginVersionCoreEntity.partial(id=v["id"])
                for v in self.tables["plugin_version"]
                if v.get("service_key_hash") == digest
            ),
            None,
        )

    access_periods = PluginRegistryStorage.access_periods
    selections = PluginRegistryStorage.selections
    releases = PluginRegistryStorage.releases
    _children = PluginRegistryStorage._children

    async def _fetch(self, query, params=None):
        if "FROM starts s JOIN organization_plugin_versions" in query:
            return [
                {
                    "id": row.get("id", row["plugin_id"]),
                    "plugin_id": row["plugin_id"],
                    "state": row["state"],
                    "valid_from_at": row.get("created_at", self.clock) if row["state"] == "enabled" else None,
                }
                for row in self.tables["organization_plugin"]
                if row["organization_id"] == str(params[0]) and row["state"] in ("enabled", "removed")
            ]
        if "AS registry_period" in query:
            return [
                {
                    **row,
                    "id": row.get("id", row["plugin_id"]),
                    "created_at": row.get("created_at", self.clock),
                    "since": row.get("updated_at") or row.get("created_at", self.clock),
                    "updated_at": row.get("updated_at"),
                }
                for row in self.tables["organization_plugin"]
                if row["organization_id"] == params[0] and row["state"] != "removed"
            ]
        if "AS protected" in query:
            return self._protected_releases(params[0])
        for table in ("plugin_dependency", "plugin_optional_dependencies", "plugin_node"):
            if f"FROM {table} " in " ".join(query.split()):
                found = []
                for row in self.tables[table]:
                    if row["plugin_version_id"] in params[0]:
                        data = dict(row)
                        data["version_id"] = data.pop("plugin_version_id")
                        data.setdefault(
                            "id", uuid.uuid4() if table == "plugin_optional_dependencies" else str(uuid.uuid4())
                        )
                        found.append(data)
                return found
        raise AssertionError(query)

    def _protected_releases(self, versions):
        from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID

        result = []
        for key in versions:
            release = self._version_of(key)
            owner = self._plugin_by("id", release["plugin_id"])
            contract = getattr(self, "contracts", {}).get(key)
            rules = contract.event_subscriptions.entities if contract else ()
            result.append(
                dict(
                    release,
                    subscription_ids=[r.id for r in rules],
                    subscription_writers=[r.writer_key for r in rules],
                    name=owner["name"],
                    title=owner["title"],
                    passport_id=owner["passport_id"],
                    protected=owner["passport_id"] == JOURNAL_ID or release.get("protected", False),
                )
            )
        return result
