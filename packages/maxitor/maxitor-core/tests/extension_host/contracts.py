# packages/maxitor/maxitor-core/tests/extension_host/contracts.py
"""Build the same declarations in memory for both the policy and dispatch tests."""

from importlib.metadata import version

import yaml
from maxitor_plugin_sdk.compat import CorePassport
from maxitor_plugin_sdk.core_target import CoreTarget
from maxitor_plugin_sdk.extensions.passport import Passport

SOCKET = "probe-read"
PURPOSE = "Read the running version for the stand observation"
PAIR = ("probe", "probe_peer")
VERSION = version("maxitor")


def target(
    capacity: int = 1,
    consumers: tuple[str, ...] = ("probe",),
    rights: tuple[str, ...] = ("version",),
) -> CoreTarget:
    contract = {"purpose": PURPOSE, "consumers": list(consumers), "capacity": capacity, "rights": list(rights)}
    catalog = yaml.safe_dump({"format": 1, "sockets": {SOCKET: contract}}).encode()
    return CoreTarget(CorePassport(VERSION, {}, 1), catalog)


def claim(
    identity: str = "probe",
    rights: tuple[str, ...] = ("version",),
    *,
    settings: dict[str, bool] | None = None,
    core: str = ">=4.22,<5",
) -> Passport:
    return Passport(identity, "1.0.0", core, "migrations", settings or {}, {SOCKET: rights})
