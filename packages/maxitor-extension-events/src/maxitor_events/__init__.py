"""Bind the approved intake to the private queue for this application."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from maxitor.core.extension_api import Binding, resource_action
from maxitor.core.extension_api.delivery import event_operations
from maxitor.core.extension_api.events import InspectParams, IntakeParams, IntakeResult

from maxitor_events.actions.accept_events_action import AcceptEventsAction
from maxitor_events.actions.inspect_delivery_status_action import InspectDeliveryStatusAction
from maxitor_events.actions.inspect_events_action import InspectEventsAction
from maxitor_events.actions.inspect_pending_action import InspectPendingAction
from maxitor_events.actions.reconcile_eligibility_action import ReconcileEligibilityAction
from maxitor_events.actions.report_writer_status_action import ReportWriterStatusAction
from maxitor_events.actions.skip_event_action import SkipEventAction
from maxitor_events.settings import validate
from maxitor_events.worker import run_worker


@event_operations(
    status=InspectDeliveryStatusAction,
    report=ReportWriterStatusAction,
    pending=InspectPendingAction,
    reconcile=ReconcileEligibilityAction,
    skip=SkipEventAction,
    worker=run_worker,
)
@resource_action(AcceptEventsAction, inspect=InspectEventsAction)
@asynccontextmanager
async def bind(binding: Binding[IntakeParams, IntakeResult]) -> AsyncIterator[None]:
    """Prepare the first two UTC partitions before the host admits requests."""
    if (
        binding.resource is None
        or binding.inspect is None
        or set(binding.sockets) != {"events-accept", "core-reads", "worker"}
    ):
        raise ValueError("Missing private event binding")
    validate(binding.settings)
    await binding.inspect(InspectParams(writer="core", release="startup", ids=()))
    yield
