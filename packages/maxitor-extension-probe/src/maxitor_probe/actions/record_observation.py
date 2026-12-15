"""Record one approved version read without copying private settings into the result."""

from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from maxitor_probe.datamodel.probe.observation import Observation
from maxitor_probe.probe_domain import ProbeDomain
from maxitor_probe.storage.observation_storage import ObservationStorage
from pydantic import Field, SecretStr

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class RecordParams(BaseParams):
    version: str = Field(min_length=1, description="Version from the bound core read")


class RecordResult(BaseResult):
    id: UUID = Field(description="Identity of the saved observation")


@meta(description="Record the running core version on connection", domain=ProbeDomain)
@check_roles(GuestRole)
@connection(ObservationStorage, key="history", description="This probe's private history")
class RecordObservationAction(BaseAction[RecordParams, RecordResult]):
    """One insert per entry to the binding."""

    @summary_aspect("Append the observation with the current label")
    @context_requires("env.MAXITOR_PROBE_LABEL", "env.MAXITOR_PROBE_KEY")
    async def record_summary(self, params: RecordParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> RecordResult:
        _ = state, box
        if not isinstance(ctx.get("env.MAXITOR_PROBE_KEY"), SecretStr):
            raise ValueError("Expected a protected probe key")
        observation = Observation(
            id=uuid4(),
            core_version=params.version,
            label=ctx.get("env.MAXITOR_PROBE_LABEL"),
            created_at=datetime.now(UTC),
            updated_at=None,
        )
        await cast(ObservationStorage, connections["history"]).record(observation)
        return RecordResult(id=observation.id)
