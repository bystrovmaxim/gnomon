"""Read delivery progress without selecting a stored envelope or receiver address."""

from datetime import UTC, datetime
from typing import Literal, cast

from maxitor.core.extension_api.inspect_status_params import InspectStatusParams
from maxitor.core.extension_api.inspect_status_result import InspectStatusResult
from maxitor.core.extension_api.queue_status_schema import QueueStatusSchema
from maxitor.core.extension_api.refusal_status_schema import RefusalStatusSchema
from maxitor.core.extension_api.resolution_status_schema import ResolutionStatusSchema
from maxitor.core.extension_api.target_params import TargetParams
from maxitor.core.extension_api.writer_status_schema import WriterStatusSchema
from maxitor_events.events_domain import EventsDomain
from maxitor_events.storage.events_storage import EventsStorage

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Inspect pending positions and process alarms", domain=EventsDomain)
@check_roles(GuestRole)
@connection(EventsStorage, key="events", description="Public counters projected from private queues")
class InspectDeliveryStatusAction(BaseAction[InspectStatusParams, InspectStatusResult]):
    @result_instance("thresholds", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve inclusive thresholds from this deployment")
    @context_requires(
        "env.MAXITOR_EVENTS_QUEUE_ALERT_DEPTH",
        "env.MAXITOR_EVENTS_QUEUE_ALERT_SECONDS",
        "env.MAXITOR_EVENTS_ATTEMPT_ALERT_COUNT",
        "env.MAXITOR_EVENTS_PENDING_ALERT_BYTES",
    )
    async def limits_aspect(self, params: InspectStatusParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, dict[str, int]]:
        _ = params, state, box, connections
        return {
            "thresholds": {
                "depth": int(ctx.get("env.MAXITOR_EVENTS_QUEUE_ALERT_DEPTH")),
                "age": int(ctx.get("env.MAXITOR_EVENTS_QUEUE_ALERT_SECONDS")),
                "attempts": int(ctx.get("env.MAXITOR_EVENTS_ATTEMPT_ALERT_COUNT")),
                "pending_bytes": int(ctx.get("env.MAXITOR_EVENTS_PENDING_ALERT_BYTES")),
                "stale": 45,
            }
        }

    @result_instance("thresholds", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("queues", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Summarize only the authorized organization and omit resolved rows")
    async def queues_aspect(self, params: InspectStatusParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, object]:
        _ = box
        store = cast(EventsStorage, connections["events"])
        now = datetime.now(UTC)
        limits = cast(dict[str, int], state["thresholds"])
        queues = []
        for row in await store.queue_observations(params.organization):
            item = row.head.entity
            if not item or not item.event_queue.entity or not item.event_acceptance.entity:
                raise ValueError("incomplete queue observation")
            queue = item.event_queue.entity
            source = item.event_acceptance.entity
            age = max(0, int((now - item.created_at).total_seconds()))
            counts = {"age": age, "depth": row.depth, "attempts": item.attempts}
            queues.append(
                QueueStatusSchema(
                    organization=queue.organization_id,
                    subscriber=queue.subscriber_key,
                    depth=row.depth,
                    age=age,
                    position=item.position,
                    event_id=item.event_acceptance.id,
                    event=item.event_name,
                    writer=source.writer_key,
                    in_flight=item.attempt_id is not None,
                    can_skip=item.last_failed_delivery_at is not None,
                    head=TargetParams(
                        organization=queue.organization_id,
                        subscriber=queue.subscriber_key,
                        writer=source.writer_key,
                        since=item.enabled_since,
                        grant=item.grant_generation,
                        optional_period_id=item.optional_period_id,
                        event=item.event_name,
                        channel=str(item.channel.id),
                        level=str(item.level.id),
                        kind=cast(Literal["named", "any", "journal"], item.envelope_kind),
                        written_at=item.written_at,
                        receiver=item.receiver,
                        writer_release=item.writer_release,
                    )
                    if params.organization is not None
                    else None,
                    attempts=item.attempts,
                    next_retry=item.next_attempt_at,
                    error=item.last_error_code,
                    alarms=[k for k, value in counts.items() if value >= limits[k]],
                )
            )
        return {"queues": queues, "thresholds": state["thresholds"]}

    @result_instance("thresholds", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("queues", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("resolutions", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Include retained terminal outcomes even after a queue drains")
    async def resolutions_aspect(self, params: InspectStatusParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, object]:
        _ = box
        store = cast(EventsStorage, connections["events"])
        resolutions = []
        for row in await store.resolution_observations(params.organization):
            queue = row.event_queue.entity
            if not queue:
                raise ValueError("incomplete resolution observation")
            resolutions.append(
                ResolutionStatusSchema(
                    organization=queue.organization_id,
                    subscriber=queue.subscriber_key,
                    writer=row.writer_key,
                    delivered=row.delivered,
                    skipped=row.skipped,
                    revoked=row.revoked,
                    ineligible=row.ineligible,
                )
            )
        return {"queues": state["queues"], "thresholds": state["thresholds"], "resolutions": resolutions}

    @summary_aspect("Reserve process health and pending volume for the installation operator")
    async def signals_summary(self, params: InspectStatusParams, state: BaseState, box: ToolsBox, connections: Connections) -> InspectStatusResult:
        _ = box
        limits = cast(dict[str, int], state["thresholds"])
        now = datetime.now(UTC)
        writers = []
        refusals = []
        if params.organization is None:
            store = cast(EventsStorage, connections["events"])
            refusals = [
                RefusalStatusSchema(
                    writer=row.writer_key, event_id=row.event_id, refused_at=row.created_at, reason=row.reason.id
                )
                for row in await store.recent_refusals()
            ]
            for item in await store.process_observations():
                alarms = [item.error] if item.error else []
                if item.pending_bytes >= limits["pending_bytes"]:
                    alarms.append("pending_bytes")
                if (now - item.reported_at).total_seconds() >= limits["stale"]:
                    alarms.append("stale")
                writers.append(
                    WriterStatusSchema(
                        writer=item.writer_key,
                        process=item.process_id,
                        pending_bytes=item.pending_bytes,
                        oldest_pending_at=item.oldest_pending_at,
                        reported_at=item.reported_at,
                        failures=item.failures,
                        limit_refusals=item.limit_refusals,
                        refusals=item.refusals,
                        error=item.error,
                        alarms=alarms,
                    )
                )
        return InspectStatusResult(
            queues=cast(list[QueueStatusSchema], state["queues"]),
            writers=writers,
            refusals=refusals,
            thresholds=limits,
            resolutions=cast(list[ResolutionStatusSchema], state["resolutions"]),
        )
