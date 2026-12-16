# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/extensions/setup_action.py
"""One administrator invocation, from read-only review to durable release selection."""

import asyncio
import shutil
from pathlib import Path
from typing import Any, cast

from maxitor.core.extensions.compatibility import installed_conflicts
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.storage.deployment_guard import dedicated
from maxitor.core.storage.extension_storage import installer_inventory
from maxitor.plugin_installer.extensions import build_release, publication, recovery
from maxitor.plugin_installer.extensions.provision import inspect_role, provision
from maxitor.plugin_installer.extensions.review import Release, review
from maxitor.plugin_installer.extensions.settings import Host, transfer
from maxitor.plugin_installer.extensions.setup_controller import Outcome, SetupController
from maxitor_plugin_sdk.extensions.lock import Entry, Lock
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection as uses
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

SETUP = "extension_setup"


async def _inspect(
    host: Host, connection: Any, path: Path, current: Lock | None
) -> tuple[Release, dict[str, str | None]]:
    active = await installer_inventory(connection, host.schemas)
    enabled = tuple(Entry(row.extension_key, row.package_name, row.version, "", row.wheel_sha256, {}) for row in active)
    release = review(path, current, enabled, host.schemas)
    published = {entry.id for entry in current.extensions} if current else set()
    known = published | {item.id for item in enabled}
    sources: dict[str, str | None] = {}
    for item in release.extensions:
        identity = item.entry.id
        exists = await inspect_role(connection, identity, identity in known)
        if current and identity in published:
            sources[identity] = current.generation
        elif exists:
            if identity in known:
                raise ValueError(f"{identity}: missing the previously selected credentials")
            sources[identity] = recovery.recover(host.link, identity, item.entry.package)
        else:
            sources[identity] = None
    return release, sources


async def build_candidate(candidate: Path, release: Release) -> None:
    """Package work holds no connection or guard. Do not race cleanup with a cancelled build."""
    task = asyncio.create_task(asyncio.to_thread(build_release.build, candidate, release))
    try:
        await asyncio.shield(task)
    except asyncio.CancelledError:
        await task
        raise


async def _private_files(
    host: Host, candidate: Path, release: Release, current: Lock | None, sources: dict[str, str | None]
) -> dict[str, str]:
    publication.payload(candidate, release, host.uid)
    baseline = current.generation if current else None
    verifiers = {}
    for item in release.extensions:
        identity = item.entry.id
        verifier = await transfer(host, candidate, item, baseline, sources[identity])
        if (verifier is None) != (sources[identity] is not None):
            raise ValueError(f"{identity}: invalid private settings acknowledgment")
        if verifier is not None:
            verifiers[identity] = verifier
    return verifiers


def _select(link: Path, candidate: Path, lock: Lock) -> Outcome:
    try:
        publication.switch(link, candidate)
    except OSError:
        if recovery.selected(link) != lock:
            raise
        return Outcome(lock, "selection confirmed after a lost acknowledgment or directory sync error")
    try:
        recovery.forget(link, lock)
    except OSError:
        return Outcome(lock, "selection confirmed but preparation record cleanup failed")
    return Outcome(lock)


async def _check_installed(connection: Any, host: Host, release: Release) -> None:
    entries = tuple(item.entry for item in release.extensions)
    conflicts = await installed_conflicts(connection, host.schemas, entries, release.target)
    if conflicts:
        raise ValueError(f"incompatible installed plugins: {', '.join(sorted(conflicts))}")


async def prepare(host: Host, profile: Path) -> Outcome:
    """Repeat the complete decision under the guard. Only a prepared record can authorize recovery."""
    current = recovery.selected(host.link)
    async with dedicated(host.dsn, exclusive=False) as connection:
        release, _ = await _inspect(host, connection, profile, current)
        await _check_installed(connection, host, release)
    candidate = publication.allocate(host.link)
    protected = False
    published: Outcome | None = None
    try:
        await build_candidate(candidate, release)
        async with dedicated(host.dsn, exclusive=True) as connection:
            if recovery.selected(host.link) != current:
                raise ValueError("stale setup candidate, selected generation changed")
            checked, sources = await _inspect(host, connection, profile, current)
            if checked != release:
                raise ValueError("stale setup candidate, profile or package inputs changed")
            await _check_installed(connection, host, checked)
            try:
                verifiers = await _private_files(host, candidate, checked, current, sources)
            finally:
                publication.finish_transfer(candidate)
            lock = checked.lock(candidate.name)
            publication.seal(candidate, lock)
            recovery.remember(candidate, set(verifiers))
            # A connection failure at commit can leave newly provisioned logins in need of these files.
            protected = True
            await provision(connection, verifiers)
            published = _select(host.link, candidate, lock)
            return published
    except (OSError, RuntimeError):
        if published is not None:
            return Outcome(published.lock, "selection confirmed but deployment guard cleanup failed")
        raise
    finally:
        if not protected:
            try:
                shutil.rmtree(candidate)
            except PermissionError:
                # Core-owned private directories cannot be purged by an unprivileged operator.
                # Keep this unsealed generation unselected and release its package files.
                if (candidate / "runtime").is_dir():
                    shutil.rmtree(candidate / "runtime")


class SetupParams(BaseParams):
    """The host determines all privileged inputs."""

    profile: str = Field(description="Path to the operator's complete release profile")


class SetupResult(BaseResult):
    """A public summary suitable for noninteractive administration."""

    accepted: bool = Field(description="Whether the complete deployment was selected")
    report: str = Field(description="Public core fingerprints and selected releases or a safe refusal")


@meta(description="Select a reviewed deployment of core extensions under the installation guard", domain=PluginsDomain)
@check_roles(InstallerRole)
@uses(SetupController, key=SETUP, description="The local installer host and its protected settings operation")
class SetupAction(BaseAction[SetupParams, SetupResult]):
    """Prepare one complete deployment without executing any extension migrations or bindings."""

    @summary_aspect("Prepare and select the administrator's deployment")
    async def setup_summary(
        self, params: SetupParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> SetupResult:
        """The result contains no settings, environment variables or credentials."""
        _ = state, box
        try:
            result = await cast(SetupController, connections[SETUP]).publish(Path(params.profile))
        except ValueError as error:
            return SetupResult(accepted=False, report=str(error))
        lock = result.lock
        items = ", ".join(f"{item.id}=={item.version}" for item in lock.extensions) or "none"
        report = (
            f"selected {lock.generation} maxitor=={lock.core_version} manifest_sha256={lock.core_manifest_sha256} "
            f"wheel_sha256={lock.core_wheel_sha256} extensions={items}"
        )
        return SetupResult(accepted=True, report=f"{report}\nwarning: {result.warning}" if result.warning else report)
