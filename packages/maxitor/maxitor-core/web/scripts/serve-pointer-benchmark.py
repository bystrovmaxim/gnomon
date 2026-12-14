"""Run one loopback benchmark core with out-of-band queue and process measurements."""

import asyncio
import json
import os
import time
from pathlib import Path

import psutil
import uvicorn
from maxitor.core.presence.pointers import PointerRelay
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.server import create_app
from maxitor.core.settings import CoreSettings


class MeasuredRelay(PointerRelay):
    """Count authenticated inputs and positions replaced before the next room tick."""

    accepted = 0
    replaced = 0

    def publish(self, sample):
        self.accepted += 1
        room = self.rooms[sample.sender.scope]
        if sample.sender.binding in room.pending:
            self.replaced += 1
        super().publish(sample)


async def main():
    settings = CoreSettings.from_environment()
    registry = PresenceRegistryController(settings.presence_connections)
    relay = MeasuredRelay(registry.clock)
    registry.pointers = relay
    app = create_app(settings, resources={PRESENCE_CONNECTION_KEY: registry})
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8077, access_log=False))
    process = psutil.Process()
    with Path(os.environ["MAXITOR_QUEUE_LOG"]).open("w", buffering=1, encoding="utf-8") as log:

        async def measure():
            while True:
                rooms = list(registry.pointers.rooms.values())
                sockets = list(registry.channels)
                # Instrumentation for the pinned adapter, outside the production wire protocol.
                queues = [len(s._ordered) + len(s._volatile) for s in sockets]
                print(
                    json.dumps(
                        {
                            "time": time.time(),
                            "channels": len(sockets),
                            "accepted": relay.accepted,
                            "replaced": relay.replaced,
                            "pending": sum(len(r.pending) for r in rooms),
                            "queued": sum(queues),
                            "max_queue": max(queues, default=0),
                            "rss": process.memory_info().rss,
                            "cpu": process.cpu_percent(),
                        }
                    ),
                    file=log,
                )
                await asyncio.sleep(1)

        probe = asyncio.create_task(measure())
        try:
            await server.serve()
        finally:
            probe.cancel()


if __name__ == "__main__":
    asyncio.run(main())
