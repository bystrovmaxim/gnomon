# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/settings.py
"""
InstallerSettings — the installer's process settings, read once from the environment.

The DSN carries the password of maxitor_installer: it lives in this process only, never in the core's web process
(FR-023), and never in a ``repr``, a log or an event.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from maxitor.core.plugins.event_process import process_writer
from maxitor.core.schemas import CoreSchemas
from maxitor_plugin_sdk.events.writer_settings import WriterSettings, positive


@dataclass(frozen=True)
class InstallerSettings:
    """
    AI-CORE-BEGIN
    ROLE: What the installer's process is configured with.
    CONTRACT: ``from_environment`` reads MAXITOR_INSTALLER_DSN (required), MAXITOR_WHEEL_STORE,
        MAXITOR_PLUGIN_RUNTIME, MAXITOR_PLUGIN_BUILDS, MAXITOR_WHEEL_MAX_BYTES, MAXITOR_WHEEL_TIMEOUT_SECONDS
        and MAXITOR_INSTALLER_PERIOD_SECONDS. The worker follows MAXITOR_EXTENSIONS_DIR at admission. Setup also reads MAXITOR_CORE_USER
        and the physical schema names. MAXITOR_REMOVAL_BATCH_SIZE bounds each cleanup transaction.
        MAXITOR_REMOVAL_PAUSE_MS sets the pause between committed batches.
    INVARIANTS: The DSN is never in the ``repr``.
    AI-CORE-END
    """

    dsn: str = field(repr=False)
    wheel_store: Path = Path(".core-stand/wheels")
    runtime: Path = Path(".core-stand/plugins")
    #: Where the frontends' builds work: the sources out of the wheel, npm's cache, the image's files.
    builds: Path = Path(".core-stand/builds")
    wheel_max_bytes: int = 50 * 1024 * 1024
    wheel_timeout_seconds: float = 60.0
    period_seconds: float = 60.0
    extensions_dir: Path | None = None
    core_user: str | None = None
    schemas: CoreSchemas = field(default_factory=CoreSchemas)

    writer: WriterSettings | None = None
    drain_timeout_seconds: int = 60
    removal_socket: Path | None = None
    removal_batch_size: int = 1000
    removal_pause_ms: int = 50

    def __post_init__(self) -> None:
        if not isinstance(self.removal_batch_size, int) or isinstance(self.removal_batch_size, bool) or self.removal_batch_size <= 0:
            raise ValueError("removal_batch_size must be a positive integer")
        if not isinstance(self.removal_pause_ms, int) or isinstance(self.removal_pause_ms, bool) or self.removal_pause_ms < 0:
            raise ValueError("removal_pause_ms must be a nonnegative integer")

    @classmethod
    def from_environment(cls, *, preparing: bool = False) -> InstallerSettings:
        """Only a running installer needs an existing selection and its sender."""
        env = os.environ
        pause = env.get("MAXITOR_REMOVAL_PAUSE_MS", "50")
        if not re.fullmatch("0|[1-9][0-9]*", pause):
            raise ValueError("MAXITOR_REMOVAL_PAUSE_MS must be a nonnegative decimal integer")
        return cls(
            writer=None if preparing else process_writer("installer"),
            drain_timeout_seconds=positive("MAXITOR_EVENTS_DRAIN_TIMEOUT_SECONDS", 60),
            dsn=env["MAXITOR_INSTALLER_DSN"],
            extensions_dir=Path(env["MAXITOR_EXTENSIONS_DIR"]).absolute()
            if env.get("MAXITOR_EXTENSIONS_DIR")
            else None,
            core_user=env.get("MAXITOR_CORE_USER"),
            schemas=CoreSchemas.from_environment(),
            removal_socket=Path(env["MAXITOR_REMOVAL_SOCKET"]) if env.get("MAXITOR_REMOVAL_SOCKET") else None,
            removal_batch_size=positive("MAXITOR_REMOVAL_BATCH_SIZE", 1000),
            removal_pause_ms=int(pause),
            wheel_store=Path(env.get("MAXITOR_WHEEL_STORE", ".core-stand/wheels")),
            runtime=Path(env.get("MAXITOR_PLUGIN_RUNTIME", ".core-stand/plugins")),
            builds=Path(env.get("MAXITOR_PLUGIN_BUILDS", ".core-stand/builds")),
            wheel_max_bytes=int(env.get("MAXITOR_WHEEL_MAX_BYTES", str(50 * 1024 * 1024))),
            wheel_timeout_seconds=float(env.get("MAXITOR_WHEEL_TIMEOUT_SECONDS", "60")),
            period_seconds=float(env.get("MAXITOR_INSTALLER_PERIOD_SECONDS", "60")),
        )
