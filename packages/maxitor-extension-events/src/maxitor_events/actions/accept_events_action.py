"""Commit the first decision for an event and its entire delivery set together."""

import json
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from maxitor.core.extension_api.events import IntakeParams, IntakeResult
from maxitor_events.actions.allocate_event_positions_action import (
    AllocateEventPositionsAction,
    AllocateEventPositionsParams,
)
from maxitor_events.actions.route_event_action import RouteEventAction
from maxitor_events.datamodel.events.event_delivery import EventDeliveryCoreEntity
from maxitor_events.datamodel.events.event_refusal import EventRefusalCoreEntity
from maxitor_events.datamodel.events.event_submission import EventSubmissionCoreEntity
from maxitor_events.events_domain import EventsDomain
from maxitor_events.projection import RoutesResult
from maxitor_events.storage.events_storage import EventsStorage
from maxitor_plugin_sdk.events.journal_event import JournalEvent
from maxitor_plugin_sdk.events.projection import canonical
from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent

from aoa.action_machine.domain import AssociationOne
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Commit one event with all authorized copies or its content-free refusal", domain=EventsDomain)
@check_roles(GuestRole)
@depends(RouteEventAction, mode=UseCase.extend, description="Choose the projections for a verified submission")
@depends(AllocateEventPositionsAction, mode=UseCase.extend, description="Reserve all positions with the locked acceptance")
@connection(EventsStorage, key="events", description="Private decisions and queues")
class AcceptEventsAction(BaseAction[IntakeParams, IntakeResult]):
    @result_instance("routes", RoutesResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve projections for a verified record only")
    async def destinations_aspect(
        self,
        params: IntakeParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
    ) -> dict[str, RoutesResult]:
        _ = state, connections
        if (params.record is None) == (params.reason is None):
            raise ValueError("A submission requires either a record or a refusal")
        if params.reason is not None:
            return {"routes": RoutesResult(destinations=(), reason=params.reason)}
        return {"routes": await box.run(RouteEventAction, params)}

    @summary_aspect("Serialize this identity and commit every selected queue position together")
    async def acknowledge_summary(
        self,
        params: IntakeParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
    ) -> IntakeResult:
        store = cast(EventsStorage, connections["events"])
        routes = cast(RoutesResult, state["routes"])
        async with store.durable():
            saved = await store.lock_submission(params.id)
            if saved:
                if saved.writer_key != params.writer or saved.writer_release != params.release:
                    return IntakeResult(id=params.id, reason="identity_conflict")
                if saved.record is None:
                    return IntakeResult(id=params.id, reason=saved.reason)
                if saved.record != params.record:
                    raise ValueError("staged event must be recovered first")
                # The previous release already confirmed this fact. An ended source period can
                # remove all of its destinations, but cannot change that historical decision.
                if routes.reason == "writer_disabled":
                    routes = RoutesResult(destinations=())
            now = datetime.now(UTC)
            decision = EventSubmissionCoreEntity.partial(
                id=params.id,
                writer_key=params.writer,
                writer_release=params.release,
                reason=routes.reason,
                created_at=now,
            )
            if routes.reason:
                await store.decide(decision)
                await store.refuse(
                    EventRefusalCoreEntity.partial(
                        id=uuid4(),
                        writer_key=params.writer,
                        event_id=params.id,
                        reason=AssociationOne(id=routes.reason),
                        created_at=now,
                    )
                )
                return IntakeResult(id=params.id, reason=routes.reason)
            acceptance = await store.accept(decision)
            record = json.loads(cast(str, params.record))
            organization = UUID(record["organization_id"])
            allocation = await box.run(
                AllocateEventPositionsAction,
                AllocateEventPositionsParams(
                    organization=organization,
                    subscribers=tuple(destination.subscriber for destination in routes.destinations),
                    created_at=now,
                ),
                connections={"events": store},
            )
            deliveries = []
            for destination, head in zip(routes.destinations, allocation.heads, strict=True):
                queue = head.event_queue.entity
                if queue is None:
                    raise ValueError("incomplete queue allocation")
                body = {key: record[key] for key in ("id", "event", "channel", "level", "written_at")}
                body.update(
                    writer=params.writer, position=queue.next_position - 1, acknowledged_mark=head.acknowledged_mark
                )
                body.update(json.loads(destination.content))
                if destination.kind == "journal":
                    body = JournalEvent.model_validate(body).model_dump(mode="json", exclude_none=True)
                if destination.kind == "any":
                    ReceivedAnyEvent.model_validate(body)
                deliveries.append(
                    EventDeliveryCoreEntity.partial(
                        id=uuid4(),
                        accepted_day=now.date(),
                        event_acceptance=AssociationOne(id=acceptance.id, entity=acceptance),
                        event_queue=AssociationOne(id=queue.id, entity=queue),
                        position=queue.next_position - 1,
                        enabled_since=destination.since,
                        writer_release=params.release,
                        event_name=record["event"],
                        channel=AssociationOne(id=record["channel"]),
                        level=AssociationOne(id=record["level"]),
                        written_at=datetime.fromisoformat(record["written_at"]),
                        receiver=destination.receiver,
                        envelope_kind=destination.kind,
                        body=canonical(body).decode(),
                        grant_generation=destination.generation,
                        optional_period_id=destination.optional_period_id,
                        attempts=0,
                        next_attempt_at=now,
                        created_at=now,
                    )
                )
            await store.enqueue(deliveries)
        return IntakeResult(id=params.id, reason=None)
