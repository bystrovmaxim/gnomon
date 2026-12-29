"""Exercise both sides of protected links and event queues before and after a confirmed removal."""

import json
from unittest.mock import patch
from uuid import UUID, uuid4

from fixtures_events import offered
from maxitor.core.extension_api.delivery import TargetResult
from maxitor.core.extensions.event_intake import INTAKE, IntakeUnavailableError
from maxitor.core.plugins.actions.reconcile_event_periods_action import ReconcileEventPeriodsAction, ReconcileParams
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor_plugin_sdk.events.identity import identity
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from optional_receiver import GENERATION
from worker_fixture import Worker

from .failures.optional_queue import drain, held, outcomes, positions
from .optional_build import OBSERVER
from .optional_operations import _authority
from .optional_transport import observer_request
from .reference_case import checked
from .reference_failures import CALENDAR
from .reference_maintenance import _hold, _resume
from .reference_races import TASKS, interrupt, protections, schedule
from .reference_server import machine
from .removal_controls import scenario

OBSERVER_NAME = "optional_observer"
JOURNAL_NAME = "event_log"
PROJECTS = "reference_projects"


async def refused(case, plan, reason):
    reply = await case.confirm(plan)
    assert reply.status_code == 409 and reply.json()["error"] == reason
    assert all(value not in reply.text for value in (plan["review"], *case.item_bodies, *case.item_bodies.values()))


async def links(root, state):
    async with scenario(root, state, "links", plugins=("notes", TASKS, CALENDAR), beta=(), recovery=False) as case:
        target = await case.note()
        key = "task-" + uuid4().hex
        task = await case.create(TASKS, key)
        calendar = await case.create(CALENDAR, "independent")
        await case.attach(CALENDAR, calendar, task["source"], index=1)
        await case.drain(CALENDAR)
        before = await case.review()
        assert before["review"] and before["removal"]["reference_status"] == "clear"
        first = await case.attach(TASKS, task, target)
        await case.drain(TASKS)
        await protections(case, task, first)
        await refused(case, before, "reference_in_use")
        for participant in ("notes", TASKS):
            plan = await case.review(participant)
            assert not plan["review"] and plan["removal"]["reference_status"] == "in_use"
            assert "reference_in_use" in plan["removal"]["reasons"]
            assert all(value not in json.dumps(plan) for value in (key, target["key"], first["generation"]))
        removed = await case.detach(TASKS, await case.item(TASKS, key))
        control = interrupt(case, offline=("release",), generation=first["generation"])
        try:
            await case.tick(TASKS)
            assert control.triggered == ["release"]
            pending = await case.review()
            assert not pending["review"] and pending["removal"]["reference_status"] == "release_pending"
            await protections(case, task, first)
        finally:
            control.clear()
        await schedule(case, removed)
        await case.drain(TASKS)
        await protections(case, task)
        assert (await case.item(CALENDAR, "independent"))["slots"][1]["target"] == task["source"]
        await refused(case, before, "stale_review")
        assert (await case.review())["review"]

        gate = await _hold(case.host, TASKS, uuid4())
        try:
            unavailable = await case.review()
            assert not unavailable["review"] and unavailable["removal"]["reference_status"] == "unverified"
        finally:
            await _resume(case.host, TASKS, gate)
        assert (await case.review())["review"]

        await case.host.install(PROJECTS)
        hidden = "project-" + uuid4().hex
        project = await case.create(PROJECTS, hidden)
        await case.attach(PROJECTS, project, target)
        await case.drain(PROJECTS)
        assert not checked(await case.request(PROJECTS, "GET", "/items", actor="member"))["items"]
        closed = await case.review()
        assert not closed["review"]
        assert {"needed_by", "reference_in_use"} <= set(closed["removal"]["reasons"])
        assert all(value not in json.dumps(closed) for value in (hidden, target["key"], target["lifetime"]))
        return ["owner", "consumer", "release pending", "settled", "independent calendar", "held", "hidden"]


class Deliveries:
    """Forward signed requests unchanged, pausing replies only after the actual observer has committed."""

    subscriber = OBSERVER

    def __init__(self, case):
        self.case = case
        self.conn = case.host.admin

    def worker(self, handler):
        return Worker(self.case.db_info, handler, resolve=self.resolve)

    async def resolve(self, target):
        reply = await self.case.service.delivery(GENERATION, target.model_dump(mode="json"))
        return TargetResult.model_validate(checked(reply))

    async def receive(self, request):
        assert request.url.path.startswith("/p/optional_observer/api/atlas/")
        return await observer_request(
            self.case.root, variant="standalone", release=str(self.case.releases[OBSERVER_NAME]),
            dsn=self.case.host.dsn[OBSERVER_NAME], jwks=self.case.delivery_tokens.jwks(), method=request.method,
            path=request.url.path, authorization=request.headers["authorization"], content=request.content.decode(),
        )

    async def count(self):
        return await self.case.db[OBSERVER_NAME].fetchval(
            "SELECT observed_count FROM observation_counts WHERE organization_id=$1", self.case.organization_id,
        ) or 0

    async def submit(self, *, renamed=False):
        if renamed:
            row = offered("ItemRenamedEvent", fields=dict(item_id=str(uuid4()), old_title="Old", new_title="New"))
        else:
            row = offered("ItemAddedEvent", fields=dict(item_id=str(uuid4()), title="Test"))
        row["id"], row["written_at"] = identity()
        row["organization_id"] = str(self.case.organization_id)
        async with IntakeClient(self.case.origin, self.case.host.secrets["notes"]) as client:
            response = await client.submit([row])
            assert checked(response)["results"] == [{"id": row["id"], "status": "accepted"}]
        return row


async def sender(root, state):
    async with scenario(root, state, "sender", plugins=("notes", OBSERVER_NAME), beta=(), recovery=False) as case:
        events = Deliveries(case)
        before = await case.review()
        assert before["review"]
        head = await events.submit(renamed=True)
        tail = await events.submit()
        await refused(case, before, "pending_events")
        queued = await outcomes(events, [None, None])
        assert [row["event_id"] for row in queued] == [head["id"], tail["id"]]
        blocked = await case.review()
        assert not blocked["review"] and blocked["pending_events"] == 2
        assert "pending_events" in blocked["removal"]["reasons"]
        async with held(events, head) as attempt:
            active = await case.review()
            assert not active["review"] and active["pending_events"] == 2
            assert any(row["in_flight"] == 1 for row in active["event_effects"] if row["subscriber"] == OBSERVER)
            assert await events.count() == 1
        assert attempt.result().status == "delivered"
        assert await drain(events) == [tail["id"]]
        done = await outcomes(events, ["delivered", "delivered"])
        assert await events.count() == 2
        await refused(case, before, "stale_review")
        fresh = await case.review()
        assert fresh["review"] and not fresh["pending_events"]
        assert checked(await case.confirm(fresh))["state"] == "removing"
        await case.wait()
        assert await events.count() == 2 and await positions(events) == done
        return {"behind_head": 1, "awaiting_acknowledgement": 1, "saved": 2}


async def approve_journal(case):
    """Authorize this release separately each time, using its current marketplace decision."""
    info = await case.offer(JOURNAL_NAME)
    page = f"/api/v1/organizations/{case.code}/plugins/{JOURNAL_ID}"
    details = checked(await case.core_request("GET", page))
    access = details["event_access"]
    assert access["journal"] and access["review"] and not access["generation"]
    body = dict(
        code=case.code, installation=access["installation"], version_id=access["version_id"],
        digest=details["sha256"], review=access["review"], confirmed=True,
    )
    granted = checked(await case.core_request("POST", "/api/v1/plugins/events/journal/grant", json=body))
    assert granted["state"] == "installing"
    for field, value in info.items():
        getattr(case.host, field)[JOURNAL_NAME] = value
    case.installations[JOURNAL_NAME] = UUID(access["installation"])
    await case.wait(JOURNAL_NAME, state="enabled")
    await case.actor_headers()
    assert await journal_generation(case) == UUID(granted["generation"])
    return UUID(granted["generation"])


async def journal_generation(case):
    grant = await case.host.registry.journal_access(str(case.organization_id))
    return grant.generation if grant else None


async def reconcile(case):
    result = await machine().run(
        _authority(), ReconcileEventPeriodsAction(), ReconcileParams(activating=True),
        {REGISTRY: case.host.registry, INTAKE: case.intake},
    )
    assert not result.retry


async def interrupt_notification(case, name, count, attempts):
    plan = await case.review(name)
    impact = plan["removal"]
    assert plan["review"] and not plan["pending_events"], (name, plan["refusal"], impact["reasons"], plan["pending_events"])
    closing = impact["closing_deliveries"], impact["closing_in_flight"]
    assert closing == (count, attempts), (name, closing)
    with patch.object(case.intake, "ended", side_effect=IntakeUnavailableError("events_unavailable")) as lost:
        assert checked(await case.confirm(plan, name))["state"] == "removing"
        lost.assert_awaited_once()
        assert lost.await_args.args[:2] == (case.organization_id, case.host.passports[name])


async def recipients(root, state):
    async with scenario(root, state, "recipients", plugins=("notes", OBSERVER_NAME), beta=(), recovery=False) as case:
        events = Deliveries(case)
        original = case.installations[OBSERVER_NAME]
        head = await events.submit(renamed=True)
        grant = await approve_journal(case)
        journal = case.installations[JOURNAL_NAME]
        assert not await positions(events, subscriber=JOURNAL_ID)
        async with held(events, head) as late:
            assert await events.count() == 1
            tail = await events.submit()
            saved = await outcomes(events, [None], subscriber=JOURNAL_ID)
            assert saved[0]["event_id"] == tail["id"] and saved[0]["grant_generation"] == grant
            await interrupt_notification(case, OBSERVER_NAME, 2, 1)
            await outcomes(events, [None, None])
            assert await journal_generation(case) == grant
            await reconcile(case)
            closed = await outcomes(events, ["ineligible", "ineligible"])
            assert await positions(events, subscriber=JOURNAL_ID) == saved
        assert late.result().status == "idle"
        assert await positions(events) == closed
        await case.wait(OBSERVER_NAME)
        await case.actor_headers()
        assert await case.host.install(OBSERVER_NAME) != original
        assert await events.count() == 0
        new = await events.submit()
        current = await outcomes(events, ["ineligible", "ineligible", None])
        assert current[-1]["event_id"] == new["id"]
        assert current[-1]["enabled_since"] != closed[0]["enabled_since"]
        for _ in range(2):
            await reconcile(case)
            assert await positions(events) == current
            assert await journal_generation(case) == grant
            await outcomes(events, [None, None], subscriber=JOURNAL_ID)

        await interrupt_notification(case, JOURNAL_NAME, 2, 0)
        assert not await journal_generation(case)
        await case.wait(JOURNAL_NAME)
        await case.actor_headers()
        replacement = await approve_journal(case)
        assert case.installations[JOURNAL_NAME] != journal and replacement != grant
        fresh = await events.submit(renamed=True)
        continuing = await outcomes(events, ["ineligible", "ineligible", None, None])
        before = await outcomes(events, [None, None, None], subscriber=JOURNAL_ID)
        assert [row["grant_generation"] for row in before] == [grant, grant, replacement]
        assert before[-1]["event_id"] == fresh["id"]
        await reconcile(case)
        settled = await outcomes(events, ["ineligible", "ineligible", None], subscriber=JOURNAL_ID)
        assert settled[-1]["grant_generation"] == replacement
        await reconcile(case)
        assert await positions(events, subscriber=JOURNAL_ID) == settled
        assert await positions(events) == continuing
        assert await journal_generation(case) == replacement
        return {"observer_closed": 2, "journal_closed": 2, "late_reply": "ignored", "new_approval": True}


async def check(root, state):
    return {
        "links": await links(root, state),
        "sender": await sender(root, state),
        "recipients": await recipients(root, state),
    }
