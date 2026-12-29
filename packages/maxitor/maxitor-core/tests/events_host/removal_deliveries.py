"""Deliver signed events and control journal approvals and missed notifications during removal."""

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

from .optional_build import OBSERVER
from .optional_operations import _authority
from .optional_transport import observer_request
from .reference_case import checked
from .reference_server import machine

OBSERVER_NAME = "optional_observer"
JOURNAL_NAME = "event_log"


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
