"""Select one protected writer identity for each process of an activated core release."""

import os
import stat
from importlib.metadata import version
from pathlib import Path

from maxitor.core.extensions.selection import Selection
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.writer_settings import WriterSettings

from aoa.action_machine.runtime.action_product_machine import ActionProductMachine


def process_writer(role: str) -> WriterSettings | None:
    directory = os.environ.get("MAXITOR_EXTENSIONS_DIR")
    return writer_settings(Selection.pin(Path(directory)) if directory else None, role)


def writer_settings(selection: Selection | None, role: str) -> WriterSettings | None:
    """The deployment lock selects the feature. Environment variables only configure that selection."""
    if not selection or not any(entry.id == "events" for entry in selection.lock().extensions):
        return None
    if role not in {"web", "installer", "runner", "worker"}:
        raise ValueError("unknown core writer")
    setting = f"MAXITOR_EVENTS_{role.upper()}_KEY_FILE"
    key = Path(os.environ.get(setting, ""))
    if not key.is_file() or key.is_symlink() or stat.S_IMODE(key.stat().st_mode) & 0o077 or key.stat().st_uid != os.geteuid():
        raise ValueError(f"{setting} must be a protected service key file")
    raw = key.read_text(encoding="utf-8").strip()
    if not raw:
        raise ValueError(f"{setting} is empty")
    owner = f"core/{role}/{version('maxitor')}/{selection.generation}"
    return WriterSettings(
        owner, os.environ.get("MAXITOR_EVENTS_CORE_URL", "http://127.0.0.1:8020"), raw,
    )


def core_machine(settings: WriterSettings | None, *, machine: ActionProductMachine | None = None) -> EventMachine:
    """Web, installer, runner and the events worker share the core release catalog."""
    if settings is None or machine is not None:
        return EventMachine(machine=machine)
    release = select_core(version("maxitor")).writer
    if release is None:
        raise ValueError("missing core event contract")
    return EventMachine(release.contract, settings)
