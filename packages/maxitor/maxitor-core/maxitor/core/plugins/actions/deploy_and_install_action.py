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
from contextlib import ExitStack
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.errors import ConflictError
from maxitor.core.plugins.actions.admit_requirements import admit
from maxitor.core.plugins.actions.apply_event_periods_action import ApplyEventPeriodsAction, ApplyEventPeriodsParams
from maxitor.core.plugins.actions.check_event_inventory_action import CheckEventInventoryAction, EventInventoryParams
from maxitor.core.plugins.actions.review_plugin_change_action import ReviewChangeParams, ReviewPluginChangeAction
from maxitor.core.plugins.actions.verify_install_destination_action import (
    VerifyInstallDestinationAction,
    VerifyInstallDestinationParams,
)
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
from maxitor.core.plugins.wheel import WheelRefusedError
from maxitor_plugin_sdk.plugin_schema import PluginSchemaError
from pydantic import Field

from aoa.action_machine.exceptions.handle_error import HandleError
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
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


def require_frontend(build: dict[str, Any] | None, core: str) -> None:
    """Require a completed frontend build for the current core."""
    if build is None or build["state"] == "building":
        raise FrontendNotBuiltError(f"the frontend is not built for the core {core}")
    if build["state"] == "failed":
        raise FrontendNotBuiltError(f"the frontend could not be built for the core {core}: {build['error']}")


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
@depends(ApplyEventPeriodsAction, mode=UseCase.extend, description="Publish coverage on the same selection transaction")
@check_roles(InstallerRole)
@depends(VerifyInstallDestinationAction, mode=UseCase.extend, description="Check for data from an earlier installation")
@depends(CheckEventInventoryAction, mode=UseCase.extend, description="Check the reviewed event declarations")
@depends(
    ReviewPluginChangeAction,
    mode=UseCase.extend,
    description="Check the complete proposed selection before publishing it",
)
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

    @result_instance("pending", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Pin the request still waiting for this worker's version")
    async def pending_aspect(
        self, params: DeployParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state, box
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        row = await store.row(params.organization_id, params.row_id)
        if (
            row is None
            or row["state"] != "installing"
            or (params.version_id is not None and row["version_id"] != params.version_id)
        ):
            return {"pending": {}}
        return {"pending": row}

    @result_instance("attempt", dict, required=True, opaque=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Admit the exact pending request under the claim before deploying and enabling it")
    async def installation_aspect(
        self, params: DeployParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        row = cast(dict[str, Any], state["pending"])
        if not row:
            return {"attempt": {"outcome": "gone"}}
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        runtime = cast(PluginRuntimeStorage, connections[RUNTIME_CONNECTION_KEY])
        operation = type(self).__name__
        cleanup = ExitStack()
        try:
            async with store.transaction():
                await store.deployment_guard(organization=params.organization_id)
                if not await store.try_claim(f"install:{params.row_id}"):
                    return {"attempt": {"outcome": "busy"}}
                version = await store.locked_installation_version(
                    params.organization_id, params.row_id, (row["state"], row["version_id"], row.get("updated_at"))
                )
                if version is None or version.plugin.entity is None:
                    return {"attempt": {"outcome": "gone"}}
                try:
                    if await admit(
                        store,
                        {"version_id": version.id, "passport_id": version.plugin.entity.passport_id, "version": version.version},
                        journal_transition=True,
                    ):
                        await box.run(
                            CheckEventInventoryAction,
                            EventInventoryParams(activation=True, version_id=version.id, digest=version.sha256),
                            {REGISTRY: store},
                        )
                except ConflictError as conflict:
                    reason = f"{conflict.reason}: {conflict.details['detail']}"
                    await store.fail_installation(params.organization_id, params.row_id, reason, operation)
                    return {"attempt": {"outcome": "failed", "row": row, "reason": reason}}
                core = core_version()
                require_frontend(await store.build(version.id, core), core)
                schema_name = schema_name_of(version.plugin.entity.name, version.version)
                built = version.deployed_at is None and version.schema_name is None
                # A reused deployment still needs the original, digest-checked contract for this organization.
                contents = cast(WheelStorage, connections[WHEELS_CONNECTION_KEY]).contents(version.sha256)
                database = contents.passport.get("database")
                plugin_schema = contents.plugin_schema(include_receipts=True)
                keys = core_keys(contents.file(database.get("foreign_keys") if database else None), plugin_schema)
                if built:
                    service_key = secrets.token_urlsafe(32)
                    user, password = "", ""
                    if database:
                        user, password = f"plg_{schema_name}", secrets.token_urlsafe(32)
                        await store.build_version(schema_name, user, scram_verifier(password), plugin_schema, keys)
                    cleanup.callback(runtime.remove_env, schema_name)
                    runtime.write_env(schema_name, user, password, service_key)
                    changed = await store.plugin_lock(version.plugin.id)
                    await store.update(
                        "plugin_version",
                        {"id": version.id},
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
                if not built:
                    destination = await box.run(VerifyInstallDestinationAction, VerifyInstallDestinationParams(
                        release=UUID(version.id), expected_namespace=schema_name if database else None,
                        namespace=version.schema_name, login=version.database_user,
                        declaration=plugin_schema, external=keys,
                    ), {REGISTRY: store})
                    if await store.populated_tables(UUID(params.organization_id), version, destination.tables):
                        raise ValueError("could not verify an empty installation destination")
                review = await box.run(
                    ReviewPluginChangeAction,
                    ReviewChangeParams(
                        organization=params.organization_id,
                        installation=params.row_id,
                        version=version.id,
                        mode="install",
                        wheel_digest=version.sha256,
                        wheel_references=contents.references,
                    ),
                    {REGISTRY: store},
                )
                if contents.references.version is not None:
                    await store.activate_references(
                        schema_name, plugin_schema.reference_roles, params.organization_id, params.row_id, changed,
                    )
                await store.update(
                    "organization_plugin",
                    {"organization_id": params.organization_id, "id": params.row_id},
                    {"state": "enabled", "reason": None, "updated_at": changed},
                    changed,
                    None,
                    operation,
                )
                if review.event_effects:
                    await box.run(ApplyEventPeriodsAction, ApplyEventPeriodsParams(
                        organization=UUID(params.organization_id), changed_at=changed,
                        selections=review.selections, candidate=review.candidate,
                    ), {REGISTRY: store})
            return {"attempt": {"outcome": "built" if built else "skipped", "row": row, "schema": schema_name}}
        except DEPLOY_FAILURES as error:
            cleanup.close()
            return {"attempt": {"outcome": "rolled_back", "row": row, "failure": error}}

    @result_instance("attempt", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Reclaim a rolled-back request and record its failure only if the attempt is unchanged")
    async def recovery_aspect(
        self, params: DeployParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box
        attempt = cast(dict[str, Any], state["attempt"])
        if attempt["outcome"] != "rolled_back":
            return {"attempt": attempt}
        error = cast(Exception, attempt["failure"])
        cause = error.__cause__ if isinstance(error, HandleError) and error.__cause__ is not None else error
        reason = str(error) if isinstance(error, FrontendNotBuiltError) else f"{type(cause).__name__}: {cause}"
        row = attempt["row"]
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        async with store.transaction():
            await store.deployment_guard(organization=params.organization_id)
            if not await store.try_claim(f"install:{params.row_id}"):
                return {"attempt": {"outcome": "busy"}}
            pending = await store.row(params.organization_id, params.row_id)
            if pending is None or (pending["state"], pending["version_id"], pending.get("updated_at")) != (
                row["state"],
                row["version_id"],
                row.get("updated_at"),
            ):
                return {"attempt": {"outcome": "gone"}}
            await store.fail_installation(params.organization_id, params.row_id, reason[:500], type(self).__name__)
        return {"attempt": {"outcome": "failed", "row": row, "reason": reason[:500]}}

    @summary_aspect("Report only the outcome that survived the transaction")
    @emits(VersionDeployedEvent, DeploySkippedEvent, PluginInstalledEvent, DeployFailedEvent)
    async def deploy_summary(
        self, params: DeployParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> DeployResult:
        _ = connections
        attempt = cast(dict[str, Any], state["attempt"])
        outcome = attempt["outcome"]
        if outcome in ("busy", "gone"):
            return DeployResult(state=outcome)
        row = attempt["row"]
        if outcome == "failed":
            await box.critical(
                Channel.business,
                "Deploying {%var.passport_id} {%var.version} for {%var.organization_id} failed: {%var.reason}",
                DeployFailedEvent(
                    organization_id=params.organization_id,
                    passport_id=row["passport_id"],
                    version=row["version"],
                    reason=attempt["reason"],
                ),
            )
            return DeployResult(state="failed")
        schema_name = attempt["schema"]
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
