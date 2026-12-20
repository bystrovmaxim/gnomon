"""Pause only authenticated deliveries in this private release. The runner supplies an isolated tmpfs."""

import asyncio
import sys
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException
from maxitor_plugin_sdk.events.handled_events import receive as commit


def _mode(path):
    try:
        return path.read_text()
    except FileNotFoundError:
        return "normal"


def _path(organization):
    return Path("/tmp") / f"observer-{organization.hex}"


async def receive(storage, organization, event, effect):
    """The receiver already verified the token and input. The receipt transaction has not started yet."""
    path = _path(organization)
    if _mode(path) == "hold":
        entered = path.with_suffix(".entered")
        entered.touch()
        try:
            async with asyncio.timeout(28):
                while _mode(path) == "hold":
                    await asyncio.sleep(0.05)
        except TimeoutError:
            raise HTTPException(503, "Observer busy") from None
        finally:
            entered.unlink(missing_ok=True)
    if _mode(path) == "fail":
        raise HTTPException(503, "Observer unavailable")
    return await commit(storage, organization, event, effect)


async def control(organization, command):
    path = _path(organization)
    if command == "entered":
        async with asyncio.timeout(60):
            while not path.with_suffix(".entered").exists():
                await asyncio.sleep(0.05)
    elif command == "recover":
        path.unlink(missing_ok=True)
    elif command in ("hold", "fail"):
        new = path.with_suffix(".new")
        new.write_text(command)
        new.replace(path)
    else:
        raise ValueError("Unknown fixture command")


if __name__ == "__main__":
    asyncio.run(control(UUID(sys.stdin.readline().strip()), sys.argv[1]))
    print("ok")
