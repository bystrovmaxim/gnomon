"""Resolve each event against the current organization rather than a cached subscriber list."""

from typing import cast
from uuid import UUID

from maxitor.core.extension_api.events import EnabledParams, EnabledResult, Routing, VersionParams
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.roles import EventWriterRole
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class RoutingParams(BaseParams):
    organization: UUID = Field(description="Verified organization")
    writer: str = Field(description="Authenticated source")
    release: str = Field(description="Exact source release")
    event: str = Field(description="Named event")
    channel: str = Field(description="Recorded channel")
    level: str = Field(description="Recorded severity")


class RoutingResult(BaseResult):
    routing: Routing = Field(description="One authorized snapshot for one decision")


@meta(description="Read the private event registry for one guarded event", domain=PluginsDomain)
@check_roles(EventWriterRole)
@connection(EventIntakeController, key=INTAKE, description="The active events binding")
class ReadRoutingAction(BaseAction[RoutingParams, RoutingResult]):
    @result_instance("enabled", EnabledResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve the source, ordinary candidates and independent journal grant")
    async def candidates_aspect(
        self, params: RoutingParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, EnabledResult]:
        _ = state, box
        socket = cast(EventIntakeController, connections[INTAKE]).reads
        if socket is None or socket.enabled_plugins is None:
            raise ValueError("no eligibility read")
        return {
            "enabled": await socket.enabled_plugins(
                EnabledParams(organization=params.organization, writer=params.writer)
            )
        }

    @summary_aspect("Bind source evidence and direct subscription rules to these exact releases")
    async def versions_summary(
        self, params: RoutingParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> RoutingResult:
        _ = box
        socket = cast(EventIntakeController, connections[INTAKE]).reads
        if socket is None or socket.version_events is None:
            raise ValueError("no declaration read")
        enabled = cast(EnabledResult, state["enabled"])
        request = VersionParams(
            owner=params.writer,
            writer=params.writer,
            release=params.release,
            event=params.event,
            channel=params.channel,
            level=params.level,
        )
        source = await socket.version_events(request)
        releases = []
        if source.offered:
            for item in enabled.candidates:
                receiver = await socket.version_events(
                    request.model_copy(update={"owner": item.key, "release": item.release})
                )
                if item.coverage:
                    allowed = {ordinal for match in item.coverage for ordinal in match.ordinals}
                    if set(receiver.ordinals) != allowed or len(receiver.rules) != len(allowed):
                        raise ValueError("optional contract changed during the guarded read")
                releases.append(receiver)
        return RoutingResult(routing=Routing(enabled=enabled, source=source, releases=tuple(releases)))
