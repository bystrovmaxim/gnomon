"""Exercise a packaged subscriber against real registry and queue transactions."""

import json
from contextlib import AsyncExitStack, asynccontextmanager
from uuid import uuid4

from events_host import ORG
from fixtures_events import offered
from maxitor.core.extensions.event_intake import INTAKE
from maxitor.core.plugins.actions.controlled_handover_action import ControlledHandoverAction, HandoverParams
from maxitor.core.plugins.handover_controller import HandoverController
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor_plugin_sdk.events.identity import identity
from maxitor_plugin_sdk.events.sender import Sender
from maxitor_plugin_sdk.events.writer_handover import WriterHandover

from aoa.action_machine.context import Context, UserInfo

from .optional_build import OBSERVER, WRITER
from .optional_database import fresh_registry
from .optional_operations import OptionalOperations
from .optional_registry import FixtureRegistryStorage, Registry
from .optional_transport import transport
from .scenario import ack, invitation


class OptionalCase(Registry, OptionalOperations):
    writer_variant = "writer"

    async def restart(self, *, reconcile=True):
        await self.service.aclose()
        self.endpoint = await self.service.enter_async_context(
            transport(self.root, self.db, self.conn, self.variant, release=self.release)
        )
        self.worker_key = self.endpoint.worker_key
        if reconcile:
            await self.reconcile()

    async def count(self, organization=None):
        return await self.endpoint.count(organization)

    async def mark(self, organization=None):
        return await self.endpoint.mark(organization)

    async def receive(self, request):
        if request.url.path.startswith("/p/optional_observer/api/"):
            return await self.endpoint.receive(request)
        assert request.url.path.startswith(("/p/notes/api/", "/p/event_log/api/"))
        return ack(json.loads(request.content))

    def worker(self, handler=None):
        return self.endpoint.worker(handler or self.receive)

    async def send(self, rows, writer="notes"):
        secret = (
            self.endpoint.web_key
            if writer == "core"
            else self.secrets[self.writer_variant if writer == "writer" else writer]
        )
        async with self.endpoint.publisher(secret) as client:
            response = await client.submit(rows)
            assert response.status_code == 200, response.status_code
            assert response.json()["results"] == [{"id": item["id"], "status": "accepted"} for item in rows]
        return rows

    async def submit(self, writer, count=1, *, org=None, written_at=None, renamed=False):
        records = []
        for _ in range(count):
            code = str(org or ORG)
            if writer == "core":
                row = invitation()
                row["fields"]["organization_id"] = code
            elif renamed:
                row = offered("ItemRenamedEvent", fields=dict(item_id=str(uuid4()), old_title="Old", new_title="New"))
            else:
                row = offered("ItemAddedEvent", fields=dict(item_id=str(uuid4()), title="Test"))
            at = written_at or self.now
            row["id"], row["written_at"] = identity(int(at.timestamp()) * 10**9 + at.microsecond * 1000)
            row["organization_id"] = code
            records.append(row)
        return await self.send(records, writer)

    async def switch(self, variant, *, at=None):
        """Recheck both directions and ask the live sender to pause before the final switch."""
        is_writer = variant in ("writer", "writer_additive")
        owner = WRITER if is_writer else OBSERVER
        initial = self.writer_variant if is_writer else self.variant
        target = await self.list_release(variant)
        if at is not None:
            assert at > self.now
            self.now = at
        else:
            self.advance()
        proposal = HandoverParams(
            organization=ORG,
            installation=self.ids[owner],
            source=self.releases[initial],
            target=target,
            digest=self.digests[variant],
        )
        async with self.endpoint.publisher(self.secrets[initial]) as client:
            sender = Sender(f"{owner}/{proposal.source}", client)
            control = HandoverController(
                proposal, sender.owner, WriterHandover(sender), 5, current_approval=self.registry.journal_access,
            )
            result = await self.machine.run(
                Context(user=UserInfo(user_id="installer", roles=(InstallerRole,))),
                ControlledHandoverAction(),
                proposal,
                {REGISTRY: self.installer, INTAKE: self.endpoint.resources["intake"], "handover": control},
            )
        if result.switched:
            if is_writer:
                self.writer_variant = variant
            else:
                self.variant, self.release = variant, target
                await self.endpoint.select(variant, target)
        return result


@asynccontextmanager
async def prepare(root, state, name, variant="standalone", *, start=None):
    async with fresh_registry(root, state, name) as (db, conn, child), AsyncExitStack() as stack:
        case = OptionalCase(root, db, conn, child, variant)
        case.installer = FixtureRegistryStorage(connection_params=db["installer"])
        case.installer.case = case
        for store in (case.registry, case.installer):
            await store.open()
            stack.push_async_callback(store.close)
        if start is not None:
            case.now = start
        await case.populate()
        case.service = await stack.enter_async_context(AsyncExitStack())
        await case.restart()
        yield case
