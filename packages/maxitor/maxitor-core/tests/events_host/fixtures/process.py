"""A disposable writer or worker, controlled at a specific observable boundary."""

import asyncio
import json
import sys
from pathlib import Path

from controls import Barrier
from events_host import service
from maxitor_plugin_sdk.events.sender import Sender
from optional_receiver import worker_service
from worker_fixture import Worker


async def main(data):
    db = data["db"]
    db["package"] = Path(db["package"])
    barrier = Barrier(data["barrier"])
    if data["mode"] in ("worker", "optional_worker"):

        async def hold(request):
            row = json.loads(request.content)
            (barrier.directory / "attempt").write_text(row["id"])
            await asyncio.to_thread(barrier.block)
            raise AssertionError("Expected termination")

        if data["mode"] == "optional_worker":
            async with worker_service(db, data["worker_key"]) as resolve:
                await Worker(db, hold, resolve=resolve).step()
        else:
            await Worker(db, hold).step()
    else:
        async with service(db, service_key=data["key"]) as client:
            sender = Sender("writer", client)
            ticket = sender.submit(data["row"])
            delay = await sender.step()
            assert bool(delay) == (data["mode"] == "retry")
            assert ticket.done() != bool(delay)
            barrier.block()


if __name__ == "__main__":
    asyncio.run(main(json.loads(sys.stdin.readline())))
