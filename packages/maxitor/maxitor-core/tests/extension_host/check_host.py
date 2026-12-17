"""Run inside each installed test host with no checkout on the import path."""

import asyncio
import sys
from contextlib import contextmanager
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import patch

from maxitor.core.actions.passport import core_passport
from maxitor.core.extensions.dispatch import Dispatch
from maxitor.core.extensions.private_action import is_private, private_target
from maxitor.core.extensions.registered_socket import check_registry, registered_sockets
from maxitor.core.server import ROUTES
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.extensions.catalog import check_requests, read_catalog
from maxitor_plugin_sdk.extensions.wheel import review

from aoa.action_machine.context.context import Context
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.intents.action_schema.action_schema_intent_resolver import ActionSchemaIntentResolver
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine


@contextmanager
def refuses(kind, reason=""):
    try:
        yield
    except kind as exc:
        assert reason in str(exc), str(exc)
    else:
        raise AssertionError(f"Expected {kind.__name__} {reason}")


async def check(wheel, ordinary, approval):
    cls = Dispatch
    if approval:
        from maxitor.core.extensions.stand.approval_dispatch import ApprovalDispatch

        cls = ApprovalDispatch
    passport = core_passport()
    installed = select_core(passport["version"])
    plain = select_core(passport["version"], ordinary)
    assert set(read_catalog(plain)) == {"events-accept", "core-reads", "worker"}
    request = review(wheel.read_bytes()).passport
    with refuses(ValueError, "missing from maxitor"):
        check_requests(request, plain)
    check_requests(request, installed)
    registry = registered_sockets()
    check_registry(installed, registry)
    assert set(registry) == {"events-accept", "core-reads", "worker", "probe-read"}
    socket = "probe-read"
    contract = registry[socket].contract
    assert socket == "probe-read" and contract.consumers == {"probe"} and contract.capacity == 1
    rights = ("version", "sdk") if approval else ("version",)
    assert contract.rights == set(rights)
    assert not any(is_private(action) or "probe-read" in path for _, path, action in ROUTES)
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    for right in rights:
        operation = registry[socket].operations[right]
        for action in (operation, private_target(operation)):
            params = ActionSchemaIntentResolver.resolve_params_type(action)
            with refuses(AccessDenied):
                await machine.run(Context(), action(), params())
        for allowed in (True, False):
            requested = (right,) if allowed else ()
            claim = replace(request, settings={}, sockets={socket: requested})
            dispatch = cls(machine, installed, registry, [claim], {"probe": {socket: rights}})
            async with dispatch.connect("probe") as binding:
                read = getattr(binding.sockets[socket], "read_" + right)
                if not allowed:
                    with refuses(PermissionError, "permission_denied"):
                        await read()
                    continue
                assert asdict(await read()) == {right: passport[right]}
                with refuses(PermissionError, "invalid_arguments"):
                    await read("foreign")
                result = ActionSchemaIntentResolver.resolve_result_type(operation)
                for fields in ({right: True}, {right: passport[right], "extra": "wrong"}):
                    invalid = result.model_construct()
                    vars(invalid).update(fields)
                    execute = machine.run

                    async def malformed(
                        context,
                        instance,
                        params,
                        *args,
                        operation=operation,
                        invalid=invalid,
                        execute=execute,
                        **kwargs,
                    ):
                        if isinstance(instance, operation):
                            return invalid
                        return await execute(context, instance, params, *args, **kwargs)

                    with patch.object(machine, "run", malformed), refuses(PermissionError, "invalid_result"):
                        await read()
            with refuses(PermissionError, "stale_handle"):
                await read()
    assert "maxitor_probe" not in sys.modules


if __name__ == "__main__":
    asyncio.run(check(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] == "approval"))
