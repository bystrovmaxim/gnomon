"""Review immutable pending inputs without changing or locking their queue."""

import json
from collections import Counter
from hashlib import sha256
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
    @result_instance("contracts", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Keep every approved branch of each individual receiver declaration")
    async def contracts_aspect(self, params: PendingParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = state, box, connections
        contracts = []
        for declaration in params.rules:
            rule = json.loads(declaration)
            validators = tuple(Draft202012Validator(branch) for branch in schemas(rule["schema"]))
            contracts.append((rule, validators))
        return {"contracts": contracts}

    @summary_aspect("Check original authority before testing the saved input against each matching branch")
    async def pending_summary(self, params: PendingParams, state: BaseState, box: ToolsBox, connections: Connections) -> PendingResult:
        _ = box
        store = cast(EventsStorage, connections["events"])
        queue = await store.find_queue(params.organization, params.subscriber)
        if not queue:
            return PendingResult(blocked={})
        contracts = cast(list[tuple[dict[str, Any], tuple[Draft202012Validator, ...]]], state["contracts"])
        blocked: Counter[str] = Counter()
        affected: Counter[str] = Counter()
        attempts: Counter[str] = Counter()
        reasons: dict[str, str] = {}
        digest = sha256(queue.id.bytes)
        retained = frozenset(params.periods)
        after = 0
        while batch := await store.unresolved(
            queue, after=after, before=queue.next_position, writers=params.writers, since=params.since
        ):
            for item in batch:
                after = item.position
                source = item.event_acceptance.entity
                if not source:
                    raise ValueError("missing delivery source")
                writer = source.writer_key
                reason = ""
                if item.envelope_kind == "journal":
                    JournalEvent.model_validate_json(item.body)
                    if params.grant is None or (params.subscriber, params.journal, params.grant) != (
                        JOURNAL_ID,
                        True,
                        item.grant_generation,
                    ):
                        reason = "journal_approval"
                elif (item.optional_period_id is not None) != (writer in params.optional_writers):
                    reason = "dependency_kind_changed"
                elif item.optional_period_id is not None and item.optional_period_id not in retained:
                    reason = "coverage_ended"
                else:
                    body = json.loads(item.body)
                    # A reviewed repair may move the route. It cannot widen an old named body to a wildcard.
                    compatible = any(
                        select_input([rule], writer, item.event_name, str(item.channel.id), str(item.level.id))
                        == (rule["receiver"], item.envelope_kind)
                        and any(validator.is_valid(body) for validator in validators)
                        for rule, validators in contracts
                    )
                    if params.journal or not compatible:
                        reason = "receiver_incompatible"
                if reason:
                    blocked[item.event_name] += 1
                    affected[writer] += 1
                    reasons.setdefault(writer, reason)
                    if item.attempt_id:
                        attempts[writer] += 1
                    digest.update(
                        json.dumps(
                            [
                                item.position,
                                item.accepted_day,
                                item.id,
                                source.id,
                                item.optional_period_id,
                                item.grant_generation,
                                item.attempt_id,
                            ],
                            default=str,
                            separators=(",", ":"),
                        ).encode()
                    )
        return PendingResult(
            blocked=dict(blocked),
            by_writer=dict(affected),
            reasons=reasons,
            in_flight=dict(attempts),
            digest=digest.hexdigest(),
            boundary=queue.next_position,
        )
