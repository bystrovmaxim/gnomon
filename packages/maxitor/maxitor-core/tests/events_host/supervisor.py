"""Independent restart policy for the controlled delivery worker."""

import asyncio
from collections.abc import Mapping


async def supervise(command: str, settings: Mapping[str, str], stop: asyncio.Event) -> None:
    allowed = (
        "MAXITOR_EXTENSIONS_DIR",
        "MAXITOR_EVENTS_WORKER_KEY_FILE",
        "MAXITOR_EVENTS_CORE_URL",
        "MAXITOR_EVENTS_DATABASE_URL",
    )
    environment = {key: settings[key] for key in allowed}
    while not stop.is_set():
        process = await asyncio.create_subprocess_exec(command, "worker", "events", env=environment)
        halted = asyncio.create_task(stop.wait())
        exited = asyncio.create_task(process.wait())
        try:
            await asyncio.wait({halted, exited}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            halted.cancel()
            if process.returncode is None:
                process.terminate()
            try:
                await asyncio.wait_for(asyncio.shield(exited), 5)
            except TimeoutError:
                process.kill()
                await exited
        if not stop.is_set():
            await asyncio.sleep(0.25)
