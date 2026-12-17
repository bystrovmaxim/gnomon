"""Test-host socket implementation. The public version interface stays unchanged."""

from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

from maxitor.core.extension_api import Socket
from maxitor.core.extensions.dispatch import Dispatch


@dataclass(frozen=True, slots=True)
class Sdk:
    sdk: int


@dataclass(frozen=True, slots=True)
class ApprovalSocket(Socket):
    read_sdk: Callable[[], Awaitable[Sdk]]


class ApprovalDispatch(Dispatch):
    def _socket(self, identity, name, handle):
        version = super()._socket(identity, name, handle)
        if name != "probe-read":
            return version

        async def read_sdk(*args, **kwargs):
            value = await self._read(identity, name, handle, "sdk", args, kwargs)
            if type(value) is not int or value <= 0:
                await self._deny(identity, name, "invalid_result")
            return Sdk(value)

        return ApprovalSocket(version.read_version, read_sdk)

    @asynccontextmanager
    async def connect(self, identity, **kwargs):
        async with super().connect(identity, **kwargs) as binding:

            async def denied():
                try:
                    await binding.sockets["probe-read"].read_sdk()
                except PermissionError as error:
                    if "permission_denied" in str(error):
                        print("probe-read.sdk denied", flush=True)
                        return
                    raise
                raise AssertionError("The original binding received the new right")

            original = binding.settings.get("MAXITOR_PROBE_LABEL") == "initial"
            if original:
                await denied()
            yield binding
            if original:
                await denied()
