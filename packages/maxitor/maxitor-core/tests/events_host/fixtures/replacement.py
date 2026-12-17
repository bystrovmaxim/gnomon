"""Run in a transient, unmounted container on the serving host's loopback network."""

import asyncio
import json
import sys
from importlib.metadata import version

from maxitor_plugin_sdk.events.intake_client import IntakeClient
from maxitor_plugin_sdk.events.sender import Sender


async def main():
    data = json.load(sys.stdin)
    async with IntakeClient("http://127.0.0.1:8765", data["key"]) as client:
        sender = Sender("fixture/" + version("maxitor"), client)
        tickets = [sender.submit(row) for row in data["rows"]]
        assert await sender.step() == 0 and all(ticket.done() for ticket in tickets)
        assert not sender.health.counts
        print(json.dumps([row["id"] for row in data["rows"]]))


asyncio.run(main())
