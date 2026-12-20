"""Build the guarded registry from the exact wheel bytes staged on the temporary host."""

import hashlib
import secrets
from datetime import timedelta
from uuid import UUID, uuid4

from events_host import BIRCH, ORG
from fixtures_events import BEGIN
from maxitor.core.plugins.actions.apply_event_periods_action import ApplyEventPeriodsAction, ApplyEventPeriodsParams
from maxitor.core.plugins.actions.resolve_event_subscriptions_action import (
    EventSubscriptionsParams,
    ResolveEventSubscriptionsAction,
)
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import REGISTRY_ENTITIES, PluginRegistryStorageWrapper
from maxitor.core.plugins.wheel import read_wheel
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.extensions.release import Release as ExtensionRelease

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta

from .optional_build import NOTES, OBSERVER, WRITER


@meta(description="Event stand with a controlled organization clock")
@entities(*REGISTRY_ENTITIES)
class FixtureRegistryStorage(PluginRegistryStorage):
    """Run the real locks but advance the organization's clock at controlled test instants."""

    async def organization_lock(self, organization_id):
        await super().organization_lock(organization_id)
        return self.case.now

    def selected_extensions(self):
        return (ExtensionRelease("events", self.case.events_version),)


class Registry:
    subscriber = OBSERVER

    def __init__(self, root, db, conn, child, variant):
        self.root, self.db, self.conn, self.child = root, db, conn, child
        self.admin, self.member, self.user = db["admin"], db["member"], db["users"][ORG]
        self.machine = EventMachine().machine
        self.registry = FixtureRegistryStorage(connection_params=db["app"])
        self.registry.case = self
        self.now = BEGIN.replace(hour=10)
        self.variant = variant
        self.ids, self.plugins, self.releases, self.secrets, self.digests = {}, {}, {}, {}, {}
        self.events_version = next((root / "wheels").glob("maxitor_extension_events-*.whl")).name.split("-")[1]

    def advance(self, **duration):
        self.now += timedelta(**(duration or {"seconds": 1}))
        return self.now

    async def list_release(self, variant):
        if variant in self.releases:
            return self.releases[variant]
        patterns = {"notes": "wheels/maxitor_plugin_template-*.whl", "journal": "wheels/maxitor_plugin_event_log-*.whl"}
        (path,) = self.root.glob(patterns.get(variant, f"optional/{variant}/*.whl"))
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        wheel = read_wheel(data, expected_sha256=digest)
        doc = wheel.passport
        key = doc["id"]
        plugin = self.plugins.get(key, uuid4())
        version = uuid4()
        secret = secrets.token_hex(32)
        async with self.registry.transaction():
            if key not in self.plugins:
                await self.registry.insert(
                    "plugin",
                    dict(
                        id=str(plugin),
                        passport_id=key,
                        name=doc["name"],
                        title=doc["title"],
                        description=doc["description"],
                        state="listed",
                        owner_organization_id=None,
                        created_at=BEGIN,
                        updated_at=None,
                    ),
                    BEGIN,
                    None,
                    "ListFixture",
                )
            await self.registry.insert(
                "plugin_version",
                dict(
                    id=str(version),
                    plugin_id=str(plugin),
                    version=doc["version"],
                    state="draft",
                    sha256=digest,
                    purl="pkg:pypi/" + path.name.split("-")[0] + "@" + doc["version"],
                    service_key_hash=hashlib.sha256(secret.encode()).hexdigest(),
                    deployed_at=BEGIN,
                    created_at=BEGIN,
                ),
                BEGIN,
                None,
                "ListFixture",
            )
        # The application opens the draft. Only the installer's login can publish immutable declarations.
        installer = PluginRegistryStorage(connection_params=self.db["installer"])
        await installer.open()
        try:
            async with installer.transaction():
                await installer.publish_release(
                    {"plugin_id": str(plugin), "id": str(version)}, str(plugin), wheel, [], "ListFixture"
                )
        finally:
            await installer.close()
        await self.conn.execute(
            """INSERT INTO plugin_process(id,plugin_version_id,kind,address,started_at,failures,updated_at)
               VALUES ($1,$2,'backend','http://127.0.0.1:8040',$3,0,$3)""",
            uuid4(),
            version,
            BEGIN,
        )
        self.plugins[key], self.releases[variant] = plugin, version
        self.secrets[variant], self.digests[variant] = secret, digest
        return version

    async def install(self, variant, org=ORG):
        key = {"notes": NOTES, "writer": WRITER, "writer_additive": WRITER}.get(variant, OBSERVER)
        version = await self.list_release(variant)
        identity = uuid4()
        async with self.registry.transaction():
            await self.registry.deployment_guard(organization=org)
            at = await self.registry.organization_lock(org)
            await self.registry.insert(
                "organization_plugin",
                dict(
                    id=str(identity),
                    organization_id=org,
                    plugin_id=str(self.plugins[key]),
                    plugin_version_id=str(version),
                    state="enabled",
                    reason=None,
                    installed_by=self.db["users"][org],
                    created_at=at,
                    updated_at=None,
                ),
                at,
                None,
                "SelectFixture",
            )
            await self.machine.run(
                Context(user=UserInfo(user_id=self.admin, roles=(AccountRole,))),
                ApplyEventPeriodsAction(),
                ApplyEventPeriodsParams(organization=UUID(org), changed_at=at),
                {REGISTRY: PluginRegistryStorageWrapper(self.registry)},
            )
        if org == ORG:
            self.ids[key] = identity
        return identity

    async def rules(self, org=ORG):
        async with self.registry.transaction():
            await self.registry.deployment_guard()
            await self.registry.lifecycle_guard(org, exclusive=False)
            snapshot = await self.machine.run(
                Context(user=UserInfo(user_id=self.admin, roles=(AccountRole,))),
                ResolveEventSubscriptionsAction(),
                EventSubscriptionsParams(organization=UUID(org)),
                {REGISTRY: PluginRegistryStorageWrapper(self.registry)},
            )
            return [rule for rule in snapshot.rules if rule.subscriber_key == OBSERVER]

    async def populate(self):
        if self.variant in ("optional", "mixed", "separate", "grouped", "overlap"):
            for org in (ORG, BIRCH):
                await self.install("writer", org)
        self.installation = await self.install(self.variant)
        self.release = self.releases[self.variant]
        if self.variant == "standalone":
            assert NOTES not in self.plugins and NOTES not in self.ids
            inactive = await self.rules()
            assert len(inactive) == 2 and not any(rule.matches for rule in inactive)
            await self.list_release("notes")
            assert NOTES not in self.ids and not any(rule.matches for rule in await self.rules())
        await self.install("notes")
        await self.install("notes", BIRCH)
        await self.install(self.variant, BIRCH)
        if self.variant == "standalone":
            for org in (ORG, BIRCH):
                rules = await self.rules(org)
                assert len(rules) == 2 and all(rule.reason == "connected" for rule in rules)
        await self.list_release("journal")
