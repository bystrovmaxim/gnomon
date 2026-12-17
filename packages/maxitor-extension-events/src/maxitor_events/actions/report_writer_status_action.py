"""A private health write does not submit another event."""

import logging
from datetime import UTC, datetime
from typing import cast
from uuid import uuid4

from maxitor.core.extension_api.writer_report_params import WriterReportParams
from maxitor.core.extension_api.writer_report_result import WriterReportResult
from maxitor_events.datamodel.events.event_writer_status import EventWriterStatusCoreEntity
from maxitor_events.events_domain import EventsDomain
from maxitor_events.storage.events_storage import EventsStorage

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Record the authenticated writer's latest observation", domain=EventsDomain)
@check_roles(GuestRole)
@connection(EventsStorage, key="events", description="Latest process signals")
class ReportWriterStatusAction(BaseAction[WriterReportParams, WriterReportResult]):
    @summary_aspect("Commit the sample independently from event acceptance")
    async def report_summary(
        self, params: WriterReportParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> WriterReportResult:
        _ = state, box
        store = cast(EventsStorage, connections["events"])
        now = datetime.now(UTC)
        limited = params.error in ("limit", "overloaded")
        sample = EventWriterStatusCoreEntity(
            id=uuid4(),
            writer_key=params.writer,
            process_id=params.process,
            pending_bytes=params.pending_bytes,
            oldest_pending_at=params.oldest_pending_at,
            reported_at=now,
            write_error_at=now if params.error and not limited else None,
            limit_refused_at=now if limited else None,
            failures=params.failures,
            limit_refusals=params.limit_refusals,
            refusals=params.refusals,
            error=params.error,
            created_at=now,
            updated_at=None,
        )
        async with store.durable():
            await store.record_health(sample)
        if params.error:
            logging.getLogger(__name__).error(
                "writer %s %s %s pending_bytes=%d failures=%d limits=%d refusals=%d",
                params.writer,
                params.process,
                params.error,
                params.pending_bytes,
                params.failures,
                params.limit_refusals,
                params.refusals,
            )
        return WriterReportResult(recorded=True)
