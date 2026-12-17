"""Faults 7 to 9. Rate limits, disconnected HTTP endpoints and recovery of durable ids."""

import asyncio
import secrets
from contextlib import asynccontextmanager

import httpx
import uvicorn
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from maxitor_plugin_sdk.events.sender import Sender
from worker_fixture import Worker, queued

from .. import installation
from ..controls import Clock
from ..scenario import delivered, fresh, host, invitation, submit, web


@asynccontextmanager
async def server(app):
    service = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off", log_level="critical"))
    task = asyncio.create_task(service.serve())
    try:
        async with asyncio.timeout(5):
            while not service.started:
                await asyncio.sleep(0.01)
        yield "http://127.0.0.1:" + str(service.servers[0].sockets[0].getsockname()[1])
    finally:
        service.should_exit = True
        await asyncio.wait_for(task, 12)


async def interruptions(db, conn, child):
    ids = []
    for outage in ("core", "gateway", "database"):
        row = host.fact()
        ids.append(row["id"])
        async with host.service(db) as bound:
            app = bound._http._transport.app
            async with server(app) as url, IntakeClient(url, host.SERVICE) as client:
                sender = Sender("live", client)
                ticket = sender.submit(row)
                if outage == "database":
                    container = installation.verify(child, "db")
                    installation.docker("pause", container)
                    try:
                        assert await asyncio.wait_for(sender.step(), 13) > 0
                    finally:
                        installation.docker("unpause", installation.verify(child, "db"))
                else:
                    if outage == "core":
                        await client._credential()
                    # Close the listener with a cached credential, or before the gateway issues it.
                    async with server(app) as stopped:
                        pass
                    client._http.base_url = httpx.URL(stopped)
                    assert await sender.step() > 0
                    client._http.base_url = httpx.URL(url)
                assert not ticket.done() and sender.pending == 1
                assert await sender.step() == 0 and ticket.done()
    saved = await conn.fetch("SELECT id::text FROM event_submissions WHERE id=ANY($1::uuid[]) ORDER BY position", ids)
    assert [r[0] for r in saved] == ids
    return dict(expected=ids, actual=[r[0] for r in saved], attempts=[2, 2, 2])


async def rate(db, conn):
    limits = {"MAXITOR_EVENTS_MAX_PER_SECOND": 1}
    async with host.service(db, **limits) as writer, host.service(db, **limits, **web(secrets.token_hex(24))) as other:
        records = [host.fact(), host.fact()]
        assert (await writer.submit(records[:1])).is_success
        sender = Sender("limited", writer)
        ticket = sender.submit(records[1])
        assert await sender.step() > 0 and not ticket.done()
        assert sender.health.counts["limit"] == 1
        middle = invitation()
        assert (await other.submit([middle])).json()["results"][0]["status"] == "accepted"
        await asyncio.sleep(1.1)
        assert await sender.step() == 0 and ticket.done()
        ids = [records[0]["id"], middle["id"], records[1]["id"]]
        observed = await conn.fetch(
            "SELECT id::text FROM event_submissions WHERE id=ANY($1::uuid[]) ORDER BY position", ids
        )
        assert [r[0] for r in observed] == ids
        return dict(expected=ids, actual=[r[0] for r in observed], alarms=dict(sender.health.counts))


async def replay(db, conn):
    from maxitor_events.actions.maintain_partitions_action import MaintainParams, MaintainPartitionsAction

    rows = await queued(db, conn, "LostReply", count=2)
    ids = [r["id"] for r in rows]
    await submit(db, rows)
    clock = Clock()
    await delivered(db, ids)

    async def unexpected(_):
        raise AssertionError("Retired id was allocated again")

    worker = Worker(db, unexpected)
    for days, keep, expected in ((0, 0, 2), (1, 7, 2), (1, 0, 0)):
        await worker.run(
            MaintainPartitionsAction, MaintainParams(today=clock.advance(days=days).date(), keep_days=keep)
        )
        assert await conn.fetchval("SELECT count(*) FROM event_deliveries") == expected
    await submit(db, rows)
    assert (await worker.step(clock.now)).status == "idle"
    assert await conn.fetchval("SELECT count(*) FROM event_acceptances WHERE id=ANY($1::uuid[])", ids) == 2
    assert await conn.fetchval("SELECT acknowledged_mark FROM event_queue_heads") == 3
    return dict(expected=ids, decisions=2, new_positions=0, retained=[2, 2, 0])


async def exercise(root, state):
    async with fresh(root, state, "intake") as (db, conn, child):
        return {7: await rate(db, conn), 8: await interruptions(db, conn, child), 9: await replay(db, conn)}
