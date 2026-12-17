"""A reporting failure cannot discard a pending submission or hide an alarm."""

import httpx
import pytest
from maxitor_plugin_sdk.events.sender import Sender


@pytest.mark.asyncio
async def test_independent_alarm_and_recovery():
    class Client:
        def __init__(self):
            self.samples = []

        async def health(self, sample):
            self.samples.append(sample)
            if len(self.samples) == 1:
                raise httpx.ConnectError("offline")
            return httpx.Response(200, json={"recorded": True})

    client = Client()
    sender = Sender("reader", client)
    sender.submit({"organization_id": "atlas", "id": "one", "private": "never report this"})
    sender.health.alarm("limit")
    await sender.report()
    await sender.report()
    assert client.samples[0] == client.samples[1]
    assert client.samples[1]["pending_bytes"] > 0 and client.samples[1]["limit_refusals"] == 1
    assert "private" not in str(client.samples)
    assert sender.pending == 1
    await sender.report()
    assert client.samples[-1]["error"] == "limit"
    sender._confirm(1)
    await sender.report()
    assert client.samples[-1]["error"] is None and client.samples[-1]["oldest_pending_at"] is None
    assert client.samples[-1]["pending_bytes"] == 0
