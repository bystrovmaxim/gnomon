"""Handle a named core event on the worker route of Notes."""

from typing import Self, cast
from uuid import UUID

from maxitor_plugin_sdk.events.handled_events import RECEIPTS, ClaimEventAction, ClaimEventParams
from maxitor_plugin_sdk.events.received_event import ReceivedEvent
from maxitor_plugin_sdk.events.received_result import ReceivedResult
from maxitor_plugin_sdk.events.receiver_access import event_receiver
from pydantic import model_validator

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
from maxitor_notes.invitation_fields import InvitationFields
from maxitor_notes.notes_domain import NotesDomain
from maxitor_notes.passport import INVITATION_RECEIVER
from maxitor_notes.storage.notes_storage import NOTES_CONNECTION_KEY, NotesStorage


class InvitationAcceptedParams(ReceivedEvent[InvitationFields], BaseParams):
    @model_validator(mode="after")
    def subscribed(self) -> Self:
        if (self.writer, self.event, self.channel, self.level) != (
            "core",
            "InvitationAcceptedEvent",
            "business",
            "info",
        ):
            raise ValueError("Unexpected event for this subscription")
        return self


@meta(description="Count each accepted invitation once", domain=NotesDomain)
@event_receiver
@connection(NotesStorage, key=NOTES_CONNECTION_KEY, description="Notes counters and receipts")
@depends(ClaimEventAction, mode=UseCase.include, description="Claim the original delivery in the counter transaction")
class InvitationAcceptedAction(BaseAction[InvitationAcceptedParams, ReceivedResult]):
    @summary_aspect("Commit the count and the delivery receipt together for this organization")
    @context_requires("user.organization_id", "user.receiver")
    async def invitation_summary(
        self,
        params: InvitationAcceptedParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
        ctx: ContextView,
    ) -> ReceivedResult:
        _ = state
        if ctx.get("user.receiver") != INVITATION_RECEIVER or params.fields.organization_id != ctx.get(
            "user.organization_id"
        ):
            raise AccessDenied(FORBIDDEN_OBJECT)
        organization = UUID(params.fields.organization_id)
        storage = cast(NotesStorage, connections[NOTES_CONNECTION_KEY])
        async with storage.write_transaction():
            claim = await box.run(ClaimEventAction, ClaimEventParams(
                organization_id=organization, event=params,
            ), {RECEIPTS: storage})
            if claim.apply:
                await storage.count_invitation(organization)
        return ReceivedResult(id=params.id, received=True)
