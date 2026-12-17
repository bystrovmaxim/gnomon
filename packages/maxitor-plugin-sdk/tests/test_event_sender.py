"""A reply from the service is the only evidence of a durable decision."""

import asyncio
import json
from dataclasses import replace
from uuid import uuid4

import httpx
import pytest
from maxitor_plugin_sdk.events.identity import identity
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from maxitor_plugin_sdk.events.sender import Sender

ATLAS, BIRCH = str(uuid4()), str(uuid4())


def fact(organization=ATLAS):
    key, stamp = identity()
    return {"id": key, "organization_id": organization, "event": "ChangedEvent",
            "channel": "business", "level": "info", "written_at": stamp, "metadata_only": True}


def accepted(rows):
    return [{"id": row["id"], "status": "accepted"} for row in rows]


def client_for(handler):
    return IntakeClient("https://core.invalid", "private", transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_retries_identity_prefix_credentials_and_limits(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rows = [fact() for _ in range(3)]
    requests, keys = [], []

    def handler(request):
        data = json.loads(request.content)
        if request.url.path.endswith("/service-token"):
            assert data == {"aud": "maxitor", "service_key": "private"}
            keys.append(str(len(keys) + 1))
            return httpx.Response(200, json={"token": keys[-1]})
        assert request.url.path == "/api/v1/events/accept"
        assert request.headers["Authorization"] == "Bearer " + keys[-1]
        requests.append(data["records"])
        match len(requests):
            case 1:
                raise httpx.ReadTimeout("lost")
            case 2:
                return httpx.Response(401)
            case 3:
                return httpx.Response(429, headers={"Retry-After": "2"})
            case 4:
                return httpx.Response(200, json={"results": accepted(rows[:1])})
            case _:
                return httpx.Response(200, json={"results": accepted(data["records"])})

    async with client_for(handler) as client:
        sender = Sender("release", client, limit=4)
        tickets = [sender.submit(row) for row in rows]
        for _ in range(2):
            assert await sender.step() > 0 and sender.pending == 3
        assert await sender.step() >= 2
        assert await sender.step() > 0
        assert sender.pending == 2 and tickets[0].done() and not tickets[1].done()
        await sender.step()
        assert requests == [rows, rows, rows, rows[:2], rows[1:]]
        assert len(keys) == 2 and sender.pending == 0
        assert not list(tmp_path.iterdir())


@pytest.mark.asyncio
@pytest.mark.parametrize("results", [None, [], [{}], "invalid", [{"id": "wrong", "status": "accepted"}]])
async def test_bad_reply_has_no_authority(results):
    async with client_for(lambda _: httpx.Response(200, json={"token": "key", "results": results})) as client:
        sender = Sender("release", client)
        ticket = sender.submit(fact())
        assert await sender.step() > 0
        assert sender.pending == 1 and not ticket.done()


@pytest.mark.asyncio
async def test_terminal_refusal_after_a_missing_middle_result(caplog):
    rows = [fact(), {**fact(), "fields": {"title": "never log this"}}, fact()]
    results = accepted(rows)
    results[1], results[2] = results[2], results[1]

    def handler(_):
        return httpx.Response(200, json={"token": "key", "results": results})

    async with client_for(handler) as client:
        sender = Sender("release", client)
        tickets = [sender.submit(row) for row in rows]
        await sender.step()
        assert [t.done() for t in tickets] == [True, False, False]
        refusal = {"id": rows[1]["id"], "status": "refused", "reason": "unknown_organization"}
        results[:] = [refusal, *accepted(rows[2:])]
        await sender.step()
        assert sender.pending == 0
        assert "unknown_organization" in caplog.text and rows[1]["id"] in caplog.text
        assert "never log this" not in caplog.text


@pytest.mark.asyncio
async def test_only_confirmed_atlas_requests_finish_the_live_attempt():
    rows = [fact(), fact(BIRCH)]
    async with client_for(lambda _: httpx.Response(200, json={"token": "key", "results": accepted(rows[:1])})) as client:
        sender = Sender("release", client)
        sender.submit(rows[0])
        check = await sender.pause(ATLAS, "switch")
        sender.submit(rows[1])
        assert not await sender.complete(check)
        with pytest.raises(ValueError):
            sender.submit(fact())
        await sender.step()
        assert await sender.complete(check) and sender.pending == 1
        for field in ("generation", "attempt", "organization", "owner"):
            assert not await sender.complete(replace(check, **{field: "stale"}))
        sender.resume(check)
        assert not await sender.complete(check)
        sender.submit(fact())


@pytest.mark.asyncio
async def test_short_wait_lost_reply_and_memory_bounds(caplog):
    release = asyncio.Event()
    begun = asyncio.Event()

    async def serve(request):
        if request.url.path.endswith("service-token"):
            return httpx.Response(200, json={"token": "service"})
        begun.set()
        await release.wait()
        return httpx.Response(200, json={"results": accepted(json.loads(request.content)["records"])})

    async with client_for(serve) as client:
        sender = Sender("release", client, wait_seconds=0.04, capacity=1)
        run = asyncio.create_task(sender.run())
        try:
            async with asyncio.timeout(2):
                task = asyncio.create_task(sender.append(fact()))
                await begun.wait()
                assert not task.done()
                await task
                assert sender.pending == 1 and "confirmation_timeout" in caplog.text
                with pytest.raises(BufferError):
                    sender.submit(fact())
                assert sender.pending == 1 and "overloaded" in caplog.text
                release.set()
                await sender.idle.wait()
                assert sender.pending == 0
        finally:
            run.cancel()
            await asyncio.gather(run, return_exceptions=True)


@pytest.mark.asyncio
async def test_shutdown_cannot_invent_an_acknowledgement(caplog):
    async with client_for(lambda _: httpx.Response(503)) as client:
        sender = Sender("release", client)
        ticket = sender.submit(fact())
        check = await sender.pause(ATLAS, "attempt")
        await sender.close()
        assert not await sender.complete(check) and ticket.cancelled()
        assert "unconfirmed_on_stop" in caplog.text
        assert Sender("release", client).pending == 0


@pytest.mark.asyncio
async def test_an_overloaded_writer_cannot_confirm_an_unsaved_event():
    async with client_for(lambda _: httpx.Response(503)) as client:
        sender = Sender("release", client, capacity=1, max_bytes=64)
        with pytest.raises(BufferError):
            sender.submit(fact())
        atlas = await sender.pause(ATLAS, "atlas")
        birch = await sender.pause(BIRCH, "birch")
        assert not await sender.complete(atlas)
        assert await sender.complete(birch)
        assert sender.health.sample() == {"failures": {"overloaded": 1}, "last_error": "overloaded"}
        sender.resume(birch)
        with pytest.raises(BufferError):
            sender.submit(fact(BIRCH))
        assert not await sender.complete(await sender.pause(BIRCH, "next"))
        assert sender.pending == 0


@pytest.mark.asyncio
async def test_a_cancelled_waiter_does_not_block_the_next_confirmation():
    rows = [fact(), fact(BIRCH)]
    async with client_for(lambda _: httpx.Response(200, json={"token": "key", "results": accepted(rows)})) as client:
        sender = Sender("release", client)
        first = sender.submit(rows[0])
        last = sender.submit(rows[1])
        first.cancel()
        await sender.step()
        assert last.done() and sender.idle.is_set()
