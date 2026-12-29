"""Exercise the private listener with real good, invalid and unresponsive connections."""

from uuid import uuid4

import pytest
from maxitor.plugin_installer.loop import INSTALLER

RELEASE = uuid4()


async def test_private_socket_only_accepts_bounded_read_contract(monkeypatch):
    import asyncio
    import json
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from unittest.mock import AsyncMock, Mock

    from maxitor.core.plugins.actions.inspect_removal_scope_action import (
        InspectRemovalScopeParams,
        InspectRemovalScopeResult,
    )
    from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController
    from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
    from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
    from maxitor.core.settings import CoreSettings
    from maxitor.plugin_installer.removal_inspection import removal_listener
    from maxitor.plugin_installer.settings import InstallerSettings

    request = InspectRemovalScopeParams(
        operation_id=uuid4(), organization=uuid4(), installation=uuid4(), release=RELEASE,
    )
    machine = AsyncMock()
    machine.run.return_value = InspectRemovalScopeResult(operation_id=request.operation_id, verified=False)
    store = Mock(spec=PluginRegistryStorage)
    store.removal_snapshot = Mock(return_value=AsyncMock())
    connections = {REGISTRY: store, WHEELS_CONNECTION_KEY: Mock(spec=WheelStorage)}
    with TemporaryDirectory(dir="/tmp") as directory:
        address = Path(directory) / "inspect.sock"
        monkeypatch.setenv("MAXITOR_REMOVAL_SOCKET", str(address))
        monkeypatch.setenv("MAXITOR_SESSION_SECRET", "test")
        monkeypatch.setenv("MAXITOR_GATEWAY_KEY_FILE", str(Path(directory) / "unused"))
        monkeypatch.setenv("MAXITOR_INSTALLER_DSN", "postgresql://unused")
        assert InstallerSettings.from_environment(preparing=True).removal_socket == address
        assert CoreSettings.from_environment().removal_socket == address
        client = RemovalInspectionController(address, timeout=1.0)
        assert await client.inspect(request) is None
        async with removal_listener(address, machine, connections):
            assert address.stat().st_mode & 0o077 == 0
            with pytest.raises(OSError):
                async with removal_listener(address, machine, connections):
                    pytest.fail("another listener replaced the owner")
            result = await client.inspect(request)
            assert result is not None
            assert result.model_dump() == machine.run.return_value.model_dump()
            assert machine.run.await_args.args[0] == INSTALLER
            assert machine.run.await_args.args[2] == request
            assert machine.run.await_count == 1
            invalid = json.dumps({**request.model_dump(mode="json"), "delete": True})
            for payload in (b"{}", invalid.encode(), b"x" * 8192):
                reader, writer = await asyncio.open_unix_connection(str(address))
                writer.write(payload + b"\n")
                await writer.drain()
                assert await asyncio.wait_for(reader.readline(), timeout=1) in (b"", b"null\n")
                writer.close()
                await writer.wait_closed()
            assert machine.run.await_count == 1
            machine.run.return_value = InspectRemovalScopeResult(operation_id=uuid4(), verified=False)
            assert await client.inspect(request) is None
            monkeypatch.setattr(RemovalInspectionController, "trusted_peer", staticmethod(lambda stream: False))
            assert await client.inspect(request) is None
            assert machine.run.await_count == 2
        assert not address.exists()
        Path(directory).chmod(0o755)
        with pytest.raises(PermissionError):
            async with removal_listener(address, machine, connections):
                pytest.fail("an unprotected directory was accepted")


async def test_an_unresponsive_listener_cannot_hold_up_a_review():
    import asyncio
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeParams
    from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController

    async def stalled(reader, writer):
        await reader.read()
        writer.close()
        await writer.wait_closed()

    with TemporaryDirectory(dir="/tmp") as directory:
        address = Path(directory) / "stall.sock"
        async with await asyncio.start_unix_server(stalled, str(address)):
            address.chmod(0o600)
            client = RemovalInspectionController(address, timeout=0.1)
            request = InspectRemovalScopeParams(
                operation_id=uuid4(), organization=uuid4(), installation=uuid4(), release=RELEASE,
            )
            assert await asyncio.wait_for(client.inspect(request), timeout=1) is None
