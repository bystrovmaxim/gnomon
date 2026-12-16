"""Select ordinary deliveries using current release contracts and the inclusive enablement period."""

import json
from datetime import datetime
from typing import cast
from uuid import UUID

from maxitor.core.extension_api.events import IntakeParams
from maxitor_events.actions.project_journal_event_action import ProjectJournalEventAction
from maxitor_events.events_domain import EventsDomain
from maxitor_events.projection import Destination, RoutesResult
from maxitor_plugin_sdk.events.contract_changes import project_payload
from maxitor_plugin_sdk.events.envelope import accepts, schemas, shape
from maxitor_plugin_sdk.events.projection import canonical
from maxitor_plugin_sdk.events.subscription import select_input

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Select distinct ordinary subscribers and the separately approved journal", domain=EventsDomain)
@check_roles(GuestRole)
@depends(ProjectJournalEventAction, mode=UseCase.extend, description="Project the independent organization grant")
class RouteEventAction(BaseAction[IntakeParams, RoutesResult]):
    @result_instance("eligible", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Verify the enabled writer and immutable source contract")
    async def writer_aspect(
        self,
        params: IntakeParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
    ) -> dict[str, bool]:
        _ = state, box, connections
        route = params.routing
        if (
            not route
            or not params.record
            or (route.source.owner, route.source.release) != (params.writer, params.release)
        ):
            raise ValueError("missing routing evidence")
        row = json.loads(params.record)
        if str(route.enabled.organization) != str(UUID(row["organization_id"])) or not route.source.capture:
            raise ValueError("unverified event scope")
        if route.source.payload is None or (route.source.offered and "fields" not in row):
            raise ValueError("incomplete offer")
        source = route.enabled.source
        eligible = params.writer == "core" or (
            source is not None
            and source.release == params.release
            and source.key == params.writer
            and datetime.fromisoformat(row["written_at"]) >= source.since
        )
        return {"eligible": eligible}

    @result_instance("eligible", bool, required=True)  # type: ignore[untyped-decorator]
    @result_instance("ordinary", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve matching receiver paths before choosing either full or named public fields")
    async def subscriptions_aspect(
        self,
        params: IntakeParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
    ) -> dict[str, object]:
        _ = box, connections
        route = params.routing
        ordinary: list[Destination] = []
        if state["eligible"] and route and route.source.offered:
            row = json.loads(cast(str, params.record))
            source = json.loads(cast(str, route.source.payload))
            releases = {(r.owner, r.release): r for r in route.releases}
            for candidate in route.enabled.candidates:
                if datetime.fromisoformat(row["written_at"]) < candidate.since:
                    continue
                release = releases[candidate.key, candidate.release]
                rules = [json.loads(rule) for rule in release.rules]
                match = select_input(rules, params.writer, row["event"], row["channel"], row["level"])
                if match is None:
                    continue
                path, kind = match
                target = None
                if kind == "named":
                    target = next(
                        shape(branch)["properties"]["fields"]
                        for rule in rules
                        if rule["receiver"] == path
                        for branch in schemas(rule["schema"])
                        if accepts(branch, source)
                    )
                fields = project_payload(row["fields"], source, target)
                ordinary.append(
                    Destination(
                        subscriber=candidate.key,
                        receiver=path,
                        since=candidate.since,
                        kind="any" if kind == "any" else "named",
                        content=canonical({"fields": fields, "envelope_kind": kind}).decode(),
                    )
                )
        return {"eligible": state["eligible"], "ordinary": ordinary}

    @summary_aspect("Order all authorized queues consistently to avoid lock inversions")
    async def destinations_summary(
        self,
        params: IntakeParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
    ) -> RoutesResult:
        _ = connections
        if not state["eligible"]:
            return RoutesResult(destinations=(), reason="writer_disabled")
        approved = await box.run(ProjectJournalEventAction, params)
        destinations = {d.subscriber: d for d in cast(list[Destination], state["ordinary"])}
        destinations.update({d.subscriber: d for d in approved.destinations})
        return RoutesResult(destinations=tuple(destinations[key] for key in sorted(destinations)))
