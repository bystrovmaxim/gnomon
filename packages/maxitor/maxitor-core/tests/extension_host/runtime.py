# packages/maxitor/maxitor-core/tests/extension_host/runtime.py
"""Produce isolated application machines with only the test host's fixed version handler."""

from maxitor.core.extensions.dispatch import Dispatch
from maxitor_plugin_sdk.extensions.passport import Passport

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.logging.log_coordinator import LogCoordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from tests.extension_host.contracts import SOCKET, claim, target
from tests.extension_host.private_read import registry
from tests.fakes import KeptLogger


def machine(logger: KeptLogger) -> ActionProductMachine:
    return ActionProductMachine(
        graph_coordinator=create_node_graph_coordinator(), log_coordinator=LogCoordinator(loggers=[logger])
    )


def host(runtime: ActionProductMachine, *claims: Passport) -> Dispatch:
    candidates = claims or (claim(),)
    consumers = tuple(candidate.id for candidate in candidates)
    approvals = {key: {SOCKET: ("version",)} for key in consumers}
    return Dispatch(
        runtime, target(len(consumers), consumers), registry(len(consumers), consumers), candidates, approvals
    )
