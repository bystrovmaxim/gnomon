"""The host supplies the administrator identity after its own authorization checks."""

from datetime import UTC, datetime
from importlib.metadata import version
from typing import cast
from uuid import UUID, uuid4

from maxitor.core.extension_api.delivery import SkipParams, SkipResult
from maxitor_events.actions.allocate_event_positions_action import (
    AllocateEventPositionsAction,
    AllocateEventPositionsParams,
)
from maxitor_events.datamodel.events.event_delivery import EventDeliveryCoreEntity
from maxitor_events.datamodel.events.event_skip import EventSkipCoreEntity
from maxitor_events.datamodel.events.event_submission import EventSubmissionCoreEntity
from maxitor_events.event_delivery_skipped_event import EventDeliverySkippedEvent
from maxitor_events.events_domain import EventsDomain
from maxitor_events.storage.events_storage import EventsStorage
from maxitor_plugin_sdk.events.identity import identity
from maxitor_plugin_sdk.events.journal_event import JournalEvent
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID, PATH

from aoa.action_machine.domain import AssociationOne
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.emits import emits
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging import Channel
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Resolve the displayed failing head once on the administrator's decision", domain=EventsDomain)
@check_roles(GuestRole)
@depends(AllocateEventPositionsAction, mode=UseCase.extend, description="Reserve the journal position with the skip")
@connection(EventsStorage, key="events", description="Private queue and permanent skip decisions")
class SkipEventAction(BaseAction[SkipParams, SkipResult]):
    @result_instance("decision", SkipResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("created", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check the exact failed position and commit its compliance evidence with head advancement")
    async def decision_aspect(self, params: SkipParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, object]:
        _ = state
        store = cast(EventsStorage, connections["events"])
        refused = {"decision": SkipResult(skipped=False), "created": False}
        async with store.durable():
            queue = await store.find_queue(params.organization, params.subscriber)
            if queue is None:
                return refused
            head = await store.lock_head(queue)
            previous = await store.skipped(queue.id, params.position)
            if (
                params.allow_repeat
                and previous
                and previous.event_id == params.event_id
                and previous.actor_id == params.actor
            ):
                return {"decision": SkipResult(skipped=True, fact_id=previous.id), "created": False}
            if params.repeat_only or not head or head.acknowledged_mark != params.position:
                return refused
            rows = await store.unresolved(queue, params.position)
            if (
                not rows
                or rows[0].event_acceptance.id != params.event_id
                or rows[0].last_failed_delivery_at is None
                or rows[0].optional_period_id != params.expected_period
            ):
                return refused
            now = datetime.now(UTC)
            fact = EventSkipCoreEntity.partial(
                id=UUID(identity()[0]),
                event_queue=AssociationOne(id=queue.id),
                position=params.position,
                event_id=params.event_id,
                actor_id=params.actor,
                created_at=now,
            )
            await store.save_skip(fact)
            await store.finish(rows[0], now, "skipped")
            await store.advance(head, now)
            journal = params.journal
            if (
                journal
                and journal.key == JOURNAL_ID
                and journal.generation
                and journal.granted
                and max(journal.since, journal.granted) <= now
            ):
                release = version("maxitor")
                acceptance = await store.accept(
                    EventSubmissionCoreEntity.partial(
                        id=fact.id, writer_key="core", writer_release=release, reason=None, created_at=now
                    )
                )
                allocation = await box.run(
                    AllocateEventPositionsAction,
                    AllocateEventPositionsParams(
                        organization=params.organization, subscribers=(JOURNAL_ID,), created_at=now
                    ),
                    connections={"events": store},
                )
                (cursor,) = allocation.heads
                log = cursor.event_queue.entity
                if log is None:
                    raise ValueError("incomplete queue allocation")
                summary = JournalEvent(
                    id=fact.id,
                    writer="core",
                    event=EventDeliverySkippedEvent.__name__,
                    channel="compliance",
                    level="info",
                    position=log.next_position - 1,
                    acknowledged_mark=cursor.acknowledged_mark,
                    written_at=now,
                )
                await store.enqueue(
                    [
                        EventDeliveryCoreEntity.partial(
                            id=uuid4(),
                            accepted_day=now.date(),
                            event_acceptance=AssociationOne(id=fact.id, entity=acceptance),
                            event_queue=AssociationOne(id=log.id, entity=log),
                            position=summary.position,
                            enabled_since=journal.since,
                            writer_release=release,
                            event_name=summary.event,
                            channel=AssociationOne(id=summary.channel),
                            level=AssociationOne(id=summary.level),
                            written_at=now,
                            receiver=PATH,
                            envelope_kind="journal",
                            body=summary.model_dump_json(exclude_none=True),
                            grant_generation=journal.generation,
                            optional_period_id=None,
                            attempts=0,
                            next_attempt_at=now,
                            created_at=now,
                        )
                    ]
                )
        return {"decision": SkipResult(skipped=True, fact_id=fact.id), "created": True}

    @summary_aspect("Publish only the identity of the committed compliance fact")
    @emits(EventDeliverySkippedEvent)
    async def report_summary(self, params: SkipParams, state: BaseState, box: ToolsBox, connections: Connections) -> SkipResult:
        _ = connections
        result = cast(SkipResult, state["decision"])
        if state["created"] and result.fact_id:
            await box.info(
                Channel.compliance,
                "Administrator skipped delivery {%var.fact_id}",
                EventDeliverySkippedEvent(
                    fact_id=result.fact_id,
                    organization_id=params.organization,
                    actor_id=params.actor,
                    subscriber=params.subscriber,
                    position=params.position,
                    event_id=params.event_id,
                ),
            )
        return result
