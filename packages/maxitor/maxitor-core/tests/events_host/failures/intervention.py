"""Manual intervention, selective loss and competing subscriber lifetime endings."""

from uuid import uuid4

from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from worker_fixture import queued

from ..operations import intervention
from ..scenario import fresh
from .delivery import backoff, crash_worker, late
from .optional_queue import drain, held, outcomes, pending, positions


async def exercise(root, state):
    async with fresh(root, state, "skip") as (db, conn, _):
        rows = await queued(db, conn, "Unrecoverable", count=2)
        skipped = await intervention(db, conn, rows)
    return {
        14: dict(
            skip=skipped,
            repair=await backoff(root, state),
            before=await late(root, state, "before"),
            after=await late(root, state, "after"),
        ),
        15: await crash_worker(root, state),
    }


async def _period(case, identity):
    row = await case.conn.fetchrow(
        """SELECT started_at,ended_at,revoked_at,reconciled_at FROM plugin_event_periods
           WHERE id=$1 AND subscriber_organization_plugin_id=$2 AND event_name='ItemAddedEvent'""",
        identity,
        case.installation,
    )
    assert row
    return row


async def _interrupt_loss(case, identity):
    assert await case.access(identity, trusted=False) is None
    assert not (await _period(case, identity))["ended_at"]
    loss = await case.access(identity)
    assert loss.changed and loss.period_id == identity
    ended = await _period(case, identity)
    assert ended["revoked_at"] and ended["revoked_at"] == ended["ended_at"]
    # Both failures leave the registry unacknowledged. Only the second reaches the queue commit.
    for point, expected in (("before", [None] * 5), ("after", ["revoked"] * 3 + [None] * 2)):
        result = await case.reconcile(interrupt=point)
        assert result.retry and not result.acknowledged
        assert await _period(case, identity) == ended
        snapshot = await outcomes(case, expected)
        await case.restart(reconcile=point == "after")
        assert await positions(case) == snapshot
    assert (await _period(case, identity))["reconciled_at"]
    assert not (await case.reconcile()).acknowledged
    assert await positions(case) == snapshot


async def _grant(case, identity):
    assert await case.access(identity, grant=True, trusted=False) is None
    assert not (await case.access(identity)).changed
    old = await _period(case, identity)
    assert old["revoked_at"] and old["reconciled_at"]
    assert not (await case.access(uuid4(), grant=True)).changed
    assert await _period(case, identity) == old
    grant = await case.access(identity, grant=True)
    assert grant.changed and grant.period_id and grant.period_id != identity
    successor = await _period(case, grant.period_id)
    assert old["ended_at"] < successor["started_at"] and not successor["ended_at"]
    for repeat in (True, False):
        assert not (await case.access(identity, grant=repeat)).changed
    assert await _period(case, grant.period_id) == successor
    assert (
        await case.conn.fetchval(
            """SELECT count(*) FROM plugin_event_periods p JOIN plugin_event_periods old
           USING (organization_id,subscriber_organization_plugin_id,provider_organization_plugin_id,
                  channel_code,level_code,event_name,full_input)
           WHERE old.id=$1 AND p.ended_at IS NULL""",
            identity,
        )
        == 1
    )
    return grant.period_id, old["ended_at"], successor["started_at"]


async def _selective(case):
    first = await case.submit("notes", count=3)
    core = await case.submit("core", count=2)
    rows = await outcomes(case, [None] * 5)
    identity = rows[0]["optional_period_id"]
    assert identity and [row["optional_period_id"] for row in rows] == [identity] * 3 + [None] * 2
    assert [row["event_id"] for row in rows] == [event["id"] for event in first + core]
    closed = ["revoked"] * 3 + [None] * 2
    async with held(case, first[0]) as late_reply:
        await _interrupt_loss(case, identity)
        snapshot = await outcomes(case, closed)
        assert await case.count() == await case.mark() == 1
        successor, gap, start = await _grant(case, identity)
    assert late_reply.result().status == "idle" and await positions(case) == snapshot
    assert await drain(case) == [event["id"] for event in core]
    assert await case.count() == 3 and await case.mark() == 5
    await case.submit("notes", written_at=gap)
    delivered = ["revoked"] * 3 + ["delivered"] * 2
    await outcomes(case, delivered)
    (fresh,) = await case.submit("notes", written_at=start)
    (new,) = await outcomes(case, [None], after=5)
    assert new["optional_period_id"] == successor and new["event_id"] == fresh["id"]
    # Deliver the old notice after the successor has unsettled work for the same source.
    await case.restart()
    await case.repeat_closure(periods=(identity,))
    assert await positions(case, after=5) == [new]
    assert await drain(case) == [fresh["id"]]
    assert await case.count() == 4 and await case.mark() == 6
    await _stable(case, [*delivered, "delivered"])
    return dict(revoked=3, core_delivered=2, late_effects=1, gap=0, at_grant=1, skips=0)


async def _stable(case, expected, *, after=0):
    snapshot = await outcomes(case, expected, after=after)
    saved = await case.count(), await case.mark()
    await case.restart()
    assert not (await case.reconcile()).acknowledged
    if "ineligible" in expected:
        await case.repeat_closure(since=snapshot[0]["enabled_since"])
    if "revoked" in expected:
        await case.repeat_closure(periods=(snapshot[expected.index("revoked")]["optional_period_id"],))
    assert await drain(case) == []
    assert await positions(case, after=after) == snapshot
    assert (await case.count(), await case.mark()) == saved
    assert not await case.conn.fetchval("SELECT count(*) FROM event_skips")


async def _journal(case):
    await case.journal(True)
    (first,) = await case.submit("notes")
    (before,) = await outcomes(case, [None], subscriber=JOURNAL_ID)
    (optional_row,) = await outcomes(case, [None])
    await case.journal(False)
    assert await positions(case) == [optional_row]
    await outcomes(case, ["ineligible"], subscriber=JOURNAL_ID)
    await case.journal(True)
    (second,) = await case.submit("notes")
    assert await drain(case) == [first["id"], second["id"]]
    _, current = await outcomes(case, ["ineligible", "delivered"], subscriber=JOURNAL_ID)
    assert current["event_id"] == second["id"]
    assert before["grant_generation"] and current["grant_generation"] != before["grant_generation"]
    _, later = await outcomes(case, ["delivered", "delivered"])
    assert later["optional_period_id"] and later["optional_period_id"] == optional_row["optional_period_id"]
    assert await case.count() == await case.mark() == 2
    return dict(ended=1, delivered=1, optional_delivered=2)


async def _mixed(case):
    """Reach the target positions through actual acceptance, delivery and subscriber receipts."""
    primer = await case.submit("writer", count=40)
    assert await drain(case) == [row["id"] for row in primer]
    assert await case.count() == await case.mark() == 40
    (core,) = await case.submit("core")
    (notes,) = await case.submit("notes")
    (required,) = await case.submit("writer")
    rows = await outcomes(case, [None] * 3, after=40)
    assert [r["event_id"] for r in rows] == [core["id"], notes["id"], required["id"]]
    identity = rows[1]["optional_period_id"]
    assert identity and [r["optional_period_id"] for r in rows] == [None, identity, None]
    return core, identity, required


async def _disable(case, *, interrupt=False):
    preview = await case.preview(case.subscriber)
    assert preview.review and not preview.pending_events
    disabled = await case.disable(case.subscriber, preview.review, interrupt=interrupt)
    assert disabled.state == "disabled"


async def _restore(case, expected):
    assert (await case.enable(case.subscriber)).state == "enabled"
    assert await drain(case) == []
    await outcomes(case, expected, after=40)
    (next_event,) = await case.submit("notes")
    assert await drain(case) == [next_event["id"]]
    # The observer committed 41 before disablement. Its first new position is 44 and its effect count is 42.
    assert await case.count() == 42 and await case.mark() == 44


async def _ordered(case, *, whole):
    core, identity, required = await _mixed(case)
    async with held(case, core) as task:
        await pending(case, 1)
        assert await drain(case) == []
        if whole:
            await _disable(case)
            expected = ["ineligible"] * 3
        else:
            assert (await case.access(identity)).changed
            assert (await case.reconcile()).acknowledged == 1
            await outcomes(case, [None, "revoked", None], after=40)
            assert await drain(case) == []
            expected = ["delivered", "revoked", "delivered"]
    if whole:
        assert task.result().status == "idle"
        assert await case.count() == await case.mark() == 41
    else:
        assert task.result().status == "delivered"
        await outcomes(case, ["delivered", "revoked", None], after=40)
        assert await drain(case) == [required["id"]]
        assert await case.count() == 42 and await case.mark() == 43
    await _stable(case, expected, after=40)
    if whole:
        await _restore(case, expected)
    return dict(positions=[41, 42, 43], outcomes=expected, skips=0)


async def _competing(case, *, loss_first):
    core, identity, _required = await _mixed(case)
    async with held(case, core) as task:
        assert await drain(case) == []
        if loss_first:
            assert (await case.access(identity)).changed
            assert (await case.reconcile(interrupt="before")).retry
        await _disable(case, interrupt=True)
        if not loss_first:
            assert not (await case.access(identity)).changed
        # Discard the old reply so the first post-restart worker must establish the closure order.
        task.cancel()
    assert task.cancelled()
    await outcomes(case, [None] * 3, after=40)
    await case.restart(reconcile=False)
    worker = case.worker()
    if loss_first:
        # The worker sees the whole subscriber end before the earlier loss notification arrives.
        assert (await worker.step()).status == "retry"
        head = (await outcomes(case, [None] * 3, after=40))[0]
        assert not head["last_failed_delivery_at"]
        assert (await case.reconcile()).acknowledged == 1
        await outcomes(case, [None, "revoked", None], after=40)
        assert (await worker.step(head["next_attempt_at"])).status == "ineligible"
        expected = ["ineligible", "revoked", "ineligible"]
    else:
        assert not (await case.reconcile()).acknowledged
        assert (await worker.step()).status == "ineligible"
        expected = ["ineligible"] * 3
    assert await case.count() == await case.mark() == 41
    await _stable(case, expected, after=40)
    return dict(revoked=expected.count("revoked"), ended=expected.count("ineligible"), skips=0)


async def optional(root, state, prepare):
    report = {}
    async with prepare(root, state, "optional-loss", variant="mixed") as case:
        report["selective"] = await _selective(case)
    async with prepare(root, state, "optional-journal", variant="mixed") as case:
        report["journal"] = await _journal(case)
    for whole, key in ((False, "selective_42"), (True, "whole")):
        async with prepare(root, state, "optional-" + key, variant="mixed") as case:
            report[key] = await _ordered(case, whole=whole)
    for loss_first, key in ((True, "loss_first"), (False, "subscriber_first")):
        async with prepare(root, state, "optional-" + key, variant="mixed") as case:
            report[key] = await _competing(case, loss_first=loss_first)
    return report
