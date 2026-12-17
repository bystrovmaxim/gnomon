"""Faults 1 to 6. Distinguish durable acceptance from the unconfirmed writer window."""

import asyncio
import json
from tempfile import TemporaryDirectory

import pytest
from maxitor_plugin_sdk.events.sender import Sender
from worker_fixture import Worker

from ..controls import Actor, Barrier
from ..scenario import ack, fresh, host, plugin_db, registry, submit


async def terminate(root, db, mode, row):
    with TemporaryDirectory(dir=root) as folder:
        gate = Barrier(folder)
        actor = Actor(
            root,
            "process.py",
            mode=mode,
            row=row,
            key=host.SERVICE,
            barrier=folder,
            db={**db, "package": str(db["package"])},
        )
        try:
            await gate.reached(actor)
        finally:
            actor.kill()
        assert actor.process.returncode < 0


async def reversal(db, conn):
    for event in ("Original", "Reversed"):
        await registry.publish(conn, event)
    for key, name in (("all", "any"), ("original", "Original")):
        _, version = await registry.install(conn, "io.test." + key)
        await registry.subscribe(conn, version, name)
    rows = [registry.offered(name) for name in ("Original", "Reversed")]
    await submit(db, rows)
    seen = {"any": [], "named": []}

    async def receive(request):
        body = json.loads(request.content)
        seen[body["envelope_kind"]].append(body["id"])
        return ack(body)

    worker = Worker(db, receive)
    for _ in range(3):
        assert (await worker.step()).status == "delivered"
    ids = [row["id"] for row in rows]
    assert seen == {"any": ids, "named": ids[:1]}
    return dict(expected=ids, actual=seen)


async def business(root, db):
    from plugin_database import sql

    dsn = await asyncio.to_thread(plugin_db, root, db, "notes")
    with TemporaryDirectory(dir=root) as folder:
        gate = Barrier(folder)
        actor = Actor(root, "plugin.py", plugin="notes", dsn=dsn, write="Committed", before_send=folder)
        try:
            await gate.reached(actor)
            assert await asyncio.to_thread(sql, dsn, "SELECT count(*) FROM item") == 1
            unsent = (gate.directory / "offer").read_text()
        finally:
            actor.kill()
    return unsent


async def exercise(root, state):
    async with fresh(root, state, "writer") as (db, conn, _):
        results = {1: await reversal(db, conn)}

        async def count(row):
            return await conn.fetchval("SELECT count(*) FROM event_submissions WHERE id=$1", row["id"])

        saved, retry, dead, replacement, overflow = [host.fact() for _ in range(5)]
        await terminate(root, db, "saved", saved)
        assert await count(saved) == 1
        results[2] = dict(expected=saved["id"], copies=1)
        await conn.execute("""
            CREATE FUNCTION refuse_commit() RETURNS trigger LANGUAGE plpgsql AS
            $$BEGIN RAISE EXCEPTION 'test transaction interrupted'; END$$;
            CREATE CONSTRAINT TRIGGER no_commit AFTER INSERT ON event_submissions DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW EXECUTE FUNCTION refuse_commit()""")
        async with host.service(db) as client:
            sender = Sender("writer", client, capacity=1, wait_seconds=0.03)
            ticket = sender.submit(retry)
            assert await sender.step() > 0 and not ticket.done() and not await count(retry)
            with pytest.raises(BufferError):
                sender.submit(overflow)
            assert sender.pending == 1 and not await count(overflow)
            assert sender.health.counts["overloaded"] == 1
            await terminate(root, db, "retry", dead)
            await conn.execute("DROP TRIGGER no_commit ON event_submissions")
            assert await sender.step() == 0 and ticket.done()
            assert await count(retry) == 1 and not await count(dead)
            results[3] = dict(retried=retry["id"], gap=dead["id"])
            results[6] = dict(alarms=dict(sender.health.counts), rejected=overflow["id"], maximum=1)
        gap = await business(root, db)
        assert not await count({"id": gap})
        results[4] = dict(committed_changes=1, gap=gap)
        await terminate(root, db, "saved", replacement)
        ids = [saved["id"], retry["id"], replacement["id"]]
        actual = await conn.fetch(
            "SELECT id::text FROM event_submissions WHERE id=ANY($1::uuid[]) ORDER BY position", ids
        )
        assert [r[0] for r in actual] == ids
        results[5] = replace_container(state)
        return results


def replace_container(state):
    from .. import installation
    from ..controls import FIXTURES
    from ..scenario import invitation

    app = installation.verify(state, "app")
    database = installation.verify(state, "db")
    image = installation.docker("inspect", "-f", "{{.Image}}", app)
    key = installation.docker("exec", app, "cat", "/stand/web.key")
    script = (FIXTURES / "replacement.py").read_text()
    records = [invitation(), invitation()]
    for batch in (records[:1], records):
        answer = installation.docker(
            "run",
            "-i",
            "--rm",
            "--read-only",
            "--user",
            "24001:24000",
            "--network",
            "container:" + database,
            "--label",
            installation.LABEL + "=" + state["id"],
            image,
            "python",
            "-B",
            "-c",
            script,
            data=json.dumps({"key": key, "rows": batch}).encode(),
        )
        assert json.loads(answer) == [row["id"] for row in batch]
    ids = [row["id"] for row in records]
    result = installation.docker(
        "exec",
        "-i",
        database,
        "psql",
        "-U",
        "postgres",
        "-d",
        "maxitor",
        "-At",
        data=(
            "SELECT id FROM ext_events.event_submissions WHERE reason IS NULL AND id IN ('"
            + ids[0]
            + "','"
            + ids[1]
            + "') ORDER BY position"
        ).encode(),
    )
    assert result.splitlines() == ids
    return dict(expected=ids, actual=result.splitlines(), attempts=[ids[0], *ids])
