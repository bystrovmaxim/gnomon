"""Bounded transport faults for one reviewed private installation. No control endpoint is exposed."""

import asyncio
import json
from uuid import UUID

import httpx


class ReferenceControls(httpx.AsyncBaseTransport):
    def __init__(self, name, installation, release, transport):
        self.name = name
        self.installation = UUID(str(installation))
        self.release = UUID(str(release))
        self.transport = transport
        self.checking = asyncio.Lock()
        self.clear()

    def clear(self):
        if hasattr(self, "resume"):
            self.resume.set()
        self.drop, self.offline, self.duplicate = set(), set(), set()
        self.before = self.after = self.generation = self.operation = None
        self.forge = {}
        self.arrived = asyncio.Event()
        self.resume = asyncio.Event()
        self.triggered = []

    def arm(
        self, installation, release, *, drop=(), offline=(), duplicate=(), before=None, after=None,
        generation=None, operation=None, forge=None,
    ):
        """Bound every interruption to this private wheel and its selected installation."""
        if not self.name.startswith("reference_") or (UUID(str(installation)), UUID(str(release))) != (self.installation, self.release):
            raise ValueError("Wrong reference fixture installation or release")
        allowed = {"reserve", "confirm", "release", "cancel"}
        steps = set(drop) | set(offline) | set(duplicate) | set(forge or ()) | ({before, after} - {None})
        if not steps or not steps <= allowed:
            raise ValueError("A known reference step is required")
        self.clear()
        self.drop, self.offline, self.duplicate = set(drop), set(offline), set(duplicate)
        self.before, self.after = before, after
        self.operation = str(operation) if operation else None
        self.generation = str(generation) if generation else None
        self.forge = forge or {}

    async def barrier(self, step):
        self.triggered.append(step)
        self.arrived.set()
        await asyncio.wait_for(self.resume.wait(), timeout=15)

    async def verify(self, name):
        case = self.transport.case
        if name not in {self.name, "notes"} or case.host.organization_id != case.organization_id:
            raise ValueError("Unexpected participant in the reference stand")
        installation, release = case.installations[name], case.releases[name]
        if name == self.name and (installation, release) != (self.installation, self.release):
            raise ValueError("The selected participant changed before the fault")
        async with self.checking:
            selected = await case.host.admin.fetchval(
                "SELECT EXISTS (SELECT 1 FROM organization_plugin op JOIN plugin_process p"
                " ON p.plugin_version_id=op.plugin_version_id AND p.kind='backend'"
                " WHERE op.organization_id=$1 AND op.id=$2 AND op.plugin_version_id=$3 AND p.address=$4"
                " AND op.state='enabled')",
                case.organization_id, installation, release, case.addresses[name],
            )
        if not selected:
            raise ValueError("The reviewed test installation is no longer running at its private address")

    async def restart(self):
        case = self.transport.case
        for name in ("notes", self.name):
            await self.verify(name)
            await case.restart(name)
            await self.verify(name)

    async def handle_async_request(self, request):
        route = request.url.path.partition("/references/v1/")[2]
        if request.method != "POST" or route not in {"reserve", "confirm", "release", "cancel"}:
            return await self.transport.handle_async_request(request)
        data = json.loads(request.content)
        if (self.generation and data["generation"] != self.generation) or (self.operation and data["operation_id"] != self.operation):
            return await self.transport.handle_async_request(request)
        if route in self.drop | self.offline | self.duplicate | set(self.forge) | {self.before, self.after}:
            await self.verify(self.name)
        if route == self.before:
            await self.barrier(route)
        if route in self.offline:
            self.triggered.append(route)
            return httpx.Response(503)
        reply = await self.transport.handle_async_request(request)
        if not reply.is_success:
            return reply
        if route == self.after:
            await self.barrier(route)
        if route in self.duplicate:
            self.triggered.append(route)
            replay = await self.transport.handle_async_request(request)
            assert replay.status_code == reply.status_code and replay.json() == reply.json()
        if route in self.drop:
            self.triggered.append(route)
            self.drop.remove(route)
            raise httpx.ReadTimeout("Lost reply after an actual owner commit")
        if route in self.forge:
            self.triggered.append(route)
            return httpx.Response(200, json=reply.json() | self.forge[route])
        return reply
