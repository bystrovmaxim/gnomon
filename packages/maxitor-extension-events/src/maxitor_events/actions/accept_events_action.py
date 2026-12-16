"""Acknowledge a verified submission only once PostgreSQL has committed it."""

from datetime import UTC, datetime
from typing import cast

from maxitor.core.extension_api.events import IntakeParams, IntakeResult
from maxitor_events.datamodel.events.event_submission import EventSubmissionCoreEntity
from maxitor_events.events_domain import EventsDomain
from maxitor_events.storage.events_storage import EventsStorage

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Commit one event or its content-free refusal", domain=EventsDomain)
@check_roles(GuestRole)
@connection(EventsStorage, key="events", description="The extension's private intake queue")
class AcceptEventsAction(BaseAction[IntakeParams, IntakeResult]):
    """Only the approved binding can supply the private connection."""

    @result_instance("receipt", EventSubmissionCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Record the first durable decision for this event id")
    async def persist_aspect(
        self, params: IntakeParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, EventSubmissionCoreEntity]:
        _ = state, box
        if (params.record is None) == (params.reason is None):
            raise ValueError("A submission requires either a record or a refusal")
        event = EventSubmissionCoreEntity.partial(
            id=params.id, writer_key=params.writer, writer_release=params.release,
            record=params.record, reason=params.reason, created_at=datetime.now(UTC), updated_at=None,
        )
        storage = cast(EventsStorage, connections["events"])
        return {"receipt": await storage.submit(event)}

    @summary_aspect("Acknowledge the saved result only to its original writer release")
    async def acknowledge_summary(
        self, params: IntakeParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> IntakeResult:
        _ = box, connections
        receipt = cast(EventSubmissionCoreEntity, state["receipt"])
        if receipt.writer_key != params.writer or receipt.writer_release != params.release:
            return IntakeResult(id=params.id, reason="identity_conflict")
        return IntakeResult(id=receipt.id, reason=receipt.reason)
