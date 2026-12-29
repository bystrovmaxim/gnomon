"""Read a complete remaining total for a single installation on the installer's read-only snapshot."""

from typing import Any, cast
from uuid import UUID, uuid4

from maxitor.core.plugins.actions.inspect_removal_scope_action import (
    InspectRemovalScopeAction,
    InspectRemovalScopeParams,
    InspectRemovalScopeResult,
)
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class ReadRemovalProgressParams(BaseParams):
    organization: UUID = Field(description="Organization whose visible installations were requested")
    installation: UUID = Field(description="Exact installation with an accepted removal")


class ReadRemovalProgressResult(BaseResult):
    organization: UUID = Field(description="Organization owning the observation")
    installation: UUID = Field(description="Requested stable installation identity")
    available: bool = Field(default=False, description="A single snapshot covered the entire accepted scope")
    remaining_records: int | None = Field(default=None, ge=0, description="Exact physical records left, if available")
    resumed: bool = Field(default=False, description="Verified installation history contains a worker takeover")


@meta(description="Count the remaining records of one verified removal", domain=PluginsDomain)
@check_roles(InstallerRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Read-only registry and physical inventory snapshot")
@connection(WheelStorage, key=WHEELS_CONNECTION_KEY, description="Immutable declarations for every accepted release")
@depends(InspectRemovalScopeAction, mode=UseCase.extend, description="Reconstruct all accepted releases before counting")
class ReadRemovalProgressAction(BaseAction[ReadRemovalProgressParams, ReadRemovalProgressResult]):
    @result_instance("release", UUID, required=False)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve the exact removing installation without following a replacement")
    async def selection_aspect(self, params: ReadRemovalProgressParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        row = await store.removal_installation(params.organization, params.installation)
        if (row is None or row.state.current_state != "removing" or row.id != str(params.installation)
                or row.organization_id != str(params.organization)):
            return {"release": None}
        return {"release": UUID(row.plugin_version_id)}

    @result_instance("scope", InspectRemovalScopeResult, required=False)  # type: ignore[untyped-decorator]
    @regular_aspect("Match the accepted membership and every organization-leading table key")
    async def scope_aspect(self, params: ReadRemovalProgressParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        release = cast(UUID | None, state["release"])
        if not release:
            return {"scope": None}
        request = InspectRemovalScopeParams(
            organization=params.organization, installation=params.installation, release=release,
            operation_id=uuid4(), accepted=True,
        )
        scope = await box.run(InspectRemovalScopeAction, request, connections)
        if (not scope.verified or scope.operation_id != request.operation_id
                or release not in {item.release for item in scope.releases}):
            return {"scope": None}
        tables = {(table.namespace, table.id) for table in scope.tables}
        if len(tables) != len(scope.tables) or any(
            not table.namespace or table.primary_key[:1] != ("organization_id",) for table in scope.tables
        ):
            return {"scope": None}
        return {"scope": scope}

    @summary_aspect("Report a full count, including zero, without authorizing completion")
    async def count_summary(self, params: ReadRemovalProgressParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReadRemovalProgressResult:
        scope = cast(InspectRemovalScopeResult | None, state["scope"])
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        total = await store.count_removal_rows(params.organization, scope.tables) if scope else None
        if isinstance(total, bool) or not isinstance(total, int) or total < 0:
            total = None
        return ReadRemovalProgressResult(
            organization=params.organization, installation=params.installation, available=total is not None,
            remaining_records=total, resumed=bool(scope and scope.resumed),
        )
