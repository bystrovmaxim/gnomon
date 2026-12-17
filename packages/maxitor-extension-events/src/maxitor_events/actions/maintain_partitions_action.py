"""Retire only fully resolved days and prepare the next UTC date."""

from datetime import date, timedelta
from typing import cast

from maxitor_events.events_domain import EventsDomain
from maxitor_events.storage.events_storage import EventsStorage
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class MaintainParams(BaseParams):
    today: date = Field(description="Current UTC calendar day")
    keep_days: int = Field(ge=0, description="Minimum complete UTC days since latest resolution")


class MaintainResult(BaseResult):
    removed: int = Field(description="Old partitions removed")


@meta(description="Maintain daily queue partitions after rechecking resolution times", domain=EventsDomain)
@check_roles(GuestRole)
@connection(EventsStorage, key="events", description="Delivery partitions")
class MaintainPartitionsAction(BaseAction[MaintainParams, MaintainResult]):
    @summary_aspect("Prepare tomorrow and recheck retention under the partition lock")
    async def maintain_summary(
        self, params: MaintainParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> MaintainResult:
        _ = state, box
        storage = cast(EventsStorage, connections["events"])
        async with storage.durable():
            await storage.prepare_day(params.today + timedelta(days=1))
            removed = await storage.cleanup(params.today, params.keep_days)
        return MaintainResult(removed=removed)
