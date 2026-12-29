"""Check storage ownership, references and event delivery without changing the installation."""

from copy import deepcopy
from uuid import uuid4

import pytest
from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeResult
from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController
from maxitor.core.plugins.verified_removal_release import VerifiedRemovalRelease

from tests import optional_fixture as f
from tests.removal_admission_fixtures import PREVIEW, live_tab, request
from tests.removal_admission_fixtures import inspected as inspected


@pytest.mark.parametrize("failure", ["offline", "ambiguous", "wrong_digest", "no_worker", "external", "mixed"])
def test_preflight_returns_safe_storage_coverage_outside_the_transaction(monkeypatch, failure):
    w = f.pair()
    active = False
    begin, commit = w.plugins.begin, w.plugins.commit

    async def entering():
        nonlocal active
        await begin()
        active = True

    async def leaving():
        nonlocal active
        await commit()
        active = False

    async def inspect(controller, params):
        assert not active
        if failure == "offline":
            return None
        releases = [VerifiedRemovalRelease(
            release=params.release, wheel_digest=("c" if failure == "wrong_digest" else "a") * 64,
            layout_digest="d" * 64, managed=failure != "external",
        )]
        if failure == "mixed":
            releases.append(VerifiedRemovalRelease(
                release=uuid4(), wheel_digest="e" * 64, layout_digest="f" * 64, managed=False,
            ))
        return InspectRemovalScopeResult(
            operation_id=params.operation_id, verified=failure != "ambiguous", worker_ready=failure != "no_worker",
            releases=() if failure == "ambiguous" else tuple(releases),
        )

    monkeypatch.setattr(w.plugins, "begin", entering)
    monkeypatch.setattr(w.plugins, "commit", leaving)
    monkeypatch.setattr(RemovalInspectionController, "inspect", inspect)
    with live_tab(w) as headers:
        response = w.client.post(PREVIEW, headers=headers, json=request(w))
        assert response.is_success, response.text
        body = response.json()
        info = body["removal"]
        if failure in ("external", "mixed"):
            assert info["external"] and info["managed"] == (failure == "mixed")
            assert info["storage_status"] == "verified" and body["review"]
        else:
            assert not body["review"] and body["refusal"] in ("storage_unavailable", "storage_unverified", "removal_unavailable")
            assert info["storage_status"] == {
                "offline": "unavailable", "no_worker": "verified",
            }.get(failure, "unverified")


@pytest.mark.parametrize("role", ["provider", "recipient", "unavailable", "inconsistent"])
def test_delivery_effects_do_not_skip_or_move_work_during_review(monkeypatch, inspected, role):
    from maxitor.core.extension_api.delivery import PendingResult

    from tests.test_event_preview import event_pair

    w = event_pair()
    snapshot = deepcopy(w.plugins.intervals)
    received = []
    disconnected = w.intake.pending

    async def pending(check):
        received.append(check)
        if role == "unavailable":
            return await disconnected(check)
        return PendingResult(
            blocked={"ItemAddedEvent": 2}, by_writer={"org.catalog": 1 if role == "inconsistent" else 2},
            in_flight={"org.catalog": 1}, boundary=99, digest="c" * 64,
        )

    monkeypatch.setattr(w.intake, "pending", pending)
    with live_tab(w) as headers:
        name = "board" if role == "recipient" else "catalog"
        reply = w.client.post(PREVIEW, headers=headers, json=request(w, name))
        assert reply.is_success, reply.text
        result = reply.json()
        check, = received
        assert check.subscriber == "org.board" and check.since == w.plugins.clock
        assert w.plugins.intervals == snapshot
        assert "ItemAddedEvent" not in result["removal"]["reasons"] and "c" * 64 not in reply.text
        if role == "recipient":
            assert not (check.rules or check.grant or check.periods or check.writers or check.journal)
            assert result["removal"]["closing_deliveries"] == 2 and result["removal"]["closing_in_flight"] == 1
            assert result["review"] and not result["pending_events"]
        elif role == "provider":
            assert check.writers == ("org.catalog",)
            assert result["pending_events"] == 2 and not result["removal"]["closing_deliveries"]
            assert not result["review"] and result["refusal"] == "pending_events"
        else:
            assert not result["review"] and "events_unavailable" in result["removal"]["reasons"]


@pytest.mark.parametrize("change", ["membership", "provider", "dependent", "view"])
def test_stale_inspection_never_publishes_a_new_review(monkeypatch, inspected, change):
    w = f.pair()
    inspect = RemovalInspectionController.inspect
    with live_tab(w) as headers:
        target = f.selected(w, "catalog")
        tab = w.presence.tabs[headers["x-maxitor-tab"]]

        async def change_while_inspecting(controller, params):
            if change == "membership":
                next(u for u in w.storage.tables['"user"'] if u["organization_id"] == tab.organization)["is_admin"] = False
            elif change == "provider":
                target["state"] = "disabled"
            elif change == "view":
                tab.query = "mode=diff"
            else:
                release = w.plugins.offer("org.tasks", "tasks", "Tasks", needs=("org.catalog",))
                w.plugins.tables["organization_plugin"].append(dict(
                    target, id=str(uuid4()), plugin_id=w.plugins._version_of(release)["plugin_id"],
                    plugin_version_id=release, state="installing",
                ))
            return await inspect(controller, params)

        monkeypatch.setattr(RemovalInspectionController, "inspect", change_while_inspecting)
        reply = w.client.post(PREVIEW, headers=headers, json=request(w))
        assert reply.status_code in (403, 404, 409), reply.text
        assert not tab.removal_review or not tab.removal_review.proof
        assert len(inspected) == 1


def test_a_hidden_reference_cannot_be_cleared_on_declarations_alone(inspected):
    import json

    w = f.pair()
    w.plugins._version_of(f.selected(w, "catalog")["plugin_version_id"])["reference_targets"] = json.dumps([
        {"id": str(uuid4()), "target_type": "item", "contract_version": 1},
    ])
    with live_tab(w) as headers:
        result = w.client.post(PREVIEW, headers=headers, json=request(w)).json()
        assert result["removal"]["reference_status"] == "unverified"
        assert not result["review"] and result["refusal"] == "reference_unverified"


def test_private_inventory_allows_unused_target_but_rejects_replayed_evidence(inspected, monkeypatch):
    import json

    from maxitor_plugin_sdk.references import ReferenceObject
    from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
    from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant

    w = f.pair()
    target = f.selected(w, "catalog")
    w.plugins._version_of(target["plugin_version_id"])["reference_targets"] = json.dumps([
        {"id": str(uuid4()), "target_type": "item", "contract_version": 1},
    ])
    item = ReferenceObject(type="item", key="restricted-record", lifetime=uuid4())
    inspect = RemovalInspectionController.inspect
    evidence = []

    async def current(controller, params):
        answer = await inspect(controller, params)
        assert params.participants == (params.installation,)
        if not evidence:
            party = ReferenceParticipant(
                params.organization, params.installation, params.release, "a" * 64,
                target.get("updated_at") or target["created_at"], ("owner",),
            )
            evidence.append(ReferenceInventory(party, 1, params.operation_id, targets=(item,), history="d" * 64))
        return answer.model_copy(update={"inventories": tuple(evidence), "epochs": ((params.installation, 1),)})

    monkeypatch.setattr(RemovalInspectionController, "inspect", current)
    with live_tab(w) as headers:
        for expected in ("clear", "unverified"):
            reply = w.client.post(PREVIEW, headers=headers, json=request(w))
            assert reply.is_success, reply.text
            assert reply.json()["removal"]["reference_status"] == expected
            assert bool(reply.json()["review"]) == (expected == "clear")
            assert item.key not in reply.text and str(item.lifetime) not in reply.text and "d" * 64 not in reply.text
