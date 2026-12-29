"""Check delivery continuity and closure at the removal boundary."""

from copy import deepcopy
from datetime import UTC, datetime

import pytest

from tests.events_host.fixtures import database as database
from tests.events_host.fixtures import packaged as packaged


@pytest.mark.parametrize("stage", ["open", "retry", "in_flight", "unsettled", "independent", "unavailable"])
def test_removal_preserves_continuing_subscriber_work(monkeypatch, stage):
    from datetime import timedelta

    from maxitor.core.extension_api.delivery import PendingResult

    from tests.test_event_preview import event_pair
    from tests.test_plugin_removal_admission import PREVIEW, live_tab, request

    w = event_pair()
    service = w.intake.pending
    observed = []
    original = w.plugins.intervals[0]
    if stage == "unsettled":
        at = w.plugins.clock + timedelta(microseconds=1)
        w.plugins.intervals[0] = original.model_copy(update={"ended_at": at, "revoked_at": at})

    before = deepcopy(w.plugins.intervals)

    async def queues(params):
        observed.append(params)
        if stage == "unavailable":
            return await service(params)
        if stage == "independent":
            return PendingResult(blocked={}, digest="f" * 64, boundary=30)
        return PendingResult(
            blocked={"ItemAddedEvent": 1}, by_writer={"org.catalog": 1},
            in_flight={"org.catalog": 1} if stage == "in_flight" else {},
            reasons={"org.catalog": "coverage_ended"}, boundary=33, digest="f" * 64,
        )

    monkeypatch.setattr(w.intake, "pending", queues)
    with live_tab(w) as headers:
        reply = w.client.post(PREVIEW, json=request(w), headers=headers)
        assert reply.is_success, reply.text
        check, = observed
        assert check.subscriber == "org.board" and check.writers == ("org.catalog",)
        assert original.id not in check.periods
        body = reply.json()
        assert w.plugins.intervals == before and not body["removal"]["closing_deliveries"]
        if stage == "unavailable":
            assert "events_unavailable" in body["removal"]["reasons"]
        elif stage == "independent":
            assert not body["pending_events"] and "pending_events" not in body["removal"]["reasons"]
        else:
            assert body["pending_events"] == 1 and not body["review"]
            assert "pending_events" in body["removal"]["reasons"]


async def test_removal_replays_only_the_departed_recipient_after_restart(monkeypatch):
    from datetime import timedelta
    from uuid import uuid4

    from maxitor.core.datamodel.plugins.event_installation import EventInstallationCoreEntity
    from maxitor.core.entities import OrganizationCoreEntity
    from maxitor.core.extensions.event_intake import INTAKE, IntakeUnavailableError
    from maxitor.core.plugins.actions.reconcile_event_periods_action import ReconcileEventPeriodsAction, ReconcileParams
    from maxitor.core.plugins.entities import OrganizationJournalGrantCoreEntity, PluginCoreEntity
    from maxitor.core.plugins.event_authority_role import EventAuthorityRole
    from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
    from maxitor_plugin_sdk.events.machine import EventMachine

    from aoa.action_machine.context import Context, UserInfo
    from aoa.action_machine.domain import AssociationOne
    from tests.test_event_preview import event_pair

    w, org = event_pair(), uuid4()
    closed, active = set(), set()
    original = []
    start = datetime.now(UTC)
    for name, generation in (("org.reader", None), ("org.journal", uuid4())):
        approval = OrganizationJournalGrantCoreEntity.partial(id=uuid4(), generation=generation) if generation else None
        row = EventInstallationCoreEntity.partial(
            id=uuid4(), since=start, grant=AssociationOne(id=approval.id, entity=approval) if approval else None,
        )
        original.append((OrganizationCoreEntity.partial(id=str(org)), row, PluginCoreEntity.partial(passport_id=name)))
        active.add((org, name, start + timedelta(seconds=1), uuid4() if generation else None))

    async def history(after, limit):
        return original if after is None else []

    calls = []

    async def end(*scope):
        assert scope not in active
        calls.append(scope)
        closed.add(scope)
        if len(calls) == 1:
            raise IntakeUnavailableError("events_unavailable")

    monkeypatch.setattr(w.plugins, "removed_event_recipients", history, raising=False)
    monkeypatch.setattr(w.intake, "ended", end)
    for activating, retry, count in ((True, True, 1), (False, False, 3), (False, False, 3), (True, False, 5)):
        result = await EventMachine().machine.run(
            Context(user=UserInfo(user_id="core", roles=(EventAuthorityRole,))),
            ReconcileEventPeriodsAction(), ReconcileParams(activating=activating), {REGISTRY: w.plugins, INTAKE: w.intake},
        )
        assert result.retry == retry and len(calls) == count
    assert closed == {(org, plugin.passport_id, start, item.grant.entity.generation if item.grant else None)
                      for _, item, plugin in original}


def test_removal_of_sender_and_recipient_inspects_survivors_before_closure(monkeypatch):
    from maxitor.core.extension_api.delivery import PendingResult

    from tests.optional_fixture import selected
    from tests.test_event_preview import event_pair
    from tests.test_plugin_removal_admission import PREVIEW, live_tab, request

    w = event_pair()
    sender = selected(w, "catalog")["plugin_version_id"]
    reader = selected(w, "board")["plugin_version_id"]
    catalog = w.plugins.contracts[sender]
    subscriptions = w.plugins.contracts[reader].event_subscriptions
    rules = tuple(rule.model_copy(update={"writer_key": "core"}) for rule in subscriptions.entities)
    w.plugins.contracts[sender] = catalog.model_copy(update={
        "event_subscriptions": type(subscriptions)(ids=subscriptions.ids, entities=rules),
    })
    observed = []

    async def queues(params):
        observed.append(params)
        if params.subscriber == "org.board":
            return PendingResult(blocked={"A": 1}, by_writer={"org.catalog": 1}, digest="a" * 64, boundary=41)
        return PendingResult(blocked={"B": 2}, by_writer={"core": 2}, in_flight={"core": 1},
                             digest="b" * 64, boundary=42)

    monkeypatch.setattr(w.intake, "pending", queues)
    with live_tab(w) as headers:
        reply = w.client.post(PREVIEW, headers=headers, json=request(w))
        assert reply.is_success, reply.text
        continuing, leaving = observed
        assert continuing.subscriber == "org.board" and continuing.writers == ("org.catalog",)
        assert leaving.subscriber == "org.catalog"
        assert not (leaving.rules or leaving.periods or leaving.writers or leaving.journal or leaving.grant)
        body = reply.json()
        assert body["pending_events"] == 1 and not body["review"]
        assert body["removal"]["closing_deliveries"] == 2 and body["removal"]["closing_in_flight"] == 1

        async def unknown(*args):
            raise ValueError("missing installation period")

        observed.clear()
        monkeypatch.setattr(w.plugins, "active_period", unknown)
        refusal = w.client.post(PREVIEW, headers=headers, json=request(w)).json()
        assert "events_unavailable" in refusal["removal"]["reasons"] and not refusal["review"]
        assert not observed


async def test_removal_restart_closes_real_positions_only_in_the_departed_installations(database):
    """Simulate a committed cutoff with no acknowledgement, then boot the core twice against real queues."""
    from datetime import timedelta
    from uuid import uuid4

    from tests.events_host.fixtures import BEGIN, ORG, grant, install, observer, offered, publish, service, subscribe

    db = await observer(database)
    start = BEGIN
    try:
        await publish(db, "Summary")
        subscriber, release = await install(db, "io.test.reader", start=start)
        await subscribe(db, release, "Summary")
        grant_id = await grant(db, start=start)
        journal = await db.fetchval("SELECT organization_plugin_id FROM organization_journal_grants WHERE generation=$1",
                                    grant_id)
        async with service(database) as client:
            assert (await client.submit([offered("Summary")])).status_code == 200
        assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolved_at IS NULL") == 2

        # Persist only the histories left by acceptance and a later same-release install. Never notify intake here.
        cutoff = await db.fetchval("SELECT clock_timestamp()")
        fresh = cutoff + timedelta(microseconds=2)
        async with db.transaction():
            for previous in (subscriber, journal):
                successor = uuid4()
                await db.execute("UPDATE organization_plugin SET state='removed' WHERE id=$1", previous)
                await db.execute("UPDATE organization_plugin_versions SET valid_to_at=$2 WHERE id=$1", previous, cutoff)
                await db.execute(
                    """INSERT INTO organization_plugin_versions
                       SELECT id,organization_id,plugin_version_id,'removing',$2::timestamptz,$2 + interval '1 microsecond'
                       FROM organization_plugin WHERE id=$1""", previous, cutoff,
                )
                await db.execute(
                    """INSERT INTO organization_plugin_versions
                       SELECT id,organization_id,plugin_version_id,'removed',$2::timestamptz + interval '1 microsecond',NULL
                       FROM organization_plugin WHERE id=$1""", previous, cutoff,
                )
                await db.execute(
                    """INSERT INTO organization_plugin SELECT $1,organization_id,plugin_version_id,'enabled',plugin_id
                       FROM organization_plugin WHERE id=$2""", successor, previous,
                )
                await db.execute(
                    """INSERT INTO organization_plugin_versions SELECT id,organization_id,plugin_version_id,'enabled',$2,NULL
                       FROM organization_plugin WHERE id=$1""", successor, fresh,
                )
            await db.execute("UPDATE organization_journal_grants SET ended_at=$1 WHERE generation=$2", cutoff, grant_id)
            await db.execute(
                """INSERT INTO organization_journal_grants
                   SELECT $1,organization_id,$2,plugin_version_id,$3,$4,NULL,wheel_digest
                   FROM organization_journal_grants WHERE generation=$5""", uuid4(), successor, uuid4(), fresh, grant_id,
            )
        assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolved_at IS NULL") == 2
        async with service(database) as client:
            assert (await client.submit([offered("Summary")])).status_code == 200
            before = await db.fetch(
                "SELECT id,enabled_since,grant_generation,resolved_at,resolution_code FROM event_deliveries ORDER BY id"
            )
            assert len(before) == 4
            closed = [(r["enabled_since"], r["grant_generation"], r["resolution_code"]) for r in before
                      if r["enabled_since"] == start]
            assert {grant for _, grant, status in closed if status == "ineligible"} == {None, grant_id}, closed
            assert sum(r["enabled_since"] == fresh and r["resolved_at"] is None for r in before) == 2
        async with service(database):
            assert await db.fetch(
                "SELECT id,enabled_since,grant_generation,resolved_at,resolution_code FROM event_deliveries ORDER BY id"
            ) == before
            assert await db.fetchval(
                "SELECT count(*) FROM organization_plugin WHERE organization_id=$1 AND id=ANY($2) AND state='removed'",
                ORG, [subscriber, journal],
            ) == 2
    finally:
        await db.close()
