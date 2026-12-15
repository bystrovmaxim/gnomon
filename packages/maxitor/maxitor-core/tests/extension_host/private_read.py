# packages/maxitor/maxitor-core/tests/extension_host/private_read.py
"""Register the private version operation in the isolated test host only."""

from maxitor.core.extensions.registered_socket import RegisteredSocket
from maxitor_plugin_sdk.extensions.socket_contract import SocketContract

from .contracts import PURPOSE, SOCKET
from .dispatch_version_action import DispatchVersionAction


def registry(capacity: int = 1, consumers: tuple[str, ...] = ("probe",)) -> dict[str, RegisteredSocket]:
    """The default contract belongs to the stand. Policy tests can vary the allowed consumers."""
    contract = SocketContract(PURPOSE, frozenset(consumers), capacity, frozenset({"version"}))
    return {SOCKET: RegisteredSocket(contract, {"version": DispatchVersionAction})}
