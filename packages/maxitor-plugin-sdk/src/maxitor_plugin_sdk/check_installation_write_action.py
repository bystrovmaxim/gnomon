"""Authorize a local change after waiting for the organization's writer lock."""

from typing import cast
from uuid import UUID

from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.events.events_role import EventsRole
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from maxitor_plugin_sdk.installation_write_storage import WRITE, InstallationWriteStorageWrapper
from maxitor_plugin_sdk.installation_writes_domain import InstallationWritesDomain
from maxitor_plugin_sdk.roles import AdministratorRole, MemberRole, ServiceRole


class CheckInstallationWriteParams(BaseParams):
    organization_id: UUID = Field(description="Organization owning the intended change")
    installation_id: UUID | None = Field(default=None, description="Local installation from a reference admission gate")


class CheckInstallationWriteResult(BaseResult):
    installation_id: UUID = Field(description="Verified installation under the transaction lock")


@meta(description="Check the original credential against the locked organization installation", domain=InstallationWritesDomain)
@check_roles(MemberRole, AdministratorRole, ServiceRole, EventsRole)
@connection(InstallationWriteStorageWrapper, key=WRITE, description="The caller's managed write transaction")
class CheckInstallationWriteAction(BaseAction[CheckInstallationWriteParams, CheckInstallationWriteResult]):
    @result_instance("authority", InstallationAuthority, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Require the original signed recipient for this organization and reference gate")
    @context_requires("user.installation")
    async def recipient_aspect(
        self, params: CheckInstallationWriteParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> dict[str, InstallationAuthority]:
        authority = ctx.get("user.installation")
        if (
            not isinstance(authority, InstallationAuthority) or params.organization_id != authority.organization_id
            or (params.installation_id is not None and params.installation_id != authority.installation_id)
        ):
            raise AccessDenied(FORBIDDEN_OBJECT)
        return {"authority": authority}

    @summary_aspect("Wait for the organization lock and require one matching enabled release in the new snapshot")
    async def selection_summary(
        self, params: CheckInstallationWriteParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> CheckInstallationWriteResult:
        authority = cast(InstallationAuthority, state["authority"])
        store = cast(InstallationWriteStorageWrapper, connections[WRITE])
        rows = await store.lock_write_selection(params.organization_id)
        if len(rows) != 1 or rows[0].state != "enabled":
            raise AccessDenied(FORBIDDEN_OBJECT)
        current = rows[0]
        if (
            current.organization_id != authority.organization_id
            or current.id != authority.installation_id
            or current.release_id != authority.release
            or current.enabled_since != authority.enabled_since
        ):
            raise AccessDenied(FORBIDDEN_OBJECT)
        return CheckInstallationWriteResult(installation_id=authority.installation_id)
