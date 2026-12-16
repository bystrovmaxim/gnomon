"""Run only the delivery operation of the selected and migrated events wheel."""

import os
from contextlib import AsyncExitStack
from urllib.parse import urlsplit

from maxitor.core.extension_api.delivery import TargetParams, TargetResult
from maxitor.core.extensions.activate import _load
from maxitor.core.extensions.extension_runtime import ExtensionRuntime
from maxitor.core.extensions.preflight import Plan, _history, _review
from maxitor.core.extensions.registered_socket import check_registry
from maxitor.core.extensions.selection import Selection
from maxitor.core.plugins.event_process import core_machine, writer_settings
from maxitor.core.schemas import CoreSchemas
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from maxitor_plugin_sdk.extensions.catalog import decide_grants


async def run_worker(selection: Selection) -> None:
    selection.recheck()
    settings = writer_settings(selection, "worker")
    if not settings:
        raise ValueError("events worker not selected")
    url = os.environ.get("MAXITOR_EVENTS_DATABASE_URL", "")
    parts = urlsplit(url)
    if not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("expected a database address without credentials")
    host = ExtensionRuntime(url, CoreSchemas.from_environment())
    lock = selection.lock()
    target, registry = host.build(selection, lock)
    check_registry(target, registry)
    (entry,) = [e for e in lock.extensions if e.id == "events"]
    candidate = _review(selection, entry)
    decide_grants(target, (candidate.passport,), {entry.id: entry.sockets})
    async with AsyncExitStack() as stack, IntakeClient(settings.base_url, settings.service_key) as client:
        item = await _history(candidate, None, host, stack)
        if item.changes or not item.completed or item.completed != len(candidate.scripts):
            raise ValueError("events ledger must already match the selected wheel")

        async def resolve(request: TargetParams | None) -> TargetResult:
            selection.recheck()
            response = await client.delivery(selection.generation, request.model_dump(mode="json") if request else None)
            if response.status_code in (401, 403, 503):
                raise ValueError("worker no longer authorized or active")
            response.raise_for_status()
            selection.recheck()
            return TargetResult.model_validate(response.json())

        if (await resolve(None)).status != "ready":
            raise ValueError("events binding unavailable")
        binding = _load(Plan(selection, lock, target, registry, (item,)))[0]
        operation = getattr(binding, "__maxitor_worker_action__", None)
        if not callable(operation) or not operation.__module__.startswith(candidate.package + "."):
            raise ValueError("missing private delivery worker")
        async with core_machine(settings) as writer:
            await operation(writer.new_machine(), item.pool, candidate.settings, resolve, selection.recheck)
