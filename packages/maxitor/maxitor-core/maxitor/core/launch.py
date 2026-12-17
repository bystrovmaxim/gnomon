# packages/maxitor/maxitor-core/maxitor/core/launch.py
"""
``maxitor-core`` — the core's command: ``migrate`` brings the database up to date as maxitor_core, ``serve`` runs the
backend under uvicorn with proxy headers, so the request's address is the client's (research R4).
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from maxitor.core.extensions.selection import Selection


def _bootstrap(argv: list[str]) -> Selection | None:
    """Run the selected interpreter once. The bootstrap process never imports the server."""
    from maxitor.core.extensions.selection import Selection  # pylint: disable=import-outside-toplevel

    marker = "_MAXITOR_PINNED_GENERATION"
    expected = os.environ.pop(marker, None)
    location = os.environ.get("MAXITOR_EXTENSIONS_DIR")
    if location is None and expected is None:
        return None
    if not location:
        raise ValueError("deployment link is missing")
    selected = Selection.pin(Path(location))
    if expected is not None:
        if expected != selected.generation:
            raise ValueError("deployment changed during relaunch")
        selected.check_process()
        return selected
    executable = str(selected.runtime / "bin/python")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "MAXITOR_INSTALLER_"))}
    env.update({marker: selected.generation, "MAXITOR_EXTENSIONS_DIR": str(selected.link), "VIRTUAL_ENV": str(selected.runtime)})
    return os.execve(executable, [executable, "-I", "-B", "-m", "maxitor.core.launch", *argv], env)


def main(argv: list[str] | None = None) -> None:
    """Run ``migrate`` or ``serve``."""
    parser = argparse.ArgumentParser(prog="maxitor-core", description="Maxitor's core: its database and its backend.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate", help="Run the core's migrations as maxitor_core ($MAXITOR_CORE_DSN)")
    worker=commands.add_parser("worker",help="Run a selected extension worker")
    worker.add_argument("service",choices=["events"])
    serve = commands.add_parser("serve", help="Run the core's backend")
    serve.add_argument("--host", default=os.environ.get("MAXITOR_CORE_HOST", "127.0.0.1"))
    serve.add_argument("--port", type=int, default=int(os.environ.get("MAXITOR_CORE_PORT", "8020")))
    serve.add_argument("--forwarded-allow-ips", default=os.environ.get("MAXITOR_FORWARDED_ALLOW_IPS", "127.0.0.1"))
    args = parser.parse_args(argv)
    if args.command == "migrate":
        from maxitor.core.migrate import apply_migrations  # pylint: disable=import-outside-toplevel
        from maxitor.core.schemas import CoreSchemas  # pylint: disable=import-outside-toplevel
        from maxitor.core.storage.migrations_storage import MigrationsStorage  # pylint: disable=import-outside-toplevel

        storage = MigrationsStorage(connection_params=os.environ["MAXITOR_CORE_DSN"])
        for name in asyncio.run(apply_migrations(storage, CoreSchemas.from_environment())):
            print(name)
        return
    try:
        selected = _bootstrap(argv if argv is not None else sys.argv[1:])
        if args.command=="worker":
            if not selected:
                raise ValueError("events worker needs a selected deployment")
            from maxitor.core.extensions.event_worker import run_worker  # pylint: disable=import-outside-toplevel
            asyncio.run(run_worker(selected))
            return
    except (ValueError, OSError) as error:
        reason = str(error) if isinstance(error, ValueError) else "interpreter could not start"
        print(f"maxitor-core {args.command}: deployment refused: {reason}", file=sys.stderr)
        raise SystemExit(1) from None
    import uvicorn  # pylint: disable=import-outside-toplevel
    from maxitor.core.server import create_app  # pylint: disable=import-outside-toplevel
    from maxitor.core.settings import CoreSettings  # pylint: disable=import-outside-toplevel

    app = create_app(settings=CoreSettings.from_environment(selection=selected)) if selected else create_app()
    uvicorn.run(
        app, host=args.host, port=args.port, proxy_headers=True, forwarded_allow_ips=args.forwarded_allow_ips
    )


if __name__ == "__main__":
    main()
