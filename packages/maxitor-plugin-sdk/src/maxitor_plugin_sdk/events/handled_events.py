"""Commit the receipt and effect together on the subscriber connection."""

from collections.abc import Awaitable, Callable
from uuid import UUID

from maxitor_plugin_sdk.events.delivery import Delivery
from maxitor_plugin_sdk.events.handled_event_core_entity import HandledEventCoreEntity
from maxitor_plugin_sdk.events.handled_events_storage import HandledEventsStorage
from maxitor_plugin_sdk.events.received_result import ReceivedResult


async def receive(
    storage: HandledEventsStorage,
    organization: UUID,
    event: Delivery,
    effect: Callable[[], Awaitable[None]],
) -> ReceivedResult:
    """Run after receiver authorization. The effect must use storage and leave commit to this operation."""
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
