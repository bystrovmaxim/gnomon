"""Prove settlement after reply loss, redelivery, reordering and worker restarts."""

from uuid import UUID, uuid4

from .reference_case import checked
from .reference_races import TASKS, interrupt, protections, schedule

CALENDAR = "reference_calendar"


async def completed(case, *changes):
    operations = [UUID(change["operation_id"]) for change in changes]
    rows = await case.db[TASKS].fetch(
        "SELECT reference_operation_id,bool_and(acknowledged_at IS NOT NULL)"
        " FROM reference_steps WHERE organization_id=$1 AND reference_operation_id=ANY($2::uuid[])"
        " GROUP BY reference_operation_id",
        case.organization_id, operations,
    )
    assert dict(rows) == dict.fromkeys(operations, True), rows


async def pending(case, operation, step):
    assert await case.db[TASKS].fetchval(
        "SELECT acknowledged_at IS NULL FROM reference_steps WHERE organization_id=$1"
        " AND reference_operation_id=$2 AND reference_step_code=$3",
        case.organization_id, UUID(operation["operation_id"]), step,
    ), f"Invalid evidence incorrectly acknowledged {step}"


async def lost_reserve(case):
    card = await case.create(TASKS, "no-late-save")
    request = case.edit_request(card, await case.note())
    control = interrupt(case, drop=("reserve",), operation=request["operation_id"])
    lost = await case.request(TASKS, "POST", "/references/attach", json=request)
    assert lost.status_code == 502 and control.triggered == ["reserve"], lost.text
    assert (await case.item(TASKS, "no-late-save"))["slots"][0]["target"] is None
    await control.restart()
    replay = checked(await case.request(TASKS, "POST", "/references/attach", json=request))
    assert replay["outcome"] == "cancelled"
    await protections(case, card, replay)
    control = interrupt(case, drop=("cancel",), generation=replay["generation"])
    await case.tick(TASKS)
    assert control.triggered == ["cancel"]
    await protections(case, card)
    await control.restart()
    control = interrupt(case, duplicate=("cancel",), generation=replay["generation"])
    await schedule(case, request)
    await case.drain(TASKS)
    assert control.triggered == ["cancel"]
    control.clear()
    await completed(case, request)
    await protections(case, card)
    assert (await case.item(TASKS, "no-late-save"))["slots"][0]["target"] is None


async def reattachment(case):
    key = "new-generation"
    target = await case.note()
    task = await case.create(TASKS, key)
    calendar = await case.create(CALENDAR, "unaffected")
    request = case.edit_request(task, target)
    control = interrupt(case, duplicate=("reserve",), operation=request["operation_id"])
    first = checked(await case.request(TASKS, "POST", "/references/attach", json=request))
    assert control.triggered == ["reserve"]
    await protections(case, task, first)
    await control.restart()
    control = interrupt(case, drop=("confirm",), generation=first["generation"])
    await case.tick(TASKS)
    assert control.triggered == ["confirm"]
    await schedule(case, first, delay=True)
    assert checked(await case.request(TASKS, "POST", "/references/attach", json=request)) == first
    await control.restart()
    control = interrupt(case, duplicate=("confirm",), generation=first["generation"])
    await schedule(case, first)
    await case.drain(TASKS)
    assert control.triggered == ["confirm"]
    control.clear()
    removed = await case.detach(TASKS, await case.item(TASKS, key))
    control = interrupt(case, offline=("release",), generation=first["generation"])
    await case.tick(TASKS)
    assert control.triggered == ["release"]
    await schedule(case, removed, delay=True)
    await protections(case, task, first)

    # A separate relationship must keep working while the first owner is unreachable.
    await case.attach(CALENDAR, calendar, task["source"], index=1)
    await case.drain(CALENDAR)
    assert (await case.item(CALENDAR, "unaffected"))["slots"][1]["target"] == task["source"]
    second = await case.attach(TASKS, await case.item(TASKS, key), target)
    await case.drain(TASKS)
    assert second["generation"] != first["generation"]
    await protections(case, task, first, second)
    control = interrupt(case, drop=("release",), generation=first["generation"])
    await schedule(case, removed)
    await case.tick(TASKS)
    assert control.triggered == ["release"]
    await protections(case, task, second)
    await control.restart()
    control = interrupt(case, duplicate=("release",), generation=first["generation"])
    await schedule(case, removed)
    await case.drain(TASKS)
    assert control.triggered == ["release"]
    control.clear()
    await completed(case, first, removed, second)
    await protections(case, task, second)
    assert (await case.item(TASKS, key))["slots"][0]["target"] == target
    await case.detach(TASKS, await case.item(TASKS, key))
    await case.drain(TASKS)
    await protections(case, task)


async def replace(case, key, target):
    current = await case.item(TASKS, key)
    change = checked(await case.request(TASKS, "POST", "/references/replace", json=case.edit_request(current, target)))
    assert change["outcome"] == "saved", change
    return change


async def delayed_confirmation(case, *, detach):
    key = "empty-chain" if detach else "later-chain"
    card = await case.create(TASKS, key)
    seven = await case.attach(TASKS, card, await case.note())
    await case.drain(TASKS)
    eight = await replace(case, key, await case.note())
    for substitution in ({"state": "released"}, {"state": "cancelled"}, {"generation": str(uuid4())}):
        # A fabricated terminal response is insufficient while generation 8 is still current.
        control = interrupt(case, forge={"confirm": substitution}, generation=eight["generation"])
        await schedule(case, eight)
        await case.tick(TASKS)
        assert control.triggered == ["confirm"]
        await pending(case, eight, "confirm")
        await pending(case, eight, "release")
        await schedule(case, eight, delay=True)
        await case.drain(TASKS)
        await protections(case, card, seven, eight)
    control.clear()
    target = None if detach else await case.note()
    final = await case.detach(TASKS, await case.item(TASKS, key)) if detach else await replace(case, key, target)
    expected = [] if detach else [final]
    control = interrupt(case, drop=("release",), generation=eight["generation"])
    await case.drain(TASKS)
    assert control.triggered == ["release"]
    await pending(case, final, "release")
    await schedule(case, final, delay=True)
    await protections(case, card, seven, *expected)
    await control.restart()
    assert await case.db["notes"].fetchval(
        "SELECT protected_reference_state FROM protected_references"
        " WHERE organization_id=$1 AND consumer_organization_plugin_id=$2 AND reference_attachment_id=$3",
        case.organization_id, case.installations[TASKS], UUID(eight["generation"]),
    ) == "released"
    # Even after a real removal the wrong confirmation must never release 7.
    control = interrupt(case, forge={"confirm": {"generation": str(uuid4())}}, generation=eight["generation"])
    await schedule(case, eight)
    await case.tick(TASKS)
    assert control.triggered == ["confirm"]
    await pending(case, eight, "confirm")
    await pending(case, eight, "release")
    await schedule(case, eight, delay=True)
    await case.drain(TASKS)
    await protections(case, card, seven, *expected)
    control.clear()
    await schedule(case, eight)
    await case.drain(TASKS)
    await schedule(case, final)
    await case.drain(TASKS)
    await completed(case, seven, eight, final)
    await protections(case, card, *expected)
    current = await case.item(TASKS, key)
    assert current["slots"][0]["target"] == target
    if not detach:
        await case.detach(TASKS, current)
        await case.drain(TASKS)
        await protections(case, card)


async def check(case):
    await lost_reserve(case)
    await reattachment(case)
    for detach in (False, True):
        await delayed_confirmation(case, detach=detach)
    assert (await case.item(CALENDAR, "unaffected"))["slots"][1]["target"]["key"] == "new-generation"
    return {
        "lost_replies": ["reserve", "cancel", "confirm", "release"], "reattachment": True,
        "chains": ["7-8-9", "7-8-empty"], "unaffected_pair": True, "restarted": ["notes", TASKS],
    }
