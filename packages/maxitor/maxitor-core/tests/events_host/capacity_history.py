"""Replay one final signed receipt against three independently seeded history sizes."""

import asyncio
import hashlib
import json
from collections import Counter
from contextlib import asynccontextmanager
from datetime import UTC, timedelta
from time import monotonic
from uuid import UUID, uuid4

import asyncpg
from maxitor_plugin_sdk.events.identity import identity
from plugin_database import ATLAS

from . import capacity, installation
from .capacity_load import Receiver
from .capacity_window import BARS, ENTRIES, RANGE
from .scenario import plugin_db


def stamp(value):
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


async def seed(conn, size):
    """Open N-1 versions over twelve hours. Keep the three snapshot times distinct."""
    now = await conn.fetchval("SELECT clock_timestamp()")
    expected = []
    records = []
    for i in range(size - 1):
        saved = now - timedelta(seconds=43200 - 36000 * i / size)
        if i == 0:
            saved -= timedelta(minutes=10)
        if i != size // 2:
            saved += timedelta(minutes=-5 if i < size // 2 else 5)
        key, _ = identity(int(saved.timestamp() * 1_000_000_000))
        expected.append((key, stamp(saved)))
        records.append(
            (UUID(ATLAS), UUID(key), i + 1, saved, "core", "InvitationAcceptedEvent", "business", "info", saved)
        )
    columns = "organization_id,id,queue_position,written_at,writer_key,event_name,channel_code,level_code,created_at"
    async with conn.transaction():
        await conn.copy_records_to_table("event_log_entries", columns=columns.split(","), records=records)
        await conn.execute(f"""INSERT INTO event_log_entries_versions ({columns},valid_from_at,operation)
            SELECT {columns},created_at,'OrganizationEventAction' FROM event_log_entries""")
        await conn.execute(
            """INSERT INTO event_receipt_marks (organization_id,id,saved_mark,created_at)
                              VALUES ($1,$1,$2,now())""",
            ATLAS,
            size - 1,
        )
        await conn.execute(
            """INSERT INTO handled_events (organization_id,id,queue_position,created_at)
                              VALUES ($1,$2,$3,now())""",
            ATLAS,
            expected[-1][0],
            size - 1,
        )
    await conn.execute("ANALYZE event_log_entries_versions")
    return expected


class Journal:
    def __init__(self, conn, reader, expected):
        self.conn = conn
        self.reader = reader
        self.expected = expected
        self.commit = None

    async def finish(self):
        assert self.commit is None
        size = len(self.expected) + 1
        key, written = identity()
        row = dict(
            id=key,
            writer="core",
            written_at=written,
            event="InvitationAcceptedEvent",
            channel="business",
            level="info",
            position=size,
            acknowledged_mark=size,
        )
        reply = await self.reader.request("deliver", row=row)
        assert reply == {"id": key, "received": True}
        saved, commit = await self.conn.fetchrow(
            """SELECT created_at,pg_xact_commit_timestamp(xmin)
            FROM event_log_entries WHERE id=$1""",
            key,
        )
        self.commit = stamp(commit)
        self.expected.append((key, stamp(saved)))

    def descriptor(self):
        pairs = self.expected
        return dict(
            count=len(pairs),
            commit=self.commit,
            digest=hashlib.sha256(json.dumps(pairs, separators=(",", ":")).encode()).hexdigest(),
            targets=[pairs[i] for i in (0, len(pairs) // 2, -1)],
        )


@asynccontextmanager
async def history(root, state, size):
    with installation.isolated(state, "history", track_commits=True) as (_, postgres):
        target = await asyncio.to_thread(plugin_db, root, {"postgres": postgres + "/postgres"}, "event_log")
        db = await asyncpg.connect(target)
        try:
            expected = await seed(db, size)
            reader = Receiver(root, target, str(uuid4()))
            try:
                yield Journal(db, reader, expected)
            finally:
                reader.actor.kill()
        finally:
            await db.close()


async def measure(root, state, size):
    async with history(root, state, size) as journal:
        timings = {}
        lengths = {}

        async def read(name, path, **query):
            start = monotonic()
            async with asyncio.timeout(120):
                response = await asyncio.to_thread(journal.reader.exchange, dict(op="read", path=path, params=query))
            timings[name] = round(1000 * (monotonic() - start), 3)
            assert response["status"] == 200
            lengths[name] = len(response["body"].encode())
            return json.loads(response["body"])

        previous = await read("before", ENTRIES)
        assert previous["entries"][0]["id"] == journal.expected[-1][0]
        await journal.finish()
        result = journal.descriptor()
        with (root / f"history-{size}.json").open("x") as stream:
            json.dump(dict(final_commit=journal.commit, openings=journal.expected), stream)
        first = await read("entries", ENTRIES)
        second = await read("continuation", ENTRIES, cursor=first["cursor"])
        ids = [r["id"] for r in first["entries"] + second["entries"]]
        assert len(ids) == 100 and ids == [pair[0] for pair in reversed(journal.expected[-100:])]
        versions = await journal.conn.fetch(
            "SELECT id,valid_from_at FROM event_log_entries_versions WHERE organization_id=$1 ORDER BY queue_position",
            UUID(ATLAS),
        )
        actual = [(str(row["id"]), stamp(row["valid_from_at"])) for row in versions]
        bars = await read("bars", BARS, **RANGE, width=3600)
        total = sum(row["added"] for row in bars["bars"])
        assert capacity.match(journal.expected, actual, total) == result["digest"]
        hours = Counter(at[:13] for _, at in journal.expected)
        assert [(bar["start"][:13], bar["added"]) for bar in bars["bars"]] == sorted(hours.items())
        snapshots = []
        for i, (key, at) in enumerate(result["targets"]):
            view = await read(f"snapshot_{i}", ENTRIES, at=at, limit=1)
            (latest,) = view["entries"]
            assert (latest["id"], latest["saved_at"]) == (key, at)
            snapshots.append(key)
        return dict(result, bars=total, snapshots=snapshots, bar_bytes=lengths["bars"], read_ms=timings)
