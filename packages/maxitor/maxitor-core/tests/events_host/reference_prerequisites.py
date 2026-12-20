"""Select consumers first in an independent tenant and verify authority on the live gateway."""

from unittest.mock import patch
from urllib.parse import urlencode
from uuid import UUID, uuid4

from .reference_case import checked

TASKS = "reference_tasks"
CALENDAR = "reference_calendar"
PROJECTS = "reference_projects"


async def preview(case, passport):
    return checked(await case.core_request("POST", "/api/v1/plugins/preview", json={
        "code": case.code, "passport_id": passport, "operation": "install",
    }))


async def before_owner(case, packages):
    optional = await preview(case, packages[TASKS])
    assert not optional["blocked"] and not optional["refusal"]
    assert [(row["reason"], row["optional"]) for row in optional["reference_uses"]] == [("missing", True)]
    await case.host.install(TASKS)
    required = await preview(case, packages[PROJECTS])
    assert required["blocked"] == [packages["notes"]]
    assert [(row["reason"], row["optional"]) for row in required["reference_uses"]] == [("missing", False)]
    rejected = await case.core_request("POST", "/api/v1/plugins/install", json={
        "code": case.code, "passport_id": packages[PROJECTS],
    })
    assert rejected.status_code == 409
    assert rejected.json() == {"error": "missing_dependency", "missing": [packages["notes"]]}, rejected.text
    assert await case.host.admin.fetchval(
        "SELECT count(*) FROM organization_plugin WHERE organization_id=$1", case.organization_id,
    ) == 1

    task = await case.create(TASKS, "early")
    private = "Private draft " + uuid4().hex
    saved = checked(await case.request(TASKS, "PATCH", "/items", json={
        "source": task["source"], "title": "Before Notes", "text": private,
    }))
    assert saved["text"] == private and saved["source"] == task["source"]
    assert checked(await case.request(TASKS, "GET", "/selection?relation=attachment"))["items"] == []
    guessed = {"type": "note", "key": str(uuid4()), "lifetime": str(uuid4())}
    attempt = await case.request(TASKS, "POST", "/references/attach", json=case.edit_request(saved, guessed))
    assert attempt.status_code == 404, attempt.text
    assert (await case.item(TASKS, "early"))["slots"][0]["target"] is None

    calendar = await preview(case, packages[CALENDAR])
    assert not calendar["blocked"] and not calendar["refusal"]
    assert {row["owner"]: row["reason"] for row in calendar["reference_uses"]} == {
        packages["notes"]: "missing", packages[TASKS]: "connected",
    }
    await case.host.install(CALENDAR)
    return saved


async def grant(case, name):
    tab = case.headers["admin"]
    bearer = checked(await case.core_request("POST", "/api/v1/gateway/pass", json={
        "plugin": name, "organization": case.code, "kind": "backend", "method": "GET",
        "tab": tab["x-maxitor-tab"], "tab_revision": int(tab["x-maxitor-tab-revision"]),
    }))
    return bearer["token"]


async def denied_uses(case, target, task):
    """A direct Calendar dependency on Tasks never inherits the latter's right to attach notes."""
    prefix = f"/p/notes/api/{case.code}/references/v1/targets/note?"
    declared = prefix + urlencode(dict(key=target["key"], source="calendar_entry", relation="supporting_note"))
    consumer = await grant(case, CALENDAR)
    request = {
        "token": consumer, "organization": case.code, "plugin": "notes", "kind": "backend",
        "method": "GET", "scope": declared, "write": False,
    }
    exchange = case.origin + "/api/v1/gateway/exchange"
    approved = checked(await case.client.post(exchange, json=request))
    assert approved["address"] == case.addresses["notes"]
    delegated = {"authorization": "Bearer " + approved["token"]}
    assert checked(await case.client.get(approved["address"] + declared, headers=delegated)) == target

    async def denied(reply):
        assert reply.status_code in (401, 403, 404), reply.status_code
        assert target["key"] not in reply.text and target["lifetime"] not in reply.text

    for source, relation in (("calendar_entry", "attachment"), ("task", "attachment"), ("task", "supporting_note")):
        scope = prefix + urlencode(dict(key=target["key"], source=source, relation=relation))
        await denied(await case.client.post(exchange, json=request | {"scope": scope}))
    await denied(await case.client.get(
        approved["address"] + declared, headers={"authorization": "Bearer " + await grant(case, "notes")},
    ))
    changed = declared.replace(target["key"], str(uuid4()))
    await denied(await case.client.get(approved["address"] + changed, headers=delegated))
    await case.active(CALENDAR, False)
    try:
        await denied(await case.client.get(approved["address"] + declared, headers=delegated))
        await denied(await case.client.post(exchange, json=request))
    finally:
        await case.active(CALENDAR, True)
    # Projects has no dependency on Tasks at all, even though both can use Notes.
    task_scope = f"/p/{TASKS}/api/{case.code}/references/v1/targets/task?" + urlencode(
        dict(key=task["source"]["key"], source="calendar_entry", relation="related_task"),
    )
    await denied(await case.client.post(exchange, json=request | {
        "token": await grant(case, PROJECTS), "plugin": TASKS, "scope": task_scope,
    }))


async def after_owner(case, packages, task):
    await case.host.install("notes")
    note = await case.note()
    item = case.item_id
    selection = checked(await case.request(TASKS, "GET", "/selection?relation=attachment"))
    assert [choice["target"] for choice in selection["items"]] == [note]
    assert (await case.item(TASKS, "early"))["text"] == task["text"]
    attached = await case.attach(TASKS, task, note)
    await case.drain(TASKS)
    assert (await case.item(TASKS, "early"))["slots"][0]["target"] == note
    required = await preview(case, packages[PROJECTS])
    assert not required["blocked"] and not required["refusal"]
    assert [(row["reason"], row["optional"]) for row in required["reference_uses"]] == [("connected", False)]
    await case.host.install(PROJECTS)
    await denied_uses(case, note, task)
    await case.delete(item, note, 1)
    await case.active(TASKS, False)
    try:
        refusal = await case.publication(item)
        assert refusal.status_code == 409 and refusal.json()["error"] == "reference_in_use"
        row = await case.db["notes"].fetchval(
            "SELECT to_jsonb(p)::text FROM protected_references p WHERE organization_id=$1"
            " AND consumer_organization_plugin_id=$2 AND reference_attachment_id=$3",
            case.organization_id, case.installations[TASKS], UUID(attached["generation"]),
        )
        assert row and all(private not in row for private in (task["title"], task["text"], case.item_bodies[note["key"]]))
        refused = await case.request(TASKS, "POST", "/references/attach", json=case.edit_request(task, note, index=1))
        assert not refused.is_success
    finally:
        await case.active(TASKS, True)
    current = await case.item(TASKS, "early")
    assert current["slots"][0]["target"] == note and current["slots"][1]["target"] is None
    await case.detach(TASKS, current)
    await case.drain(TASKS)
    assert (await case.publish(item))["number"] == 2


async def check(case):
    packages = case.host.passports
    tenant = await case.host.organization("first-" + uuid4().hex[:12])
    with patch.multiple(
        case, host=tenant, code=tenant.organization_code, organization_id=tenant.organization_id,
        installations=tenant.installations, headers={}, item_bodies={}, item_id=None, create=True,
    ):
        await case.actor_headers()
        task = await before_owner(case, packages)
        await after_owner(case, packages, task)
    return {
        "consumer_first": True, "optional_without_owner": True, "required_without_owner": "missing_dependency",
        "indirect_denied": True, "undeclared_denied": True, "revoked_denied": True, "private_fields_copied": 0,
    }
