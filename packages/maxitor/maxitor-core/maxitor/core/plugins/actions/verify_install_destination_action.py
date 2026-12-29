"""Verify an empty destination on the installer's locked deployment before opening a new installation."""

from typing import cast
from uuid import UUID

from maxitor.core.plugins.actions.plan_removal_batches_action import PlanRemovalBatchesAction, PlanRemovalBatchesParams
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.deploy_storage import CoreKey
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor_plugin_sdk.plugin_schema import PluginSchema
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class VerifyInstallDestinationParams(BaseParams):
    release: UUID = Field(description="Exact deployment held under the version lock")
    expected_namespace: str | None = Field(description="Schema implied by the reviewed wheel, absent for external storage")
    namespace: str | None = Field(description="Registered schema for this deployment")
    login: str | None = Field(description="Registered deployment login")
    declaration: PluginSchema = Field(description="Reviewed schema including receipts and SDK roles")
    external: tuple[CoreKey, ...] = Field(description="Declared foreign keys to core tables")


class VerifyInstallDestinationResult(BaseResult):
    tables: tuple[str, ...] = Field(description="All verified organization-scoped tables to probe before activation")


@meta(description="Check a deployed version before reusing it for an installation", domain=PluginsDomain)
@check_roles(InstallerRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Read the locked destination on the caller's session")
@depends(PlanRemovalBatchesAction, mode=UseCase.include, description="Verify every scoped table against deployment DDL")
class VerifyInstallDestinationAction(BaseAction[VerifyInstallDestinationParams, VerifyInstallDestinationResult]):
    """Shared SDK dictionaries and other organizations may already have rows."""

    @summary_aspect("Match the registered destination and its complete table layout to the reviewed deployment")
    async def verify_summary(
        self, params: VerifyInstallDestinationParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> VerifyInstallDestinationResult:
        _ = state
        namespace = params.expected_namespace
        login = f"plg_{namespace}" if namespace else None
        if (params.namespace, params.login) != (namespace, login):
            raise ValueError("unexpected deployment binding")
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        layout = await store.removal_layout(params.release) if namespace else ()
        required = sorted(
            (key.table, f"{','.join(key.columns)}->{key.target}:{','.join(key.references)}") for key in params.external
        )
        observed = sorted((table.id, key) for table in layout for key in table.core_keys)
        plan = await box.run(PlanRemovalBatchesAction, PlanRemovalBatchesParams(
            release=params.release, namespace=namespace or "", login=login or "", declaration=params.declaration, layout=layout,
        ), {})
        if required != observed or not plan.valid:
            raise ValueError("could not verify installation storage")
        return VerifyInstallDestinationResult(tables=plan.tables)
