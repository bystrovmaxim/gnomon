"""Reserve queue positions for a verified acceptance or a skip's journal entry."""

from datetime import datetime
from typing import cast
from uuid import UUID, uuid4

from maxitor_events.datamodel.events.event_queue import EventQueueCoreEntity
from maxitor_events.datamodel.events.event_queue_head import EventQueueHeadCoreEntity
from maxitor_events.events_domain import EventsDomain
from maxitor_events.storage.events_storage_wrapper import EventsStorageWrapper
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class AllocateEventPositionsParams(BaseParams):
    organization: UUID = Field(description="Organization shared by the authorized destinations")
    subscribers: tuple[str, ...] = Field(description="Distinct subscribers in append lock order")
    created_at: datetime = Field(description="Time of the owning acceptance decision")


class AllocateEventPositionsResult(BaseResult):
    heads: tuple[EventQueueHeadCoreEntity, ...] = Field(description="Updated queues and marks in destination order")


@meta(description="Reserve each authorized position in the caller's transaction", domain=EventsDomain)
@check_roles(GuestRole)
@connection(EventsStorageWrapper, key="events", description="Queue allocation on the pending decision")
class AllocateEventPositionsAction(BaseAction[AllocateEventPositionsParams, AllocateEventPositionsResult]):
    @summary_aspect("Append once per subscriber and return the corresponding receipt marks")
    async def allocate_summary(self, params: AllocateEventPositionsParams, state: BaseState, box: ToolsBox, connections: Connections) -> AllocateEventPositionsResult:
        _ = state, box
        storage = cast(EventsStorageWrapper, connections["events"])
        heads = await storage.append_positions(
            [
                EventQueueCoreEntity.partial(
                    id=uuid4(), subscriber_key=subscriber, organization_id=params.organization, created_at=params.created_at
                )
                for subscriber in params.subscribers
            ]
        )
        return AllocateEventPositionsResult(heads=tuple(heads))
