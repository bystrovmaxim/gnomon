"""Check every queued input in place. Only incompatible type counts cross the boundary."""

import json
from collections import Counter
from datetime import UTC, datetime
from typing import Any, cast

from jsonschema import Draft202012Validator
from maxitor.core.extension_api.delivery import PendingParams, PendingResult
from maxitor_events.events_domain import EventsDomain
from maxitor_events.storage.events_storage import EventsStorage
from maxitor_plugin_sdk.events.envelope import schemas
from maxitor_plugin_sdk.events.journal_event import JournalEvent
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from maxitor_plugin_sdk.events.subscription import select_input

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Check unresolved deliveries against the proposed release", domain=EventsDomain)
@check_roles(GuestRole)
@connection(EventsStorage, key="events", description="Private pending inputs")
class InspectPendingAction(BaseAction[PendingParams, PendingResult]):
    @result_instance("rules", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("validators", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Read the target receiver contracts before locking the queue")
    async def contracts_aspect(
        self, params: PendingParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state, box, connections
        rules = [json.loads(raw) for raw in params.rules]
        validators = {
            rule["receiver"]: tuple(Draft202012Validator(branch) for branch in schemas(rule["schema"]))
            for rule in rules
        }
        return {"rules": rules, "validators": validators}

    @summary_aspect("Require compatible types, input kinds, original values and journal approval")
    async def pending_summary(
        self, params: PendingParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> PendingResult:
        _ = state, box
        store = cast(EventsStorage, connections["events"])
        rules = cast(list[dict[str, Any]], state["rules"])
        validators = cast(dict[str, tuple[Draft202012Validator, ...]], state["validators"])
        blocked: Counter[str] = Counter()
        async with store.durable():
            queue = await store.find_queue(params.organization, params.subscriber)
            if queue:
                head = await store.lock_head(queue)
                if not head:
                    raise ValueError("missing delivery head")
                ended = set()
                for item in await store.unresolved(queue):
                    if params.since and item.enabled_since != params.since:
                        ended.add((item.enabled_since, item.grant_generation))
                        continue
                    body = json.loads(item.body)
                    if item.envelope_kind == "journal":
                        JournalEvent.model_validate(body)
                        compatible = params.grant is not None and (params.subscriber, params.journal, params.grant) == (
                            JOURNAL_ID,
                            True,
                            item.grant_generation,
                        )
                    else:
                        match = select_input(
                            rules, body["writer"], item.event_name, str(item.channel.id), str(item.level.id)
                        )
                        compatible = bool(
                            not params.journal
                            and match
                            and match[1] == item.envelope_kind
                            and any(check.is_valid(body) for check in validators[match[0]])
                        )
                    if not compatible:
                        blocked[item.event_name] += 1
                if ended and not blocked:
                    now = datetime.now(UTC)
                    for start, generation in ended:
                        await store.end_period(queue.id, start, generation, now)
                    await store.advance(head, now)
        return PendingResult(blocked=dict(blocked))
