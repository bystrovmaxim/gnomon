"""A private worker route for the reviewed organization projection."""

from typing import cast
from uuid import UUID

from maxitor_plugin_sdk.events.handled_events import RECEIPTS, ClaimEventAction, ClaimEventParams
from maxitor_plugin_sdk.events.journal_event import JournalEvent
from maxitor_plugin_sdk.events.journal_policy import PATH
from maxitor_plugin_sdk.events.received_result import ReceivedResult
from maxitor_plugin_sdk.events.receiver_access import event_receiver

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_event_log.entities.event_log_entry import EventLogEntryCoreEntity
from maxitor_event_log.event_log_domain import EventLogDomain
from maxitor_event_log.storage.event_log_storage import JOURNAL, EventLogStorage


class OrganizationEventParams(JournalEvent, BaseParams):
    """Only the SDK's closed journal projection is accepted."""


@meta(description="Record a reviewed organization event once", domain=EventLogDomain)
@event_receiver
@connection(EventLogStorage, key=JOURNAL, description="Journal results and receipts")
@depends(ClaimEventAction, mode=UseCase.include, description="Claim the original delivery in the journal transaction")
class OrganizationEventAction(BaseAction[OrganizationEventParams, ReceivedResult]):
    @summary_aspect("Save the first delivery and acknowledge only after commit")
    @context_requires("user.organization_id", "user.receiver")
    async def event_summary(
        self,
        params: OrganizationEventParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
        ctx: ContextView,
    ) -> ReceivedResult:
        _ = state
        if ctx.get("user.receiver") != PATH:
            raise AccessDenied(FORBIDDEN_OBJECT)
        organization = UUID(str(ctx.get("user.organization_id")))
        storage = cast(EventLogStorage, connections[JOURNAL])
        entry = EventLogEntryCoreEntity.partial(
            organization_id=organization,
            id=params.id,
            queue_position=params.position,
            written_at=params.written_at,
            writer_key=params.writer,
            event_name=params.event,
            channel_code=params.channel,
            level_code=params.level,
            fields=params.fields,
        )
        async with storage.write_transaction():
            claim = await box.run(ClaimEventAction, ClaimEventParams(
                organization_id=organization, event=params,
            ), {RECEIPTS: storage})
            if claim.apply:
                await storage.record(entry, type(self).__name__)
        return ReceivedResult(id=params.id, received=True)
