"""Commit the receipt and effect together on the subscriber connection."""

from collections.abc import Awaitable, Callable
from typing import cast
from uuid import UUID

from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.check_installation_write_action import (
    CheckInstallationWriteAction,
    CheckInstallationWriteParams,
)
from maxitor_plugin_sdk.events.delivery import Delivery
from maxitor_plugin_sdk.events.events_role import EventsRole
from maxitor_plugin_sdk.events.handled_event_core_entity import HandledEventCoreEntity
from maxitor_plugin_sdk.events.handled_events_storage import HandledEventsStorageWrapper
from maxitor_plugin_sdk.events.receipt_transaction import ReceiptTransaction
from maxitor_plugin_sdk.events.receipts_domain import ReceiptsDomain
from maxitor_plugin_sdk.events.received_result import ReceivedResult
from maxitor_plugin_sdk.installation_write_storage import WRITE

RECEIPTS = "event_receipts"


class ClaimEventParams(BaseParams):
    organization_id: UUID = Field(description="Organization of the verified receiving route")
    event: Delivery = Field(description="Verified position and acknowledged mark")


class ClaimEventResult(BaseResult):
    apply: bool = Field(description="This transaction must write the effect before committing")


@meta(description="Claim a managed event on the receiving plugin's write transaction", domain=ReceiptsDomain)
@check_roles(EventsRole)
@connection(HandledEventsStorageWrapper, key=RECEIPTS, description="Receiver's active business transaction")
@depends(CheckInstallationWriteAction, mode=UseCase.include, description="Reject stale delivery before the first receipt write")
class ClaimEventAction(BaseAction[ClaimEventParams, ClaimEventResult]):
    @result_instance("saved", int, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Revalidate the original recipient before creating or moving its receipt mark")
    async def mark_aspect(
        self, params: ClaimEventParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, int]:
        store = cast(HandledEventsStorageWrapper, connections[RECEIPTS])
        await box.run(CheckInstallationWriteAction, CheckInstallationWriteParams(
            organization_id=params.organization_id,
        ), {WRITE: store})
        mark = await store.lock_mark(params.organization_id)
        saved = max(params.event.acknowledged_mark, mark.saved_mark)
        if saved > mark.saved_mark:
            await store.advance(mark.model_copy(update={"saved_mark": saved}))
        return {"saved": saved}

    @summary_aspect("Record only an unseen, unambiguous position above the durable duplicate boundary")
    async def claim_summary(
        self, params: ClaimEventParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> ClaimEventResult:
        event = params.event
        store = cast(HandledEventsStorageWrapper, connections[RECEIPTS])
        if event.position < cast(int, state["saved"]):
            return ClaimEventResult(apply=False)
        receipts = await store.receipts(params.organization_id, event.id, event.position)
        if any(row.id != event.id or row.queue_position != event.position for row in receipts):
            raise ValueError("conflicting delivery receipt")
        if not receipts:
            await store.claim(HandledEventCoreEntity.partial(
                id=event.id, organization_id=params.organization_id, queue_position=event.position,
            ))
        return ClaimEventResult(apply=not receipts)


async def receive(
    storage: ReceiptTransaction,
    organization: UUID,
    event: Delivery,
    effect: Callable[[], Awaitable[None]],
) -> ReceivedResult:
    """Legacy receiver API, for releases without managed installation admission."""
    event = type(event).model_validate(event.model_dump())
    await storage.begin()
    try:
        mark = await storage.lock_mark(organization)
        saved = max(event.acknowledged_mark, mark.saved_mark)
        if saved > mark.saved_mark:
            await storage.advance(mark.model_copy(update={"saved_mark": saved}))
        if event.position >= saved:
            receipts = await storage.receipts(organization, event.id, event.position)
            if any(row.id != event.id or row.queue_position != event.position for row in receipts):
                raise ValueError("conflicting delivery receipt")
            if not receipts:
                await storage.claim(
                    HandledEventCoreEntity.partial(
                        id=event.id, organization_id=organization, queue_position=event.position
                    )
                )
                await effect()
        await storage.commit()
    except BaseException:
        await storage.rollback()
        raise
    return ReceivedResult(id=event.id, received=True)
