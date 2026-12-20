"""Find the exact installation and its direct reference peers before a restore takes any locks."""

from collections.abc import Callable
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class SelectRestoreParticipantsParams(BaseParams):
    organization: UUID = Field(description="Organization held by the installer")
    installation: UUID = Field(description="Installation selected for restoration")
    selections: tuple[Selection, ...] = Field(description="Enabled and disabled releases under the same deployment guard")


class SelectRestoreParticipantsResult(BaseResult):
    roles: dict[str, tuple[Literal["owner", "consumer"], ...]] = Field(
        description="Reference roles per installation in stable lock order"
    )


@meta(description="Locate direct owners and consumers for one restored installation", domain=PluginsDomain)
@check_roles(InstallerRole)
class SelectRestoreParticipantsAction(BaseAction[SelectRestoreParticipantsParams, SelectRestoreParticipantsResult]):
    @cast(Callable[[Any], Any], result_instance("local", Selection, required=True))
    @regular_aspect("Require one authoritative installation and a single organization")
    async def selection_aspect(
        self, params: SelectRestoreParticipantsParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Selection]:
        _ = state, box, connections
        indexed = {s.installation: s for s in params.selections}
        if len(indexed) != len(params.selections) or any(s.organization != str(params.organization) for s in params.selections):
            raise ValueError("ambiguous reference selection")
        local = indexed.get(str(params.installation))
        if not local or not local.references.version:
            raise ValueError("missing reference selection")
        return {"local": local}

    @summary_aspect("Include both directions of direct uses, even when a selected peer is disabled")
    async def participants_summary(
        self, params: SelectRestoreParticipantsParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> SelectRestoreParticipantsResult:
        _ = box, connections
        local = cast(Selection, state["local"])
        owners = {use.owner for use in local.references.uses}
        roles = {}
        for peer in params.selections:
            if not peer.references.version:
                continue
            if peer.installation != local.installation and peer.passport_id not in owners and not any(
                use.owner == local.passport_id for use in peer.references.uses
            ):
                continue
            kinds: tuple[Literal["owner", "consumer"], ...] = ()
            if peer.references.targets:
                kinds += ("owner",)
            if peer.references.uses:
                kinds += ("consumer",)
            roles[peer.installation] = kinds
        return SelectRestoreParticipantsResult(roles=dict(sorted(roles.items())))
