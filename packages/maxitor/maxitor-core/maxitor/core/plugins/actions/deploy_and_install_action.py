# packages/maxitor/maxitor-core/maxitor/core/plugins/actions/deploy_and_install_action.py
"""
DeployAndInstallAction — the installer finishes one install: deploys its version if no organization has, and enables it.

::

    installing ──▶ (frontend built for this core? version not deployed? build it) ──▶ enabled
         └──────▶ any failure: nothing built, nothing of the organization changed ──▶ failed (with the reason)

The frontend is built before, by BuildFrontendAction, outside any lock; a version whose frontend has no built build
for the running core version is not deployed, and the install fails with the build's error.

Deploying and enabling are one transaction under the row's claim, the version's lock and the organization's lock;
the version's environment file is written inside it and removed if it rolls back.
"""

from __future__ import annotations

import hashlib
import secrets
from typing import Any, Literal, cast

from maxitor.core.errors import ConflictError
from maxitor.core.plugins.actions.admit_requirements import admit
from maxitor.core.plugins.actions.review_plugin_change_action import ReviewChangeParams, ReviewPluginChangeAction
from maxitor.core.plugins.core_keys import CoreKeysError, core_keys
from maxitor.core.plugins.events import (
    DeployFailedEvent,
    DeploySkippedEvent,
    PluginInstalledEvent,
    VersionDeployedEvent,
)
from maxitor.core.plugins.frontend_builder import core_version
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.schema_name import schema_name_of
from maxitor.core.plugins.scram import scram_verifier
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_runtime_storage import RUNTIME_CONNECTION_KEY, PluginRuntimeStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.core.plugins.wheel import WheelContents, WheelRefusedError, read_wheel
from maxitor_plugin_sdk.plugin_schema import PluginSchemaError, with_receipts
from pydantic import Field

from aoa.action_machine.exceptions.handle_error import HandleError
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.emits import emits
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging import Channel
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

#: What may go wrong while a version is read or built; anything else is a fault of the installer itself.
DEPLOY_FAILURES = (HandleError, WheelRefusedError, PluginSchemaError, CoreKeysError, ValueError, OSError)


class FrontendNotBuiltError(ValueError):
    """The version's frontend has no built build for the running core version; the message says why."""


def frontend_problem(build: dict[str, Any] | None, core: str) -> str | None:
    """Why a version cannot be deployed for want of its frontend's build, or ``None`` when it is built."""
    if build is None or build["state"] == "building":
        return f"the frontend is not built for the core {core}"
    if build["state"] == "failed":
        return f"the frontend could not be built for the core {core}: {build['error']}"
    return None


class DeployParams(BaseParams):
    """One install waiting for the installer."""

    organization_id: str = Field(description="The organization")
    row_id: str = Field(description="The organization's plugin row, in installing")
    version_id: str | None = Field(default=None, description="Version taken from the queue before the frontend build")


class DeployResult(BaseResult):
    """How the install ended."""

    state: Literal["enabled", "failed", "busy", "gone"] = Field(
        description="enabled; failed with the reason kept in the row; busy when another installer holds the row;"
        " gone when the row is no longer installing",
    )


@meta(description="Deploy an install's version if it is not deployed yet, and enable the plugin", domain=PluginsDomain)
@check_roles(InstallerRole)
@depends(ReviewPluginChangeAction, mode=UseCase.extend, description="Check the complete proposed selection before publishing it")
@connection(PluginRegistryStorage, key=REGISTRY, description="The schema plugins, as maxitor_installer")
@connection(WheelStorage, key=WHEELS_CONNECTION_KEY, description="The wheels Maxitor keeps, by SHA-256")
@connection(PluginRuntimeStorage, key=RUNTIME_CONNECTION_KEY, description="The environment files of deployed versions")
class DeployAndInstallAction(BaseAction[DeployParams, DeployResult]):
    """
    AI-CORE-BEGIN
    ROLE: Finish one install, in the installer's process.
    CONTRACT: A version is built at most once for all of Maxitor; a failure leaves no schema, user, table or file and
        the row failed with the reason; a row another installer holds is left alone.
    INVARIANTS: The version user's password goes only into its environment file; the database sees its verifier.
    AI-CORE-END
    """

    @summary_aspect("Claim the row, build the version if needed, enable the plugin — or record why not")
    @emits(VersionDeployedEvent, DeploySkippedEvent, PluginInstalledEvent, DeployFailedEvent)
    async def deploy_summary(
        self, params: DeployParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> DeployResult:
        """One transaction; on failure a second one records it."""
        _ = state
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        runtime = cast(PluginRuntimeStorage, connections[RUNTIME_CONNECTION_KEY])
        row = await store.row(params.organization_id, params.row_id)
        if (
            row is None
            or row["state"] != "installing"
            or (params.version_id is not None and row["version_id"] != params.version_id)
        ):
            return DeployResult(state="gone")
        schema_name = ""
        reason = ""
        operation = type(self).__name__
        wrote_env = False

        async def work() -> str:
            nonlocal wrote_env, schema_name, reason
            await store.deployment_guard(organization=params.organization_id)
            if not await store.try_claim(f"install:{params.row_id}"):
                return "busy"
            pending = await store.row(params.organization_id, params.row_id)
            if not _same_request(row, pending):
                return "gone"
            await store.version_lock(row["version_id"])
            version = await store.version(row["version_id"])
            if version is None:
                return "gone"
            try:
                await admit(store, {**version, "version_id": version["id"]}, journal_transition=True)
            except ConflictError as conflict:
                reason = f"{conflict.reason}: {conflict.details['detail']}"
                await _mark_failed(store, params, reason, operation)
                return "failed"
            await _require_frontend(store, version["id"])
            schema_name = schema_name_of(version["name"], version["version"])
            built = version.get("deployed_at") is None and version["schema_name"] is None
            if built:
                service_key = secrets.token_urlsafe(32)
                wheel = cast(WheelStorage, connections[WHEELS_CONNECTION_KEY]).read(version["sha256"])
                if wheel is None:
                    raise ValueError(f"the wheel {version['sha256']} is not in the store")
                contents = read_wheel(wheel, expected_sha256=version["sha256"])
                user, password = await self._storage(contents, store, schema_name)
                wrote_env = True
                runtime.write_env(schema_name, user, password, service_key)
                changed = await store.plugin_lock(version["plugin_id"])
                await store.update(
                    "plugin_version",
                    {"id": version["id"]},
                    {
                        "schema_name": schema_name if user else None,
                        "database_user": user or None,
                        "service_key_hash": hashlib.sha256(service_key.encode("utf-8")).hexdigest(),
                        "deployed_at": changed,
                        "updated_at": changed,
                    },
                    changed,
                    None,
                    operation,
                )
            changed = await store.organization_lock(params.organization_id)
            await box.run(ReviewPluginChangeAction,ReviewChangeParams(
                organization=params.organization_id,installation=params.row_id,version=version["id"],mode="install"
            ),{REGISTRY:store})
            await store.update(
                "organization_plugin",
                {"organization_id": params.organization_id, "id": params.row_id},
                {"state": "enabled", "reason": None, "updated_at": changed},
                changed,
                None,
                operation,
            )
            return "built" if built else "skipped"

        try:
            outcome = await store.in_transaction(work)
        except DEPLOY_FAILURES as error:
            if wrote_env:
                runtime.remove_env(schema_name)
            reason = _reason(error)
            outcome = await self._fail(store, params, row, reason, operation)
        return await self._report(box, params, row, outcome, reason, schema_name)

    @staticmethod
    async def _storage(contents: WheelContents, store: PluginRegistryStorage, schema_name: str) -> tuple[str, str]:
        user, password = "", ""
        database = contents.passport.get("database") or {}
        if database:
            user, password = f"plg_{schema_name}", secrets.token_urlsafe(32)
            plugin_schema = contents.plugin_schema()
            events = contents.passport.get("events", {})
            if events.get("receives") or events.get("journal"):
                plugin_schema = with_receipts(plugin_schema)
            keys = core_keys(contents.file(database.get("foreign_keys")), plugin_schema)
            await store.build_version(schema_name, user, scram_verifier(password), plugin_schema, keys)
        return user, password

    @staticmethod
    async def _report(
        box: ToolsBox, params: DeployParams, row: dict[str, Any], outcome: str, reason: str, schema_name: str
    ) -> DeployResult:
        """Report only the outcome that survived the transaction."""
        if outcome == "failed":
            await box.critical(
                Channel.business,
                "Deploying {%var.passport_id} {%var.version} for {%var.organization_id} failed: {%var.reason}",
                DeployFailedEvent(
                    organization_id=params.organization_id,
                    passport_id=row["passport_id"],
                    version=row["version"],
                    reason=reason,
                ),
            )
            return DeployResult(state="failed")
        if outcome == "busy":
            return DeployResult(state="busy")
        if outcome == "gone":
            return DeployResult(state="gone")
        if outcome == "built":
            await box.info(
                Channel.business,
                "Version {%var.passport_id} {%var.version} deployed as {%var.schema_name}",
                VersionDeployedEvent(passport_id=row["passport_id"], version=row["version"], schema_name=schema_name),
            )
        else:
            await box.info(
                Channel.business,
                "{%var.passport_id} already deployed as {%var.schema_name}; nothing built for {%var.organization_id}",
                DeploySkippedEvent(
                    organization_id=params.organization_id, passport_id=row["passport_id"], schema_name=schema_name
                ),
            )
        await box.info(
            Channel.business,
            "{%var.passport_id} {%var.version} installed in {%var.organization_id}",
            PluginInstalledEvent(
                organization_id=params.organization_id, passport_id=row["passport_id"], version=row["version"]
            ),
        )
        return DeployResult(state="enabled")

    @staticmethod
    async def _fail(
        store: PluginRegistryStorage, params: DeployParams, row: dict[str, Any], reason: str, operation: str
    ) -> str:
        """A rollback releases the original claim. Reacquire it before recording a build failure."""

        async def work() -> str:
            await store.deployment_guard(organization=params.organization_id)
            if not await store.try_claim(f"install:{params.row_id}"):
                return "busy"
            if not _same_request(row, await store.row(params.organization_id, params.row_id)):
                return "gone"
            await _mark_failed(store, params, reason, operation)
            return "failed"

        return str(await store.in_transaction(work))


def _same_request(expected: dict[str, Any], current: dict[str, Any] | None) -> bool:
    """A retry of the same row is a new attempt with a different update time."""
    return (
        current is not None
        and current["state"] == "installing"
        and (current["version_id"], current.get("updated_at")) == (expected["version_id"], expected.get("updated_at"))
    )


async def _mark_failed(store: PluginRegistryStorage, params: DeployParams, reason: str, operation: str) -> None:
    changed = await store.organization_lock(params.organization_id)
    await store.update(
        "organization_plugin",
        {"organization_id": params.organization_id, "id": params.row_id},
        {"state": "failed", "reason": reason, "updated_at": changed},
        changed,
        None,
        operation,
    )


async def _require_frontend(store: PluginRegistryStorage, version_id: str) -> None:
    """Raise ``FrontendNotBuiltError`` unless the version's frontend is built for the running core version."""
    core = core_version()
    problem = frontend_problem(await store.build(version_id, core), core)
    if problem:
        raise FrontendNotBuiltError(problem)


def _reason(error: Exception) -> str:
    """What failed, in a line a page can show; the database's own words when it was the database."""
    if isinstance(error, FrontendNotBuiltError):
        return str(error)[:500]
    cause = error.__cause__ if isinstance(error, HandleError) and error.__cause__ is not None else error
    return f"{type(cause).__name__}: {cause}"[:500]
