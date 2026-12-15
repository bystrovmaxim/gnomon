# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/extensions/socket_contract.py
"""The immutable policy shared by author review, setup and the running host."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SocketContract:
    """Changing any of these fields changes the contract of the published socket."""

    purpose: str
    consumers: frozenset[str]
    capacity: int
    rights: frozenset[str]
