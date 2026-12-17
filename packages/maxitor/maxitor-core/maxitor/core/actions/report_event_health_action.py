"""Accept process telemetry without accepting a client-supplied process identity."""

from typing import cast

from maxitor.core.extension_api.health_params import HealthParams
from maxitor.core.extension_api.writer_report_params import WriterReportParams
from maxitor.core.extension_api.writer_report_result import WriterReportResult
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.administrator import plugins
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.roles import EventWriterRole

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Receive one authenticated process observation", domain=PluginsDomain)
@check_roles(EventWriterRole)
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Current organization and verified releases")
@connection(EventIntakeController, key=INTAKE, description="Selected events extension")
class ReportEventHealthAction(BaseAction[HealthParams, WriterReportResult]):
    @result_instance("report", WriterReportParams, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Derive both writer and process from the current service credential")
    @context_requires(Ctx.User.user_id, "user.release", "user.process", "user.credential_tag")
    async def identity_aspect(
        self, params: HealthParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> dict[str, WriterReportParams]:
        _ = state, box
        intake = cast(EventIntakeController, connections[INTAKE])
        writer, release = str(ctx.get(Ctx.User.user_id)), str(ctx.get("user.release"))
        process = str(ctx.get("user.process"))
        await intake.require_writer(plugins(connections), writer, release, process, str(ctx.get("user.credential_tag")))
        return {
            "report": WriterReportParams(
                writer=writer, process=release if process == "plugin" else process, **params.model_dump()
            )
        }

    @summary_aspect("Commit process signals outside the delivery path")
    async def record_summary(
        self, params: HealthParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> WriterReportResult:
        _ = params, box
        return await cast(EventIntakeController, connections[INTAKE]).report(cast(WriterReportParams, state["report"]))
