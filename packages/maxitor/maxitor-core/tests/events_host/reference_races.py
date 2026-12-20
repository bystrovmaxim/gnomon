"""Competing operations across reviewed wheels, local PostgreSQL locks and the real gateway."""

import asyncio
from uuid import UUID

from .reference_case import checked

TASKS = "reference_tasks"


def interrupt(case, **options):
    control = case.faults[TASKS]
    control.arm(case.installations[TASKS], case.releases[TASKS], **options)
    return control


async def schedule(case, operation, *, delay=False):
    """Advance only one test operation without relying on the wall clock."""
    result = await case.db[TASKS].execute(
        "UPDATE reference_operations SET next_retry_at=clock_timestamp()+$3 * interval '1 hour'"
        " WHERE organization_id=$1 AND id=$2",
        case.organization_id, UUID(operation["operation_id"]), int(delay),
    )
    assert result == "UPDATE 1"


async def protections(case, card, *changes, index=0):
    slot = UUID(card["slots"][index]["slot"]["id"])
    rows = await case.db["notes"].fetch(
        "SELECT reference_attachment_id FROM protected_references"
        " WHERE organization_id=$1 AND consumer_organization_plugin_id=$2 AND reference_slot_id=$3"
        " AND protected_reference_state IN ('reserved','confirmed')",
        case.organization_id, case.installations[TASKS], slot,
    )
    assert sorted(str(row[0]) for row in rows) == sorted(change["generation"] for change in changes)


async def cancellation(case, *, reserve_first):
    key = "reserve-first" if reserve_first else "cancel-first"
    card = await case.create(TASKS, key)
    target = await case.note()
    independent = await case.attach(TASKS, card, target, index=1)
    await case.drain(TASKS)
    command = case.edit_request(card, target)
    operation = UUID(command["operation_id"])
    control = interrupt(case, before="reserve", operation=operation, duplicate=("cancel",))
    send = asyncio.create_task(case.request(TASKS, "POST", "/references/attach", json=command))
    cancel = None
    try:
        await asyncio.wait_for(control.arrived.wait(), timeout=8)
        await schedule(case, command)
        # Block the first request after it owns the generation lock. Start the other
        # request and observe it waiting for that same lock before either can commit.
        owner = case.db["notes"]
        async with owner.transaction():
            assert await owner.fetchval(
                "SELECT id FROM reference_targets WHERE organization_id=$1 AND id=$2 FOR UPDATE",
                case.organization_id, UUID(target["lifetime"]),
            )
            if reserve_first:
                control.resume.set()
            else:
                cancel = asyncio.create_task(case.tick(TASKS))
            async with asyncio.timeout(7):
                while not await owner.fetchval(
                    "SELECT EXISTS (SELECT 1 FROM pg_stat_activity WHERE pg_backend_pid()=ANY(pg_blocking_pids(pid)))"
                ):
                    await asyncio.sleep(0.02)
                if reserve_first:
                    cancel = asyncio.create_task(case.tick(TASKS))
                else:
                    control.resume.set()
                while not await owner.fetchval(
                    "SELECT EXISTS (SELECT FROM pg_locks first_request, pg_locks second_request"
                    " WHERE pg_backend_pid()=ANY(pg_blocking_pids(first_request.pid))"
                    " AND first_request.pid=ANY(pg_blocking_pids(second_request.pid))"
                    " AND second_request.locktype='advisory' AND NOT second_request.granted)"
                ):
                    await asyncio.sleep(0.02)
        assert await cancel >= 1
        assert "cancel" in control.triggered
        reply = await send
        assert reply.status_code == 409 or checked(reply)["outcome"] == "cancelled", reply.text
    finally:
        control.clear()
        await asyncio.gather(send, *([cancel] if cancel else []), return_exceptions=True)
    replay = checked(await case.request(TASKS, "POST", "/references/attach", json=command))
    assert replay["outcome"] == "cancelled", replay
    assert (await case.item(TASKS, key))["slots"][0]["target"] is None
    await protections(case, card)
    await protections(case, card, independent, index=1)
    await case.detach(TASKS, await case.item(TASKS, key), index=1)
    await case.drain(TASKS)
    await protections(case, card, index=1)
    assert await case.db[TASKS].fetchval(
        "SELECT acknowledged_at IS NOT NULL FROM reference_steps"
        " WHERE organization_id=$1 AND reference_operation_id=$2 AND reference_step_code='cancel'",
        case.organization_id, operation,
    )


async def deletion(case, *, reserve_first):
    key = "protected" if reserve_first else "deleted"
    card = await case.create(TASKS, key)
    target = await case.note()
    item = case.item_id
    await case.delete(item, target, 1)
    control = interrupt(case, **({"after": "reserve"} if reserve_first else {"before": "reserve"}))
    send = asyncio.create_task(case.request(TASKS, "POST", "/references/attach", json=case.edit_request(card, target)))
    try:
        await asyncio.wait_for(control.arrived.wait(), timeout=8)
        publication = await case.publication(item)
    finally:
        control.clear()
        reply = await send
    await case.drain(TASKS)
    current = await case.item(TASKS, key)
    if reserve_first:
        assert publication.status_code == 409 and publication.json()["error"] == "reference_in_use", publication.text
        assert current["slots"][0]["target"] == target
        await protections(case, card, checked(reply))
        await case.detach(TASKS, current)
        await case.drain(TASKS)
        publication = await case.publication(item)
    else:
        assert reply.status_code in (404, 409), reply.text
        assert current["slots"][0]["target"] is None
    assert checked(publication)["number"] == 2
    await protections(case, card)


async def competing_edits(case):
    key = "competing"
    original = await case.create(TASKS, key)
    await case.attach(TASKS, original, await case.note())
    await case.drain(TASKS)
    card = await case.item(TASKS, key)
    edits = [case.edit_request(card, await case.note()) for _ in range(2)]
    control = interrupt(case, after="reserve")
    sends = [asyncio.create_task(case.request(TASKS, "POST", "/references/replace", json=edit)) for edit in edits]
    try:
        async with asyncio.timeout(8):
            while len(control.triggered) != 2:
                await asyncio.sleep(0.02)
    finally:
        control.clear()
        replies = await asyncio.gather(*sends)
    assert sorted(reply.status_code for reply in replies) == [200, 409], [reply.text for reply in replies]
    winner = next(i for i, reply in enumerate(replies) if reply.is_success)
    assert replies[1 - winner].json()["error"] == "reference_slot_conflict"
    await case.drain(TASKS)
    await protections(case, card, checked(replies[winner]))
    current = await case.item(TASKS, key)
    assert current["slots"][0]["target"] == edits[winner]["target"]
    assert current["slots"][0]["slot"]["version"] == card["slots"][0]["slot"]["version"] + 1
    await case.detach(TASKS, current)
    await case.drain(TASKS)
    await protections(case, card)


async def independent_slots(case):
    """Two replacements on one card must succeed when each edits its own slot."""
    key = "independent-slots"
    original = await case.create(TASKS, key)
    shared = await case.note()
    for index in (0, 1):
        await case.attach(TASKS, original, shared, index=index)
    await case.drain(TASKS)
    card = await case.item(TASKS, key)
    edits = [case.edit_request(card, await case.note(), index=index) for index in (0, 1)]
    control = interrupt(case, after="reserve")
    sends = [asyncio.create_task(case.request(TASKS, "POST", "/references/replace", json=edit)) for edit in edits]
    try:
        async with asyncio.timeout(8):
            while len(control.triggered) != 2:
                await asyncio.sleep(0.02)
    finally:
        control.clear()
        replies = await asyncio.gather(*sends)
    changes = [checked(reply) for reply in replies]
    assert all(change["outcome"] == "saved" for change in changes)
    assert changes[0]["generation"] != changes[1]["generation"]
    await case.drain(TASKS)
    current = await case.item(TASKS, key)
    for index, change in enumerate(changes):
        await protections(case, card, change, index=index)
        slot = current["slots"][index]
        assert slot["target"] == edits[index]["target"]
        assert slot["slot"]["version"] == edits[index]["slot"]["version"] + 1
        await case.detach(TASKS, current, index=index)
    await case.drain(TASKS)
    for index in (0, 1):
        await protections(case, card, index=index)
    return len(changes)


async def check(case):
    for first in (False, True):
        await cancellation(case, reserve_first=first)
        await deletion(case, reserve_first=first)
    await competing_edits(case)
    winners = await independent_slots(case)
    return {"reserve_cancel_orders": 2, "reserve_delete_orders": 2, "slot_winners": 1, "independent_slot_winners": winners}
