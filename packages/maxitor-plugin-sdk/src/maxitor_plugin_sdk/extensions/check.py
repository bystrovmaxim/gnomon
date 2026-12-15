# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/extensions/check.py
"""Offline author command for reviewing one extension and one exact Maxitor build."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.extensions.catalog import check_requests
from maxitor_plugin_sdk.extensions.wheel import Wheel, review


def _report(wheel: Wheel, version: str) -> None:
    passport = wheel.passport
    print(f"{wheel.name} id={passport.id} version={passport.version} core={version}")
    print(f"sha256={wheel.sha256}")
    for name, secret in sorted(passport.settings.items()):
        print(f"setting {name} secret={str(secret).lower()}")
    for socket, rights in sorted(passport.sockets.items()):
        print(f"socket {socket}")
        for right in rights:
            print(f"  request {socket}.{right}")


def main(argv: Sequence[str]) -> int:
    """Use exit 2 for an incomplete invocation and exit 1 for a rejected release."""
    parser = argparse.ArgumentParser(
        prog="maxitor extension check",
        description="Review an extension wheel against a Maxitor build without installing or running either wheel.",
        allow_abbrev=False,
    )
    parser.add_argument("wheel", type=Path, help="local extension wheel")
    parser.add_argument("--core", required=True, help="target Maxitor version")
    parser.add_argument("--core-wheel", type=Path, help="local Maxitor wheel, overrides the installed build")
    args = parser.parse_args(argv)
    try:
        target = select_core(args.core, args.core_wheel)
        wheel = review(args.wheel.read_bytes())
        check_requests(wheel.passport, target)
    except LookupError as error:
        parser.error(str(error))
    except (OSError, ValueError) as error:
        reason = "cannot read wheel" if isinstance(error, OSError) else str(error)
        print(f"{parser.prog}: {args.wheel.name}: {reason}", file=sys.stderr)
        return 1
    _report(wheel, target.passport.version)
    return 0
