"""Use real AOA actions with a controlled private HTTP boundary."""

from datetime import UTC, datetime
from uuid import uuid4

import httpx
from events_host import service
from fixtures_events import install, offered, publish, subscribe
from maxitor_plugin_sdk.events.machine import EventMachine

from aoa.action_machine.context import Context, UserInfo


async def queued(database, db, event, *, count=3, subscribers=("io.test.reader",)):
    await publish(db, event)
    for key in subscribers:
        _, version = await install(db, key)
        await subscribe(db, version, event)
    rows = [offered(event) for _ in range(count)]
    async with service(database) as client:
        response = await client.submit(rows)
        assert response.status_code == 200
    return rows


class Worker:
    def __init__(self, database, handler, *, resolve=None, pool=None):
        from maxitor.core.extension_api.delivery import TargetResult
        from maxitor_events.gateways.receiver_gateway import ReceiverGateway

        async def target(params):
            return TargetResult(
                status="ready",
                endpoint="http://127.0.0.1:8021/p/reader/api/atlas/events/input",
                token="test-only",
                release=str(uuid4()),
            )

        self.gateway = ReceiverGateway(resolve or target, transport=httpx.MockTransport(handler))
        self.database = database
        self.pool = pool
        self.machine = EventMachine().machine

    async def run(self, action, params, *, worker=False):
        from maxitor_events.storage.events_storage import EventsStorage

        store = (
            EventsStorage(pool=self.pool)
            if self.pool is not None
            else EventsStorage(connection_params=self.database["ext_events"])
        )
        await store.open()
        try:
            connections = {"events": store}
            if worker:
                connections["receiver"] = self.gateway
            return await self.machine.run(
                Context(user=UserInfo(user_id="events", roles=())), action(), params, connections
            )
        finally:
            await store.close()

    async def step(self, at=None):
        from maxitor_events.actions.deliver_events_action import DeliverEventsAction, DeliverParams

        return await self.run(DeliverEventsAction, DeliverParams(now=at or datetime.now(UTC)), worker=True)
