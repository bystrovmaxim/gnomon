"""Three refusals on the same draft, followed by a new, authorized publication."""

import asyncio
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from .controls import Actor, Barrier
from .failures.delivery import completed, invitations
from .scenario import ack, delivered, fresh

TASKS = "reference_tasks"
PROJECTS = "reference_projects"


async def receipt(root, state):
    """Let a duplicate finish while the original call is still paused before the organization write lock."""
    async with fresh(root, state, "reference-receipt") as (db, conn, _):
        dsn, ids = await invitations(root, db, conn, 1)

        async def receive(body):
            with TemporaryDirectory(dir=root) as folder:
                gate = Barrier(folder)
                child = Actor(root, "plugin.py", plugin="notes", dsn=dsn, row=body, pause=folder)
                try:
                    await gate.reached(child)
                    duplicate = await completed(root, dsn, body)
                    gate.release()
                    original = await asyncio.to_thread(child.wait)
                    assert original == duplicate
                    assert original["reply"] == {"id": ids[0], "received": True}
                    assert original["count"] == 1 and original["mark"] == 1 and original["receipts"] == ids
                finally:
                    gate.release()
                    if child.process.poll() is None:
                        child.kill()
            return ack(body)

        await delivered(db, ids, receive)
        return {"paused_before_write_lock": True, "deliveries": 2, "count": 1}


async def check(case):
    note = await case.note()
    item = case.item_id
    first = await case.create(TASKS, "42")
    second = await case.create(PROJECTS, "15")
    await case.attach(TASKS, first, note)
    await case.attach(PROJECTS, second, note)
    await case.drain(TASKS, PROJECTS)
    updated = "The published text was edited after attachment."
    await case.edit(item, note, updated, 1)
    assert (await case.publish(item))["number"] == 2
    for name, key in ((TASKS, "42"), (PROJECTS, "15")):
        card = await case.item(name, key)
        slot = card["slots"][0]
        answer = await case.request(name, "POST", "/references/open", json={
            "source": card["source"], "relation": slot["relation"], "slot": slot["slot"],
        })
        assert answer.status_code == 200, answer.text
        panel = answer.json()["panel"]
        assert panel == {"path": f"/items/{item}/published", "query": {"note": note["key"]}}
        published = await case.request("notes", "GET", panel["path"])
        assert published.is_success and updated in published.text
    await revoked(case, note, updated)
    await case.delete(item, note, 2)
    before = await snapshot(case)
    for attempt in range(3):
        response = await case.publication(item)
        assert response.status_code == 409, response.text
        body = response.json()
        assert body["error"] == "reference_in_use"
        assert set(body) == {"error", "message", "target_locator"}
        assert await snapshot(case) == before
        if attempt == 0:
            await inspect(case, body["target_locator"])
            await case.detach(TASKS, await case.item(TASKS, "42"))
            await case.drain(TASKS)
        elif attempt == 1:
            await case.active(PROJECTS, False)
        else:
            await case.active(PROJECTS, True)
            await case.detach(PROJECTS, await case.item(PROJECTS, "15"))
            await case.drain(PROJECTS)
    assert await snapshot(case) == before
    assert (await case.publish(item))["number"] == 3
    assert not await case.db["notes"].fetchval(
        "SELECT EXISTS(SELECT 1 FROM note WHERE organization_id=$1 AND id=$2)", case.organization_id, UUID(note["key"]),
    )
    history = await case.db["notes"].fetch(
        "SELECT body FROM note_versions WHERE organization_id=$1 AND id=$2", case.organization_id, UUID(note["key"]),
    )
    assert {updated, case.item_bodies[note["key"]]} <= {row["body"] for row in history}
    await rollback_and_reopen(case)
    await overwrite(case)
    return {
        "refused": 3, "published": 1, "opened": 2, "rollback": True, "draft_preserved": True,
        "filtered": True, "revoked": True, "history": True, "overwrite": "refused", "bulk": "atomic",
    }


async def snapshot(case):
    return tuple([
        await case.db["notes"].fetch(f"SELECT to_jsonb(row_data) FROM {table} row_data ORDER BY 1")
        for table in ("note", "note_change", "revision", "note_versions", "revision_versions", "reference_targets")
    ])


async def inspect(case, locator):
    for actor, expected in (("admin", 2), ("member", 1)):
        response = await case.core_request(
            "GET", "/api/v1/plugins/references/blockers", params={"target_locator": locator}, actor=actor,
        )
        assert response.is_success, response.text
        details = response.json()
        assert set(details) == {"visible"} and len(details["visible"]) == expected, details
        if actor == "member":
            assert "project" not in response.text.lower()
    wrong = await case.core_request(
        "GET", "/api/v1/plugins/references/blockers", params={"target_locator": locator[:-1] + ("A" if locator[-1] != "A" else "B")},
    )
    assert wrong.status_code == 404
    await case.participants.pop(PROJECTS).aclose()
    try:
        available = await case.core_request(
            "GET", "/api/v1/plugins/references/blockers", params={"target_locator": locator},
        )
        assert available.is_success and len(available.json()["visible"]) == 1
        assert "project" not in available.text.lower()
    finally:
        await case.start(PROJECTS)


async def rollback_and_reopen(case):
    earlier = await case.note()
    item = case.item_id
    other = await case.add(item)
    assert (await case.publish(item))["number"] == 2
    target = await case.resolve(other)
    task = await case.create(TASKS, "late")
    await case.attach(TASKS, task, target)
    before = await snapshot(case)
    answer = await case.rollback(item, 1)
    assert answer.status_code == 409 and answer.json()["error"] == "reference_in_use", answer.text
    assert await snapshot(case) == before
    await case.detach(TASKS, await case.item(TASKS, "late"))
    await case.drain(TASKS)
    assert (await case.rollback(item, 1)).is_success
    assert (await case.rollback(item, 2)).is_success
    assert (await case.resolve(other))["lifetime"] != target["lifetime"]
    assert (await case.resolve(earlier["key"]))["lifetime"] == earlier["lifetime"]


async def revoked(case, note, updated):
    item = await case.item(TASKS, "42")
    slot = item["slots"][0]
    data = {"source": item["source"], "relation": slot["relation"], "slot": slot["slot"]}
    assert (await case.request(TASKS, "POST", "/references/open", actor="member", json=data)).is_success
    holds = await case.db["notes"].fetch(
        "SELECT to_jsonb(p)::text AS data FROM protected_references p WHERE reference_target_id=$1 ORDER BY id",
        UUID(note["lifetime"]),
    )
    assert len(holds) == 2
    for hold in holds:
        assert all(text not in hold["data"] for text in (updated, "Review 42", "Review 15", "Plan", case.item_bodies[note["key"]]))
    query = """UPDATE "user" SET status=$1 WHERE organization_id=$2 AND id=$3"""
    membership = case.organization_id, case.host.users["member"]
    assert await case.host.admin.execute(query, "blocked", *membership) == "UPDATE 1"
    try:
        response = await case.request(TASKS, "POST", "/references/open", actor="member", json=data)
        assert response.status_code in (403, 404)
        assert updated not in response.text and note["key"] not in response.text
    finally:
        await case.host.admin.execute(query, "active", *membership)
    assert holds == await case.db["notes"].fetch(
        "SELECT to_jsonb(p)::text AS data FROM protected_references p WHERE reference_target_id=$1 ORDER BY id",
        UUID(note["lifetime"]),
    )


async def overwrite(case):
    """Attach after drafting a bulk delete. A conflict resolution cannot overrule a live link."""
    item = await case.new_item()
    first, second = await case.add(item), await case.add(item)
    task = await case.create(TASKS, "later")
    draft = {"type": "note", "key": first, "lifetime": str(uuid4())}
    answer = await case.request(TASKS, "POST", "/references/attach", json=case.edit_request(task, draft))
    assert not answer.is_success or answer.json()["outcome"] != "saved"
    await case.drain(TASKS)
    await case.publish(item)
    target = await case.resolve(first)
    await case.delete(item, target, 1)
    await case.delete(item, await case.resolve(second), 1)
    await case.attach(TASKS, await case.item(TASKS, "later"), target)
    await case.drain(TASKS)
    await case.edit(item, target, "Edited elsewhere", 1, actor="member")
    assert (await case.publish(item, actor="member"))["number"] == 2
    before = await snapshot(case)
    conflict = await case.publication(item)
    assert conflict.status_code == 409 and conflict.json()["error"] == "conflicts", conflict.text
    refused = await case.publication(item, resolutions=[{"note_id": first, "choice": "overwrite"}])
    assert refused.status_code == 409 and refused.json()["error"] == "reference_in_use", refused.text
    assert await snapshot(case) == before
    assert (await case.publish(item, resolutions=[{"note_id": first, "choice": "give_up"}]))["number"] == 3
    current = await case.request("notes", "GET", f"/items/{item}/published")
    assert current.is_success and "Edited elsewhere" in current.text and case.item_bodies[second] not in current.text
    await case.detach(TASKS, await case.item(TASKS, "later"))
    await case.drain(TASKS)
