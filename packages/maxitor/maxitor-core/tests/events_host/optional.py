"""Exercise optional public subscriptions on isolated installations using reviewed package bytes."""

import asyncio
from datetime import timedelta

from events_host import BIRCH
from fixtures_events import TEN

from . import admission, optional_races, optional_upgrade
from .failures import delivery, intervention
from .failures.optional_queue import positions
from .optional_case import prepare


async def timeline(root, state):
    async with prepare(root, state, "timeline", variant="withdrawn", start=TEN.replace(hour=9)) as case:
        assert not await case.rules()
        assert (await case.switch("standalone", at=TEN)).switched
        rules = await case.rules()
        assert len(rules) == 2 and all(rule.reason == "connected" for rule in rules)
        assert await case.count() == 0
        moment = TEN - timedelta(microseconds=1)
        earlier = await case.submit("notes", written_at=moment)
        on_time = await case.submit("notes", written_at=TEN)
        (first,) = await positions(case)
        assert first["event_id"] == on_time[0]["id"]
        assert (await case.worker().step()).status == "delivered"
        assert await case.count() == 1
        assert (await case.switch("withdrawn", at=TEN.replace(minute=10))).switched
        assert not await case.rules()
        assert (await case.switch("standalone", at=TEN.replace(minute=20))).switched
        during = await case.submit("notes", written_at=TEN.replace(minute=15))
        after = await case.submit("notes", written_at=TEN.replace(minute=20))
        current = await positions(case)
        assert len(current) == 2 and current[-1]["event_id"] == after[0]["id"]
        assert current[-1]["optional_period_id"] != first["optional_period_id"]
        assert (await case.worker().step()).status == "delivered"
        before_restart = await positions(case)
        assert await case.count() == 2
        await case.restart()
        writes = earlier + on_time + during + after
        await case.send(writes)
        assert await positions(case) == before_restart
        assert (await case.worker().step()).status == "idle"
        assert await case.count() == 2 and await case.mark() == 2
        assert await case.count(BIRCH) == 0
        return dict(
            ids=[row["id"] for row in writes],
            optional_copies=[0, 1, 0, 1],
            effects=2,
            replay_copies=0,
            other_organization_effects=0,
        )


async def grouping(root, state, variant):
    async with prepare(root, state, "group-" + variant, variant=variant) as case:
        old = [rule for rule in await case.rules() if rule.matches]
        expected = {"separate": (1, 2), "grouped": (0, 1), "overlap": (2, 2)}[variant]
        assert len(old) == expected[0]
        original = await case.submit("writer")
        pending = await positions(case)
        assert len(pending) == int(bool(old))
        earlier = case.now
        assert (await case.switch("writer_additive")).switched
        active = [rule for rule in await case.rules() if rule.matches]
        assert len(active) == expected[1]
        assert await positions(case) == pending
        if pending:
            assert pending[0]["event_id"] == original[0]["id"]
            assert any(match.period_id == pending[0]["optional_period_id"] for rule in active for match in rule.matches)
        await case.submit("writer", written_at=earlier, renamed=True)
        assert await positions(case) == pending
        await case.submit("writer")
        await case.submit("writer", renamed=True)
        total = len(pending) + (1 if variant == "overlap" else 2)
        assert len(await positions(case)) == total
        worker = case.worker()
        for _ in range(total):
            assert (await worker.step()).status == "delivered"
        assert await case.count() == total
        return dict(active_rules=list(expected), deliveries=total, backfill=0)


async def projection(root, state):
    """Reordering and adding a wildcard must leave a previously named copy unchanged."""
    async with prepare(root, state, "projection") as case:

        async def snapshot():
            return await case.conn.fetch(
                """SELECT position, optional_period_id, envelope_kind, body
                   FROM event_deliveries WHERE resolved_at IS NULL ORDER BY position"""
            )

        (written,) = await case.submit("notes")
        pending = await snapshot()
        assert len(pending) == 1 and pending[0]["envelope_kind"] == "named"
        old_start = case.now
        for variant in ("reordered", "wildcard"):
            assert (await case.switch(variant)).switched
            assert await snapshot() == pending
        await case.submit("notes", written_at=old_start)
        await case.submit("notes")
        rows = await snapshot()
        assert [row["envelope_kind"] for row in rows] == ["named", "named", "any"]
        assert rows[0]["optional_period_id"] == rows[1]["optional_period_id"] != rows[2]["optional_period_id"]
        worker = case.worker()
        for _ in rows:
            assert (await worker.step()).status == "delivered"
        assert await case.count() == 3
        return dict(original=written["id"], preserved=2, new_full=1, effects=3)


async def kind_changes(root, state):
    async with prepare(root, state, "kind-changes", variant="mixed") as case:
        report = []
        for replacement in ("optional", "mixed"):
            await case.submit("writer")
            await case.submit("notes")
            held = await positions(case)
            refusal = await case.switch(replacement)
            assert not refusal.switched and refusal.blocked == {"ItemAddedEvent": 1}
            assert await positions(case) == held
            assert (await case.worker().step()).status == "delivered"
            before = case.now
            accepted = await case.switch(replacement)
            assert accepted.switched and not accepted.blocked
            retained = (await positions(case))[-1]
            for key in ("event_id", "position", "optional_period_id", "resolution_code"):
                assert retained[key] == held[-1][key]
            await case.submit("writer", written_at=before)
            assert len(await positions(case)) == len(held)
            await case.submit("writer")
            assert len(await positions(case)) == len(held) + 1
            for _ in range(2):
                assert (await case.worker().step()).status == "delivered"
            report.append(dict(target=replacement, affected=[1, 0], preserved=1, older=0, fresh=1))
        assert await case.mark() == 6 and await case.count() == 6
        return report


async def exercise(root, state):
    return {
        "timeline": await timeline(root, state),
        "projection": await projection(root, state),
        "rules": {variant: await grouping(root, state, variant) for variant in ("separate", "grouped", "overlap")},
        "authority": await kind_changes(root, state),
        "races": await optional_races.check(root, state, prepare),
        "delivery": await delivery.optional(root, state, prepare),
        "intervention": await intervention.optional(root, state, prepare),
        "upgrade": await optional_upgrade.check(root, state),
    }


def check(root, state):
    approved = admission.optional_cli(root)
    return {"admission": approved, **asyncio.run(exercise(root, state))}
