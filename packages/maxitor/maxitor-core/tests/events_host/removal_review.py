"""Exercise removal decisions against independent live administrator tabs and disposable installations."""

import asyncio
import json
from uuid import uuid4

from .reference_case import checked
from .removal_controls import scenario

PROJECTS = "reference_projects"
SECOND = "reference_projects_extra"
OPTIONAL = ("reference_tasks", "reference_calendar")
REMOVE = "/api/v1/plugins/remove"
PREVIEW = "/api/v1/plugins/preview"


async def _records(case):
    """Compare content as well as counts. No record or identifier goes into the report."""
    tables = ("item", "note", "note_change", "revision")
    return {
        table: await case.db["notes"].fetch(
            f"SELECT to_jsonb(entry) FROM {table} entry WHERE organization_id=$1 ORDER BY 1", case.organization_id,
        )
        for table in (*tables, *(f"{name}_versions" for name in tables), "reference_targets")
    }


async def _snapshot(case):
    organization, installation = case.organization_id, case.installations["notes"]
    db = case.host.admin
    return {
        "selection": await db.fetch(
            "SELECT * FROM organization_plugin WHERE organization_id=$1 AND id=$2", organization, installation,
        ),
        "history": await db.fetch(
            "SELECT * FROM organization_plugin_versions WHERE organization_id=$1 AND id=$2 ORDER BY valid_from_at",
            organization, installation,
        ),
        "scope": await db.fetch(
            "SELECT * FROM plugin_removal_scopes WHERE organization_id=$1 AND organization_plugin_id=$2",
            organization, installation,
        ),
        "grants": await db.fetch(
            "SELECT * FROM organization_journal_grants WHERE organization_id=$1 AND organization_plugin_id=$2 ORDER BY id",
            organization, installation,
        ),
        "periods": await db.fetch(
            """SELECT * FROM plugin_event_periods WHERE organization_id=$1 AND
               $2 IN (provider_organization_plugin_id, subscriber_organization_plugin_id) ORDER BY id""",
            organization, installation,
        ),
        "records": await _records(case),
    }


async def _unchanged(case, before):
    after = await _snapshot(case)
    for key, value in before.items():
        assert value == after[key], f"Refusal changed {key}"
    assert not after["scope"] and after["records"]["note"] and after["records"]["revision_versions"]


async def _refused(case, before, response, *, status=(409,), reason=None):
    assert response.status_code in status, (response.request.url.path, response.status_code)
    if reason:
        assert response.json().get("error") == reason, response.json().get("error")
    for secret in (*case.item_bodies, *case.item_bodies.values(), '"target_locator"', '"required_by"', '"storage_notice"'):
        assert secret not in response.text
    await _unchanged(case, before)


async def _ready(case, name="notes", *, actor="admin", state="enabled"):
    plan = await case.review(name, actor=actor)
    impact = plan["removal"]
    assert plan["review"] and not plan["refusal"] and not impact["reasons"], impact["reasons"]
    assert plan["version_id"] == str(case.releases[name]) and plan["digest"] == case.host.digests[name]
    assert impact["installation_id"] == str(case.installations[name])
    assert impact["name"] == name and impact["state"] == state
    assert impact["organization"] == await case.host.admin.fetchval(
        "SELECT name FROM organization WHERE id=$1", case.organization_id,
    )
    assert impact["storage_status"] == "verified" and impact["managed"] and not impact["external"]
    text = impact["storage_notice"].lower()
    assert all(word in text for word in ("drafts", "revisions", "backups", "permanent"))
    return plan


async def _blocked(case, before, expected, *, actor="admin2"):
    plan = await case.review(actor=actor)
    assert plan["refusal"] == "needed_by" and not plan["review"]
    required = plan["removal"]["required_by"]
    assert all(item["title"] and set(item) == {"passport_id", "title", "state"} for item in required)
    assert {item["passport_id"]: item["state"] for item in required} == {
        case.host.passports[name]: state for name, state in expected.items()
    }
    assert len(required) == len(expected)
    assert not any(text in str(plan) for text in case.item_bodies.values())
    await _unchanged(case, before)


async def _accepted(case, plan, name="notes", *, actor="admin"):
    response = await case.confirm(plan, name, actor=actor)
    assert response.status_code == 200 and response.json() == {"state": "removing"}, response.status_code


async def _single_completion(case):
    await case.wait()
    final = await _snapshot(case)
    assert final["selection"][0]["state"] == "removed"
    operations = [row["operation"] for row in final["history"]]
    assert operations.count("RemovePluginAction") == operations.count("CompletePluginRemovalAction") == 1
    assert not any(final["records"].values())


async def _invalid_intent(case, before):
    cancelled = await _ready(case)
    await _unchanged(case, before)
    plan = await _ready(case)
    assert cancelled["review"] != plan["review"]
    await _refused(case, before, await case.confirm(cancelled), reason="stale_review")
    target = {"code": case.code, "installation_id": str(case.installations["notes"]), "passport_id": case.host.passports["notes"]}
    response = await case.core_request("POST", PREVIEW, actor="member", json={**target, "operation": "remove"})
    await _refused(case, before, response, status=(404,))
    await _refused(case, before, await case.confirm(plan, actor="member"), status=(404,))
    await _refused(case, before, await case.confirm(plan, actor="admin2"), reason="stale_review")
    body = {**target, "name": "notes", "review": plan["review"]}
    for altered, statuses in (
        ({"code": case.beta.code}, (403, 404)),
        ({"installation_id": str(uuid4())}, (409,)),
        ({"passport_id": "io.test.reference-projects"}, (409,)),
        ({"review": "0" * 64}, (409,)),
        ({"review": ""}, (400, 422)),
        ({"name": ""}, (400, 422)),
    ):
        response = await case.core_request("POST", REMOVE, json={**body, **altered})
        await _refused(case, before, response, status=statuses)
    for typed in (" ", "not", "Notes", "NOTES", "notes ", " notes", "notes\n", PROJECTS):
        await _refused(case, before, await case.confirm(plan, typed=typed), reason="name_mismatch")
    wrong = {**case.headers["admin"], "x-maxitor-tab": case.headers["admin2"]["x-maxitor-tab"]}
    response = await case.client.post(case.origin + REMOVE, headers=wrong, json=body)
    await _refused(case, before, response, status=(403,))


async def _follow(case, before):
    registry = case.core.presence
    plan = await _ready(case)
    binding = case.headers["admin"]["x-maxitor-tab"]
    socket = case.sockets["admin"]
    leader = registry.tabs[case.headers["admin2"]["x-maxitor-tab"]]

    async def command(target, request):
        await socket.send(json.dumps(dict(
            type="follow", target=target, request_id=request, revision=registry.leader_view(binding)[0],
        )))
        async with asyncio.timeout(10):
            while True:
                result = json.loads(await socket.recv())
                if result["type"] == "follow_result" and result["request_id"] == request:
                    assert result["status"] == "ok", result["status"]
                    return

    await command(leader.person, "start-follow")
    assert registry.leader_view(binding)[1] is not None
    await _refused(case, before, await case.confirm(plan), status=(403,), reason="following_read_only")
    await command(None, "end-follow")
    assert registry.leader_view(binding)[1] is None
    await _refused(case, before, await case.confirm(plan), status=(403,), reason="stale_tab_revision")
    case.headers["admin"]["x-maxitor-tab-revision"] = str(registry.write_versions[binding])
    await _refused(case, before, await case.confirm(plan), reason="stale_review")


async def _revoked(case, before):
    plan = await _ready(case, actor="admin2")
    user = {"code": case.code, "user_id": str(case.host.users["admin2"])}
    for enabled in (False, True):
        reply = checked(await case.core_request(
            "POST", "/api/v1/organizations/users/administrator", json={**user, "is_admin": enabled},
        ))
        assert reply["user"]["is_admin"] is enabled
        if not enabled:
            await _refused(case, before, await case.confirm(plan, actor="admin2"), status=(403, 404))
    await case.actor_headers()
    await _refused(case, before, await case.confirm(plan, actor="admin2"), reason="stale_review")


async def _authority(case):
    await case.note()
    before = await _snapshot(case)
    await _invalid_intent(case, before)
    await _follow(case, before)
    await _revoked(case, before)
    await case.active("notes", False)
    disabled = await _snapshot(case)
    assert before["records"] == disabled["records"]
    first = await _ready(case, state="disabled")
    second = await _ready(case, actor="admin2", state="disabled")
    await _refused(case, disabled, await case.confirm(first, typed="Notes"), reason="name_mismatch")
    contenders = await asyncio.gather(case.confirm(first), case.confirm(second, actor="admin2"))
    assert sorted(response.status_code for response in contenders) == [200, 409]
    winner = next(response for response in contenders if response.status_code == 200)
    assert winner.json() == {"state": "removing"}
    await _single_completion(case)
    return {
        "cancelled": True, "exact_name": True, "wrong_organization": True, "wrong_tab": True, "follow": True,
        "revocation": True, "disabled": True, "accepted_once": True,
        "preserved": {name: len(rows) for name, rows in before["records"].items()},
    }


async def _mandatory(case, before):
    """Make the provider decision before the other administrator can queue a dependent."""
    earlier = await _ready(case, actor="admin2")
    async with case.pause("before_install") as deploy:
        await case.host.install(PROJECTS, wait=False)
        await deploy.reached()
        await _refused(case, before, await case.confirm(earlier, actor="admin2"), reason="needed_by")
        await _blocked(case, before, {PROJECTS: "installing"})
    await case.wait(PROJECTS, state="enabled")
    await _blocked(case, before, {PROJECTS: "enabled"})
    await case.create(PROJECTS)
    await case.host.install(SECOND)
    await case.active(SECOND, False)
    await _blocked(case, before, {PROJECTS: "enabled", SECOND: "disabled"})
    await case.active(PROJECTS, False)
    await _blocked(case, before, {PROJECTS: "disabled", SECOND: "disabled"})
    await _accepted(case, await _ready(case, SECOND, state="disabled"), SECOND)
    await case.wait(SECOND)
    await case.actor_headers()
    await _blocked(case, before, {PROJECTS: "disabled"})
    async with case.pause("before_finish") as final:
        async with case.pause("before_batch") as pickup:
            await _accepted(case, await _ready(case, PROJECTS, state="disabled"), PROJECTS)
            await case.scan()
            await pickup.reached()
            await case.actor_headers()
            await _blocked(case, before, {PROJECTS: "removing"})
            assert await case.db[PROJECTS].fetchval(
                "SELECT count(*) FROM cards WHERE organization_id=$1", case.organization_id,
            ) == 1
        await final.reached()
        assert not await case.db[PROJECTS].fetchval(
            "SELECT count(*) FROM cards WHERE organization_id=$1", case.organization_id,
        )
        await _blocked(case, before, {PROJECTS: "removing"})
    await case.wait(PROJECTS, scan=False)
    await case.actor_headers()
    await _unchanged(case, before)
    await _refused(case, before, await case.confirm(earlier, actor="admin2"), reason="stale_review")


def _optional_effects(case, plan):
    impact = plan["removal"]
    expected = {case.host.passports[name] for name in OPTIONAL}
    assert {(link["consumer"], link["provider"]) for link in impact["lost_calls"]} == {
        (consumer, case.host.passports["notes"]) for consumer in expected
    }
    assert {page["owner"] for page in impact["surviving_pages"]} == set(OPTIONAL)
    assert not impact["required_by"] and not impact["lost_pages"]


async def _connections(case):
    target = await case.note()
    before = await _snapshot(case)
    original = await _ready(case)
    for name in OPTIONAL:
        await case.host.install(name)
        await case.create(name)
    await _refused(case, before, await case.confirm(original), reason="stale_review")
    await _mandatory(case, before)
    tasks, calendar = OPTIONAL
    # Cancel an unobstructed review. Both integrations still offer the published note.
    _optional_effects(case, await _ready(case))
    for name, relation in ((tasks, "attachment"), (calendar, "supporting_note")):
        options = checked(await case.request(name, "GET", f"/selection?relation={relation}"))
        assert [option["target"] for option in options["items"]] == [target]
    await _unchanged(case, before)
    plan = await _ready(case)
    await case.attach(tasks, await case.item(tasks), target)
    await case.drain(tasks)
    protected = await _snapshot(case)
    await _refused(case, protected, await case.confirm(plan), reason="reference_in_use")
    # Keep this actor's spent decision intact while a second administrator verifies the safe reason.
    refusal = await case.review(actor="admin2")
    assert refusal["refusal"] == "reference_in_use" and not refusal["review"]
    assert target["key"] not in str(refusal) and target["lifetime"] not in str(refusal)
    await case.detach(tasks, await case.item(tasks))
    await case.drain(tasks)
    released = await _snapshot(case)
    await _refused(case, released, await case.confirm(plan), reason="stale_review")
    fresh = await _ready(case)
    _optional_effects(case, fresh)
    retained = {name: await case.item(name) for name in OPTIONAL}
    await _accepted(case, fresh)
    await _single_completion(case)
    await case.actor_headers()
    for name, prior in retained.items():
        current = await case.item(name)
        assert all(current[key] == prior[key] for key in ("source", "text", "title"))
    return {
        "required": ["installing", "enabled", "disabled", "removing", "awaiting_completion"],
        "both_mandatory_named": True, "optional_connections_lost": len(OPTIONAL), "independent_records": len(retained),
        "new_obligation": "reference_in_use", "fresh_decision_required": True,
    }


async def _failed(case):
    await case.note()
    before = await _snapshot(case)
    earlier = await _ready(case, actor="admin2")
    # Lose only the disposable worker's copy after admission. The independently reviewed source is unchanged.
    async with case.pause("before_install") as deploy:
        identity = await case.host.install(PROJECTS, wait=False)
        await deploy.reached()
        await _blocked(case, before, {PROJECTS: "installing"}, actor="admin")
        await _refused(case, before, await case.confirm(earlier, actor="admin2"), reason="needed_by")
        digest = case.host.digests[PROJECTS]
        wheel = case.folder / "store" / f"{digest}.whl"
        saved = wheel.with_suffix(".missing")
        assert wheel.is_file() and not wheel.is_symlink() and not saved.exists()
        wheel.rename(saved)
    try:
        failed = await case.wait(PROJECTS, state="failed")
        assert failed["reason"]
    finally:
        saved.rename(wheel)
    await _refused(case, before, await case.confirm(earlier, actor="admin2"), reason="stale_review")
    await _ready(case, actor="admin2")
    await _unchanged(case, before)
    drop = checked(await case.core_request("POST", "/api/v1/plugins/drop", json={
        "code": case.code, "passport_id": case.host.passports[PROJECTS],
    }))
    assert drop["state"] == "removed"
    listing = checked(await case.core_request("GET", f"/api/v1/organizations/{case.code}/plugins"))
    history = [row for row in listing["removed"] if row["installation_id"] == str(identity)]
    assert len(history) == 1 and history[0].get("removal") is None
    await _unchanged(case, before)
    await _accepted(case, await _ready(case, actor="admin2"), actor="admin2")
    await _single_completion(case)
    return {"installing": "needed_by", "failed": "review_available", "replay": "stale_review", "drop": "history_only"}


async def check(root, state):
    results = {}
    for name, driver in (("authority", _authority), ("connections", _connections), ("failed", _failed)):
        async with scenario(root, state, "review-" + name) as case:
            results[name] = await driver(case)
    return results
