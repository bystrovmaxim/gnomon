"""Administrative and operator access are independent even when delivery is unavailable."""

from uuid import uuid4

import pytest
from maxitor.core.settings import CoreSettings
from maxitor_plugin_sdk.events.identity import identity

from tests.events_host.fixtures import database as database
from tests.events_host.fixtures import observer, service
from tests.events_host.fixtures import packaged as packaged
from tests.test_plugins_page import CODE
from tests.test_plugins_page import world as world

STATUS = f"/api/v1/organizations/{CODE}/plugins/events/status"


def test_status_scopes_and_unauthorized_intervention(world):
    answer = world.client.get(STATUS)
    assert answer.status_code == 200 and answer.json()["available"] is False
    assert world.client.get(STATUS.replace(CODE, "elsewhere")).status_code == 404
    assert world.client.get("/api/v1/events/status").status_code in (403, 404)
    assert world.client.post("/api/v1/events/health", json={}).status_code in (401, 403, 422)
    assert (
        world.client.post(
            "/api/v1/plugins/events/skip",
            json={"code": CODE, "subscriber": "io.test.reader", "position": 1, "event_id": identity()[0]},
            headers={"x-maxitor-tab": "expired", "x-maxitor-tab-revision": "0"},
        ).status_code
        == 403
    )


def test_operator_settings_reject_a_malformed_or_duplicate_identity(monkeypatch):
    monkeypatch.setenv("MAXITOR_GATEWAY_KEY_FILE", "test.pem")
    account = str(uuid4())
    monkeypatch.setenv("MAXITOR_SESSION_SECRET", "secret")
    monkeypatch.setenv("MAXITOR_EVENTS_OPERATOR_ACCOUNTS", account)
    assert CoreSettings.from_environment().event_operators == frozenset({account})
    for invalid in ("administrator", account + "," + account, ","):
        monkeypatch.setenv("MAXITOR_EVENTS_OPERATOR_ACCOUNTS", invalid)
        with pytest.raises(ValueError, match="OPERATOR"):
            CoreSettings.from_environment()


async def test_writer_samples_are_authenticated_independent_and_recover(database):
    db = await observer(database)
    resources = {}
    try:
        async with service(database, resources=resources, MAXITOR_EVENTS_PENDING_ALERT_BYTES=32) as client:
            intake = resources["intake"]
            sample = {
                "pending_bytes": 32,
                "oldest_pending_at": "2026-01-01T00:00:00Z",
                "failures": 1,
                "limit_refusals": 1,
                "refusals": 1,
                "error": "refused",
            }
            response = await client.health(sample)
            assert response.status_code == 200
            assert (await client.health({**sample, "writer": "other"})).status_code == 422
            assert (await client.health({**sample, "error": "private value"})).status_code == 422
            status = await intake.status(None)
            assert len(status.writers) == 1 and "pending_bytes" in status.writers[0].alarms
            assert status.writers[0].refusals == 1
            await db.execute("UPDATE event_writer_statuses SET reported_at=now()-interval '2 minutes'")
            assert "stale" in (await intake.status(None)).writers[0].alarms
            assert (
                await client.health({**sample, "pending_bytes": 0, "error": None, "oldest_pending_at": None})
            ).is_success
            assert not (await intake.status(None)).writers[0].alarms
            assert not (await intake.status(uuid4())).writers
            from tests.events_host.fixtures import offered

            bad = {**offered("SecretEvent"), "writer": "core"}
            assert (await client.submit([bad])).json()["results"][0]["status"] == "refused"
            rejected = (await intake.status(None)).refusals
            assert len(rejected) == 1 and str(rejected[0].event_id) == str(bad["id"])
            assert rejected[0].reason == "invalid_record" and "Coffee" not in rejected[0].model_dump_json()
            assert not (await intake.status(uuid4())).refusals
    finally:
        await db.close()


async def test_real_queue_alarms_at_equality_and_recovery_are_organization_scoped(database):
    import json
    from datetime import UTC, datetime, timedelta
    from uuid import UUID

    import httpx

    from tests.events_host.fixtures import BIRCH, ORG, Worker, queued

    db = await observer(database)
    resources = {}

    async def fail(request):
        raise httpx.ReadError("private http://writer/password")

    async def receive(request):
        return httpx.Response(200, json={"received": True, "id": json.loads(request.content)["id"]})

    try:
        rows = await queued(database, db, "FailedEvent", count=2)
        now = datetime.now(UTC) + timedelta(seconds=5)
        assert (await Worker(database, fail).step(now)).status == "retry"
        async with service(
            database, resources=resources, MAXITOR_EVENTS_QUEUE_ALERT_DEPTH=2, MAXITOR_EVENTS_ATTEMPT_ALERT_COUNT=1
        ):
            intake = resources["intake"]
            assert not (await intake.status(UUID(str(BIRCH)))).queues
            snapshot = await intake.status(UUID(str(ORG)))
            assert len(snapshot.queues) == 1 and not snapshot.writers
            head = snapshot.queues[0]
            assert head.depth == 2 and head.attempts == 1 and str(head.event_id) == str(rows[0]["id"])
            assert head.writer == "io.test.notes" and head.can_skip and not head.in_flight
            assert head.head is not None and "head" not in head.model_dump()
            assert {"attempts", "depth"} <= set(head.alarms)
            assert (await intake.status(None)).queues[0].event_id == head.event_id
            assert all(
                s not in snapshot.model_dump_json() for s in ("Coffee", "title", "private", "password", "http://")
            )
            worker = Worker(database, receive)
            assert (await worker.step(now + timedelta(seconds=10))).status == "delivered"
            next_head = (await intake.status(UUID(str(ORG)))).queues[0]
            assert next_head.attempts == 0 and not next_head.alarms and next_head.position == head.position + 1
            assert not next_head.can_skip and snapshot.queues[0].event_id != next_head.event_id
            assert (await intake.status(UUID(str(ORG)))).resolutions[0].delivered == 1
    finally:
        await db.close()


def test_live_scopes_follow_and_stale_administrator_confirmation(world, monkeypatch):
    from datetime import UTC, datetime
    from types import SimpleNamespace
    from uuid import UUID

    from maxitor.core.extension_api.inspect_status_result import InspectStatusResult
    from maxitor.core.extension_api.queue_status_schema import QueueStatusSchema
    from maxitor.core.extension_api.resolution_status_schema import ResolutionStatusSchema
    from maxitor.core.extension_api.skip_result import SkipResult
    from maxitor.core.extension_api.target_params import TargetParams
    from maxitor.core.plugins.actions.check_delivery_access_action import (
        CheckDeliveryAccessAction,
        DeliveryAccessResult,
    )

    from aoa.action_machine.runtime.tools_box import ToolsBox
    from tests.test_journal_grants import _bind
    from tests.test_plugins_page import org_id

    me = world.client.get("/api/v1/me").json()
    account = me["account_id"]
    assert me["event_operator"] is False
    org = org_id(world)
    tab = _bind(world)
    other = uuid4()
    head = QueueStatusSchema(
        organization=UUID(org),
        subscriber="io.test.reader",
        depth=2,
        age=9,
        position=1,
        event_id=identity()[0],
        event="CreatedEvent",
        attempts=1,
        next_retry=datetime.now(UTC),
        error="private http://writer/password",
        alarms=["attempts"],
        writer="io.test.notes",
        can_skip=True,
    )
    counts = ResolutionStatusSchema(
        organization=head.organization, subscriber=head.subscriber, writer=head.writer,
        delivered=2, skipped=1, revoked=4, ineligible=3,
    )
    calls = []

    async def status(params):
        calls.append(params.organization)
        return InspectStatusResult(
            queues=[head, head.model_copy(update={"organization": other, "head": None})],
            resolutions=[counts, counts.model_copy(update={"organization": other})],
            writers=[],
            thresholds={"depth": 2, "age": 3, "attempts": 1, "pending_bytes": 4, "stale": 45},
        )

    async def enabled(params):
        return SimpleNamespace(journal=None)

    def skip_body(position=1):
        return {"code": CODE, "subscriber": head.subscriber, "event_id": str(head.event_id), "position": position}

    decisions = []
    fact = uuid4()
    evidence = TargetParams(
        organization=head.organization, subscriber=head.subscriber, writer=head.writer, event=head.event,
        kind="named", channel="business", level="info", since=head.next_retry, written_at=head.next_retry,
        grant=None, optional_period_id=uuid4(), receiver="/private",
    )
    original = ToolsBox.run

    async def authorize(self, action, params, connections):
        if action is CheckDeliveryAccessAction:
            assert params.target == evidence and params.skip
            return DeliveryAccessResult(status="ready")
        return await original(self, action, params, connections)

    monkeypatch.setattr(ToolsBox, "run", authorize)

    async def skip(params):
        assert params.organization == UUID(org) and params.subscriber == head.subscriber
        assert params.event_id == head.event_id
        if params.repeat_only or params.position != head.position or decisions:
            return SkipResult(skipped=False)
        decisions.append(params)
        return SkipResult(skipped=True, fact_id=fact)

    with world.intake.connected(
        status, reads=SimpleNamespace(enabled_plugins=enabled), operations={"status": status, "skip": skip}
    ):
        local = world.client.get(STATUS)
        assert local.status_code == 200, local.text
        summary = local.json()
        assert (
            len(summary["queues"]) == 1
            and "refusals" not in summary
            and "writers" not in summary
            and "pending_bytes" not in summary["thresholds"]
        )
        assert calls == [UUID(org)] and not summary["journal"]
        assert summary["resolutions"] == [counts.model_dump(mode="json")]
        assert summary["queues"][0]["can_skip"] is False  # No private authority evidence.
        assert summary["queues"][0]["error"] is None and "password" not in local.text
        operator = "/api/v1/events/status"
        assert world.client.get(operator).status_code in (403, 404)
        monkeypatch.setattr(world.intake, "operators", frozenset({account}))
        assert world.client.get("/api/v1/me").json()["event_operator"] is True
        all_queues = world.client.get(operator)
        assert all_queues.status_code == 200, all_queues.text
        assert calls[-1] is None and len(all_queues.json()["queues"]) == 2
        assert all(not item["can_skip"] and "head" not in item for item in all_queues.json()["queues"])
        assert "resolutions" not in all_queues.json() and "password" not in all_queues.text
        assert "journal" not in all_queues.json() and "sources" not in all_queues.json()
        path = "/api/v1/plugins/events/skip"
        assert world.client.post(path, headers=tab, json=skip_body()).status_code == 409
        assert not decisions
        head = head.model_copy(update={"head": evidence})
        ready = world.client.get(STATUS)
        assert ready.json()["queues"][0]["can_skip"] is True
        assert "/private" not in ready.text and str(evidence.optional_period_id) not in ready.text
        forest = SimpleNamespace(links={account: SimpleNamespace(binding=tab["x-maxitor-tab"])})
        with monkeypatch.context() as m:
            m.setitem(world.presence.forests, org, forest)
            assert world.client.post(path, headers=tab, json=skip_body()).status_code == 403
        assert world.client.post(path, headers=tab, json=skip_body(2)).status_code == 409
        assert not decisions
        result = world.client.post(path, headers=tab, json=skip_body())
        assert result.status_code == 200 and result.json() == {"stopped": True, "fact_id": str(fact)}
        assert len(decisions) == 1 and decisions[0].expected_period == evidence.optional_period_id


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
            await db.execute("UPDATE event_deliveries SET last_failed_delivery_at=now(),last_error_code='timeout' WHERE position=1")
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
            await db.execute("UPDATE event_deliveries SET last_failed_delivery_at=now(),last_error_code='timeout' WHERE position=2")
            second = (await status()).queues[0]
            assert second.position == 2 and second.can_skip
            end = datetime.now(UTC)
            await db.execute("UPDATE plugin_event_periods SET ended_at=$2,revoked_at=$2,updated_at=$2 WHERE id=$1", original, end)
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
