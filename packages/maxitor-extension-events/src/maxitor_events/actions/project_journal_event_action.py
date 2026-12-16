"""Create an organization summary through a separate, release-specific approval."""

import json
from datetime import datetime
from typing import Any

from maxitor.core.extension_api.events import IntakeParams
from maxitor_events.events_domain import EventsDomain
from maxitor_events.projection import Destination, RoutesResult
from maxitor_plugin_sdk.events.item_detail import ItemDetail
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID, PATH
from maxitor_plugin_sdk.events.projection import canonical
from pydantic import ValidationError

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Project approved organization journal metadata and reviewed title fields", domain=EventsDomain)
@check_roles(GuestRole)
class ProjectJournalEventAction(BaseAction[IntakeParams, RoutesResult]):
    @result_instance("eligible", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check the grant and installation at the time of writing")
    async def approval_aspect(
        self,
        params: IntakeParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
    ) -> dict[str, bool]:
        _ = state, box, connections
        if not params.routing or not params.record:
            raise ValueError("missing journal evidence")
        journal = params.routing.enabled.journal
        written = datetime.fromisoformat(json.loads(params.record)["written_at"])
        return {
            "eligible": journal is not None
            and journal.key == JOURNAL_ID
            and journal.generation is not None
            and journal.granted is not None
            and written >= max(journal.since, journal.granted)
        }

    @summary_aspect("Keep only reviewed title fields from the two public Notes offers")
    async def projection_summary(
        self,
        params: IntakeParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
    ) -> RoutesResult:
        _ = box, connections
        if not state["eligible"] or not params.routing or not params.record or not params.routing.enabled.journal:
            return RoutesResult(destinations=())
        journal = params.routing.enabled.journal
        row = json.loads(params.record)
        detail: dict[str, Any] = {}
        if (
            params.writer == "io.github.bystrovmaxim.notes"
            and params.routing.source.offered
            and (row["channel"], row["level"]) == ("business", "info")
        ):
            fields = row["fields"]
            try:
                if row["event"] == "ItemAddedEvent":
                    detail["detail"] = ItemDetail(item_id=fields["item_id"], title=fields["title"]).model_dump(mode="json")
                elif row["event"] == "ItemRenamedEvent":
                    detail["detail"] = ItemDetail(
                        item_id=fields["item_id"], title=fields["new_title"], old_title=fields["old_title"]
                    ).model_dump(mode="json")
            except (ValidationError, KeyError):
                # A public payload can be valid while exceeding the narrower journal contract.
                detail = {}
        copy = Destination(
            subscriber=JOURNAL_ID,
            receiver=PATH,
            since=journal.since,
            kind="journal",
            generation=journal.generation,
            content=canonical(detail).decode(),
        )
        return RoutesResult(destinations=(copy,))
