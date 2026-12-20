"""Emit one required input inside the private writer using its own reviewed action and service gateway."""

import asyncio
import sys
from uuid import UUID, uuid4

from maxitor_plugin_sdk.roles import ServiceRole

from aoa.action_machine.context import Context, UserInfo

from .app import WriteAction, WriteParams, create_app


class Writer(UserInfo):
    organization_id: str


async def emit(organization):
    app = create_app()
    actor = Writer(user_id="fixture", roles=(ServiceRole,), organization_id=str(organization))
    async with app.router.lifespan_context(app):
        sender = app.state.sender
        assert sender
        params = WriteParams(item_id=str(uuid4()), title="Required writer sample")
        result = await app.state.action_adapter.machine.run(Context(user=actor), WriteAction(), params, {})
        assert result.event == "ItemAddedEvent"
        async with asyncio.timeout(30):
            await sender.idle.wait()
        assert not any(sender.health.counts[code] for code in ("refused", "overloaded", "write_failed"))


if __name__ == "__main__":
    if sys.argv[1:] != ["emit"]:
        raise ValueError("Expected the private writer command")
    asyncio.run(emit(UUID(sys.stdin.readline().strip())))
    print("ok")
