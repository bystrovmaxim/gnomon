"""One definition of the stable consequences checked at preview and after one-use admission."""

from dataclasses import asdict
from typing import Any, cast

from maxitor.core.errors import ConflictError
from maxitor.core.plugins.actions.check_pending_events_action import CheckPendingEventsResult
from maxitor.core.plugins.actions.inspect_plugin_change_action import InspectResult
from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection
from maxitor.core.plugins.actions.review_plugin_removal_action import ReviewPluginRemovalResult
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController, RemovalReviewFacts
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.roles import AccountRole
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class BindRemovalReviewParams(BaseParams):
    identity: str = Field(min_length=1, repr=False, description="Fresh or consumed tab review identity")
    membership: str = Field(min_length=1, description="Verified administrator membership and revision")
    organization: str = Field(description="Current organization identity")
    plan: InspectResult = Field(repr=False, description="Selected releases and expected delivery requests")
    removal: ReviewPluginRemovalResult = Field(repr=False, description="Completed private observations")
    confirmation: str | None = Field(default=None, repr=False, description="Consumed proof when rechecking")


class BindRemovalReviewResult(BaseResult):
    proof: str = Field(repr=False, description="Opaque proof of this exact set of consequences")


@meta(description="Bind an installation removal to its reviewed consequences", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Marketplace proof issuer")
class BindRemovalReviewAction(BaseAction[BindRemovalReviewParams, BindRemovalReviewResult]):
    @result_instance("involved", set, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Require the selected deployment and each affected participant before binding their authority")
    async def participants_aspect(self, params: BindRemovalReviewParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        plan, removal = params.plan, params.removal
        candidate, info = plan.candidate, removal.impact
        members = {s.installation: s for s in plan.selections}
        target = members.get(str(info.installation_id))
        releases = {str(s.release): s.wheel_digest for s in removal.scope}
        if info.reasons or removal.pending_events or info.reference_status != "clear" or info.storage_status != "verified":
            raise ConflictError("stale_review")
        if not candidate or candidate.state != "removing" or not target:
            raise ConflictError("stale_review")
        if (target.organization, target.state, target.name) != (params.organization, info.state, info.name):
            raise ConflictError("stale_review")
        if (candidate.installation, candidate.version_id, candidate.passport_id) != (
            target.installation, target.version_id, target.passport_id,
        ):
            raise ConflictError("stale_review")
        if (releases.get(target.version_id) != target.digest or len(releases) != len(removal.scope)
                or len(members) != len(plan.selections) or not set(removal.participants) <= members.keys()):
            raise ConflictError("stale_review")
        involved = {target.passport_id, *(members[key].passport_id for key in removal.participants)}
        return {"involved": involved}

    @result_instance("selection", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind the releases and periods of every affected connection and subscriber")
    async def selection_aspect(self, params: BindRemovalReviewParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        plan = params.plan
        involved = set(cast(set[str], state["involved"]))
        for effect in plan.effects:
            involved.update((effect.before.consumer, effect.before.provider))
        for use in (*plan.current_reference_uses, *plan.reference_uses):
            involved.update((use.consumer, use.owner))
        if plan.prepared:
            involved.update(request.subscriber for request in plan.prepared.requests)
        selection = sorted(
            (s.passport_id, s.installation, s.version_id, s.state, s.digest,
             s.period.isoformat() if s.period else "", s.generation, s.approved)
            for s in plan.selections if s.passport_id in involved
        )
        return {"selection": selection}

    @result_instance("selection", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("candidate", Selection, required=True)  # type: ignore[untyped-decorator]
    @result_instance("events", CheckPendingEventsResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Match each queue with its original organization, period and delivery counts")
    async def queues_aspect(self, params: BindRemovalReviewParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        plan, removal = params.plan, params.removal
        candidate, events, info = plan.candidate, plan.prepared, removal.impact
        if not candidate or not events or events.unavailable:
            raise ConflictError("stale_review")
        inspected = {key: (total, flying) for key, _, total, flying in removal.deliveries}
        if (len(inspected) != len(removal.deliveries) or len(inspected) != len(events.requests)
                or set(inspected) != {r.subscriber for r in events.requests}
                or any(not r.since or str(r.organization) != params.organization for r in events.requests)
                or inspected.get(candidate.passport_id, (0, 0)) != (info.closing_deliveries, info.closing_in_flight)):
            raise ConflictError("stale_review")
        return {"selection": state["selection"], "candidate": candidate, "events": events}

    @summary_aspect("Compare the stable consequences without transient cursors")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id, "user.review_tab", "user.review_revision")
    async def binding_summary(self, params: BindRemovalReviewParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> BindRemovalReviewResult:
        plan, removal, info = params.plan, params.removal, params.removal.impact
        candidate = cast(Selection, state["candidate"])
        events = cast(CheckPendingEventsResult, state["events"])
        signer = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        facts = RemovalReviewFacts(
            account=str(ctx.get(Ctx.User.user_id)), session=str(ctx.get(Ctx.User.session_id)),
            tab=str(ctx.get("user.review_tab")), revision=int(ctx.get("user.review_revision")),
            membership=params.membership, organization=params.organization, installation=str(info.installation_id),
            passport=candidate.passport_id, name=info.name, release=candidate.version_id, state=info.state,
            selection=signer.change_proof(cast(list[Any], state["selection"])),
            scope=tuple(sorted((str(s.release), s.wheel_digest, s.layout_digest, s.managed) for s in removal.scope)),
            consequences=signer.change_proof([
                [e.model_dump(mode="json") for e in plan.effects], events.evidence,
                [r.model_dump(mode="json") for r in events.requests],
                [asdict(item) for item in info.lost_pages], [asdict(item) for item in info.surviving_pages],
            ]),
            references=tuple(signer.change_proof([asdict(u) for u in group])
                             for group in (plan.current_reference_uses, plan.reference_uses)),
            deliveries=removal.deliveries,
        )
        proof = signer.removal_proof(params.identity, facts)
        if params.confirmation is not None and not signer.matches_removal_proof(proof, params.confirmation):
            raise ConflictError("stale_review")
        return BindRemovalReviewResult(proof=proof)
