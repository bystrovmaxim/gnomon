"""Never skip a head after its authority changed."""

from uuid import uuid4

import pytest

from tests.events_host.fixtures import database as database
from tests.events_host.fixtures import observer, service
from tests.events_host.fixtures import packaged as packaged


@pytest.mark.parametrize("database", ["optional-skip"], indirect=True)
async def test_skip_rechecks_the_original_optional_period_and_recovers_only_the_same_decision(database, monkeypatch):
    from datetime import UTC, datetime

    from maxitor.core.actions.event_status_action import EventStatusAction, StatusParams
    from maxitor.core.errors import ConflictError
    from maxitor.core.plugins.actions.skip_delivery_action import SkipDeliveryAction, SkipDeliveryParams
    from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
    from maxitor.core.roles import AccountRole
    from maxitor.core.tab_account import TabAccount
    from maxitor_plugin_sdk.events.machine import EventMachine

    from aoa.action_machine.context.context import Context
    from tests.events_host.fixtures import ORG, WRITER, install, offered, period, publish, subscribe

    actor, session = str(uuid4()), str(uuid4())
    member = {"id": ORG, "user_id": str(uuid4()), "is_admin": True}

    async def organization_for(self, code, account):
        assert account == actor and code == "atlas"
        return member

    async def organization_lock(self, organization):
        assert organization == ORG
        return datetime.now(UTC)

    monkeypatch.setattr(PluginsStorage, "organization_for", organization_for)
    monkeypatch.setattr(PluginsStorage, "organization_lock", organization_lock)
    machine = EventMachine().machine
    context = Context(user=TabAccount(user_id=actor, session_id=session, roles=(AccountRole,), review_tab="current"))
    db = await observer(database)
    store = PluginsStorage(connection_params=database["app"])
    await store.open()
    resources = {}
    subscriber = "io.test.reader"
    try:
        await publish(db, "Added")
        installation, version = await install(db, subscriber, optional=True)
        await subscribe(db, version, "Added")
        original = await period(db, installation, "Added")
        async with service(database, resources=resources) as client:
            connections = {"plugins": store, "event_intake": resources["intake"]}

            async def status():
                return await machine.run(context, EventStatusAction(), StatusParams(code="atlas"), connections)

            async def skip(head):
                request = SkipDeliveryParams(
                    code="atlas", subscriber=head.subscriber, event_id=head.event_id, position=head.position
                )
                return await machine.run(context, SkipDeliveryAction(), request, connections)

            assert (await client.submit([offered("Added"), offered("Added")])).is_success
            await db.execute("UPDATE event_deliveries SET attempts=1,last_error_code='offline'")
            head = (await status()).queues[0]
            assert head.depth == 2 and head.writer == WRITER and not head.can_skip
            with pytest.raises(ConflictError):
                await skip(head)
            await db.execute(
                "UPDATE event_deliveries SET last_failed_delivery_at=now(),last_error_code='timeout' WHERE position=1"
            )
            current = await status()
            assert current.queues[0].can_skip and current.queues[0].head is None
            assert str(original) not in current.model_dump_json() and "Coffee" not in current.model_dump_json()
            earlier = await period(db, installation, "Renamed", end=datetime.now(UTC))
            await db.execute("UPDATE plugin_event_periods SET revoked_at=ended_at WHERE id=$1", earlier)
            paused = (await status()).queues[0]
            assert not paused.can_skip and paused.error == "unavailable"
            with pytest.raises(ConflictError):
                await skip(head)
            await db.execute("UPDATE plugin_event_periods SET reconciled_at=now() WHERE id=$1", earlier)
            first = await skip(head)
            assert first.stopped and await skip(head) == first
            member["user_id"] = str(uuid4())
            with pytest.raises(ConflictError):
                await skip(head)
            await db.execute(
                "UPDATE event_deliveries SET last_failed_delivery_at=now(),last_error_code='timeout' WHERE position=2"
            )
            second = (await status()).queues[0]
            assert second.position == 2 and second.can_skip
            end = datetime.now(UTC)
            await db.execute(
                "UPDATE plugin_event_periods SET ended_at=$2,revoked_at=$2,updated_at=$2 WHERE id=$1", original, end
            )
            await period(db, installation, "Added", end)
            fresh = await status()
            assert not fresh.queues[0].can_skip and fresh.queues[0].error == "revoked"
            assert fresh.resolutions[0].skipped == 1
            with pytest.raises(ConflictError):
                await skip(second)
            assert await db.fetchval("SELECT count(*) FROM event_skips") == 1
    finally:
        await store.close()
        await db.close()
