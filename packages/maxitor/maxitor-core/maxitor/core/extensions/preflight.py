# packages/maxitor/maxitor-core/maxitor/core/extensions/preflight.py
"""Check all identities and migration histories before the first entry point can be loaded."""

import hashlib
from collections.abc import Mapping
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path
from typing import Any

from maxitor.core.datamodel.platform.enabled_extension import EnabledExtension
from maxitor.core.extensions.extension_runtime import ExtensionRuntime
from maxitor.core.extensions.migrate import Script, pending
from maxitor.core.extensions.registered_socket import RegisteredSocket, check_registry
from maxitor.core.extensions.selection import Selection
from maxitor.core.extensions.settings_file import PASSWORD, read_settings
from maxitor.core.storage.extension_migrations_storage import ExtensionMigrationsStorage
from maxitor_plugin_sdk.core_target import CoreTarget
from maxitor_plugin_sdk.extensions.catalog import decide_grants
from maxitor_plugin_sdk.extensions.files import distribution, open_wheel
from maxitor_plugin_sdk.extensions.lock import Entry, Lock
from maxitor_plugin_sdk.extensions.passport import FILENAME, Passport
from maxitor_plugin_sdk.extensions.wheel import GROUP, review, verify_installed

from aoa.action_machine.resources.postgres import PostgresPool


@dataclass(frozen=True)
class Candidate:
    """Public identity and pinned inputs with private settings excluded from diagnostics."""

    entry: Entry
    passport: Passport
    package: str
    point: metadata.EntryPoint
    scripts: tuple[Script, ...]
    settings: dict[str, str] = field(repr=False)


@dataclass(frozen=True)
class Prepared:
    """Private connection and verified forward changes for a single identity."""

    candidate: Candidate
    storage: ExtensionMigrationsStorage = field(repr=False)
    pool: PostgresPool = field(repr=False)
    changes: tuple[Script, ...]
    completed: int

    @property
    def entry(self) -> Entry:
        """The release supplying these changes."""
        return self.candidate.entry


@dataclass(frozen=True)
class Plan:
    """A complete successful decision under the deployment guard."""

    selection: Selection
    lock: Lock
    target: CoreTarget
    registry: Mapping[str, RegisteredSocket]
    items: tuple[Prepared, ...]


def _check_inventory(lock: Lock | None, active: Mapping[str, EnabledExtension]) -> None:
    entries = {item.id: item for item in lock.extensions} if lock else {}
    missing = active.keys() - entries.keys()
    if missing:
        raise ValueError(f"missing enabled extensions: {', '.join(sorted(missing))}")
    for key, row in active.items():
        item = entries[key]
        if row.package_name != item.package or (row.version == item.version and row.wheel_sha256 != item.sha256):
            raise ValueError(f"{key}: activated package identity or wheel digest changed")


def _folders(selection: Selection, lock: Lock) -> None:
    expected = {entry.id for entry in lock.extensions}
    contents = {p.name for p in selection.folder.iterdir()} - {"extensions.lock"}
    if expected != contents:
        raise ValueError(f"deployment folders differ from lock: {', '.join(sorted(expected ^ contents))}")


def _private(root: Path, item: Entry, passport: Passport) -> dict[str, str]:
    try:
        values = read_settings(root / f"{item.id}.env")
        if values.keys() != {PASSWORD, *passport.settings}:
            raise ValueError
        return values
    except (OSError, ValueError):
        raise ValueError(f"{item.id}: missing or unsafe private settings in {item.id}.env") from None


def _candidate(selection: Selection, item: Entry) -> Candidate:
    root = selection.folder / item.id
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"{item.id}: missing or unsafe extension folder")
    expected = {item.wheel, FILENAME, f"{item.id}.env"}
    names = {p.name for p in root.iterdir()}
    if names != expected:
        raise ValueError(f"{item.id}: settings or payload files differ: {', '.join(sorted(names ^ expected))}")
    for filename in (item.wheel, FILENAME):
        path = root / filename
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError(f"{item.id}: unsafe {filename}")
    data = (root / item.wheel).read_bytes()
    if hashlib.sha256(data).hexdigest() != item.sha256:
        raise ValueError(f"{item.id}: {item.wheel} sha256 mismatch")
    wheel = review(data)
    passport = wheel.passport
    if (passport.id, passport.version, wheel.name) != (item.id, item.version, item.package):
        raise ValueError(f"{item.id}: {item.wheel} distribution or passport mismatch")
    package = wheel.package.replace(".", "/")
    with open_wheel(data) as archive:
        if (root / FILENAME).read_bytes() != archive.read(f"{package}/{FILENAME}"):
            raise ValueError(f"{item.id}: {FILENAME} differs from the verified wheel")
        prefix = f"{package}/{passport.migrations}/"
        names_sql = sorted(name for name in archive.namelist() if name.startswith(prefix) and name.endswith(".sql"))
        files = tuple(Script.read(item.id, name[len(prefix) :], archive.read(name)) for name in names_sql)
        info = distribution(archive)[2]
    verify_installed(selection.site, data, package=wheel.package)
    # Isolated mode prevents cache writes, but Python can still read existing bytecode.
    if any((selection.site / package).rglob("*.pyc")):
        raise ValueError(f"{item.id}: unexpected bytecode in the installed payload")
    dist = metadata.Distribution.at(selection.site / info)
    (point,) = dist.entry_points.select(group=GROUP, name=item.id)
    return Candidate(item, passport, wheel.package, point, files, _private(root, item, passport))


def _review(selection: Selection, entry: Entry) -> Candidate:
    try:
        return _candidate(selection, entry)
    except OSError:
        raise ValueError(f"{entry.id}: unreadable deployment or installed package {entry.package}") from None
    except ValueError as error:
        raise ValueError(f"{entry.id}: {error}") from None


async def _history(
    candidate: Candidate, active: EnabledExtension | None, host: ExtensionRuntime, stack: AsyncExitStack
) -> Prepared:
    item = candidate.entry
    try:
        database = host.database(item.id, candidate.settings.pop(PASSWORD))
        storage, pool = await stack.enter_async_context(database)
    except Exception:
        raise ValueError(f"{item.id}: cannot open private login ext_{item.id}") from None
    try:
        rows = await storage.ledger(item.id)
    except ValueError:
        raise
    except Exception:
        raise ValueError(f"{item.id}: cannot read ext_{item.id}.extension_migrations") from None
    changes = pending(
        item.id, item.version, candidate.scripts, rows, enabled_version=active.version if active else None
    )
    return Prepared(candidate, storage, pool, changes, len(rows))


async def preflight(
    selection: Selection | None, host: ExtensionRuntime, session: Any, stack: AsyncExitStack
) -> Plan | None:
    """Make one set decision. Never import a candidate while another may still be refused."""
    if selection:
        selection.recheck()
    active = {row.extension_key: row for row in await host.enabled(session)}
    lock = selection.lock() if selection else None
    _check_inventory(lock, active)
    if selection is None or lock is None:
        return None
    _folders(selection, lock)
    target, registry = host.build(selection, lock)
    check_registry(target, registry)
    candidates = tuple(_review(selection, item) for item in lock.extensions)
    approvals = {item.id: item.sockets for item in lock.extensions}
    decide_grants(target, (candidate.passport for candidate in candidates), approvals)
    conflicts = await host.compatibility(session, lock)
    if conflicts:
        raise ValueError(f"incompatible installed plugins: {', '.join(sorted(conflicts))}")
    prepared = []
    for candidate in candidates:
        prepared.append(await _history(candidate, active.get(candidate.entry.id), host, stack))
    return Plan(selection, lock, target, registry, tuple(prepared))
