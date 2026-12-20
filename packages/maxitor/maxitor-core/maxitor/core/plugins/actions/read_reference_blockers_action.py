"""Inspect a refusal independently of publication, with fresh authority at each boundary."""

from __future__ import annotations

import asyncio
from base64 import urlsafe_b64decode
from collections.abc import Callable
from typing import Any, cast
from uuid import UUID

from maxitor.core.errors import OrganizationNotFoundError
from maxitor.core.plugins.actions.read_plugin_access_action import (
    AccessParams,
    LiveAccessResult,
    ReadPluginAccessAction,
)
from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection
from maxitor.core.plugins.gateways.reference_read_gateway import REFERENCE_READ, ReferenceReadGateway
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.visible_reference import VisibleReference
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.references import (
    ReadReferenceCandidatesResult,
    ReadReferenceSourceVisibilityResult,
    ReferenceCandidate,
    ReferenceCandidatesRequest,
    ReferenceSourcesRequest,
)
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class ReadReferenceBlockersParams(BaseParams):
    target_locator: str = Field(pattern=r"^[A-Za-z0-9_-]{64}$", description="Opaque locator returned by the owner")


class ReadReferenceBlockersResult(BaseResult):
    visible: tuple[VisibleReference, ...] = Field(description="Visible sources only, without hidden identities or totals")


@meta(description="Verify the reader at both ends of a blocked removal", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(PluginRegistryStorage, key=REGISTRY, description="Selection and current membership")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Sign each exact read")
@connection(ReferenceReadGateway, key=REFERENCE_READ, description="Ask only the current owner and addressed sources")
@depends(ReadPluginAccessAction, mode=UseCase.include, description="Revalidate the same member and selected versions")
class ReadReferenceBlockersAction(BaseAction[ReadReferenceBlockersParams, ReadReferenceBlockersResult]):
    @result_instance("access", LiveAccessResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("owner", Selection, required=True)  # type: ignore[untyped-decorator]
    @result_instance("code", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("report", ReadReferenceCandidatesResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check the live target and read a bounded list of candidates outside the registry lock")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def target_aspect(
        self, params: ReadReferenceBlockersParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> dict[str, Any]:
        _ = state
        raw = urlsafe_b64decode(params.target_locator)
        org, installation, lifetime = (UUID(bytes=raw[i:i + 16]) for i in (0, 16, 32))
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        gateway = cast(ReferenceReadGateway, connections[REFERENCE_READ])
        account = str(ctx.get(Ctx.User.user_id))
        organization = await store.reference_organization(org)
        if not organization:
            raise OrganizationNotFoundError("not_found")
        code = organization.code
        async with store.read_period(code) as current:
            if current != str(org):
                raise OrganizationNotFoundError("not_found")
            access = await box.run(ReadPluginAccessAction, AccessParams(organization=current, account=account), {REGISTRY: store})
            owner = next((item for item in access.selections if item.installation == str(installation)), None)
            if not owner or not owner.approved or not owner.references.targets or access.by_id(owner.passport_id) != owner:
                raise OrganizationNotFoundError("not_found")
            process = await store.running(owner.version_id, "backend")
            if not process or not process.address:
                raise OrganizationNotFoundError("not_found")
            body = ReferenceCandidatesRequest(target_locator=params.target_locator).model_dump_json().encode()
            bearer = tokens.issue_reference_read(
                access=access, account=account, session=str(ctx.get(Ctx.User.session_id)), code=code,
                owner=owner, consumer=None, body=body,
            )
        result = await gateway.query(process.address, f"/p/{owner.name}/api/{code}/references/v1/candidates", bearer, body)
        try:
            report = ReadReferenceCandidatesResult.model_validate_json(result or b"")
        except ValueError:
            raise OrganizationNotFoundError("not_found") from None
        if report.target.lifetime != lifetime or report.target.type not in owner.references.targets:
            raise OrganizationNotFoundError("not_found")
        return {"access": access, "owner": owner, "code": code, "report": report}

    @cast(Callable[[Any], Any], result_instance("access", LiveAccessResult))
    @cast(Callable[[Any], Any], result_instance("owner", Selection))
    @cast(Callable[[Any], Any], result_instance("code", str))
    @cast(Callable[[Any], Any], result_instance("report", ReadReferenceCandidatesResult))
    @cast(Callable[[Any], Any], result_instance("batches", dict, opaque=True))
    @regular_aspect("Group distinct candidate generations by their declared source names and relations")
    async def batches_aspect(self, params: ReadReferenceBlockersParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        access = cast(LiveAccessResult, state["access"])
        owner = cast(Selection, state["owner"])
        report = cast(ReadReferenceCandidatesResult, state["report"])
        groups: dict[str, list[ReferenceCandidate]] = {}
        for candidate in report.candidates:
            groups.setdefault(str(candidate.consumer_organization_plugin_id), []).append(candidate)
        batches = {}
        for peer in access.selections:
            if peer.installation not in groups or not peer.approved or peer.name not in access.decision.owners:
                continue
            allowed = {(u.source, u.relation) for u in peer.references.uses
                       if u.owner == owner.passport_id and u.target == report.target.type}
            batch = tuple(item for item in groups[peer.installation] if (item.source.type, item.relation) in allowed)
            identities = {item.generation for item in batch}
            if batch and len(batch) == len(identities):
                batches[peer.installation, peer.passport_id] = batch, identities
        return {**state, "batches": batches}

    @result_instance("access", LiveAccessResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("code", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("visible", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Limit each source read to the member, declared use and exact candidate generations")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def sources_aspect(
        self, params: ReadReferenceBlockersParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> dict[str, Any]:
        _ = params
        code = cast(str, state["code"])
        owner = cast(Selection, state["owner"])
        report = cast(ReadReferenceCandidatesResult, state["report"])
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        gateway = cast(ReferenceReadGateway, connections[REFERENCE_READ])
        account = str(ctx.get(Ctx.User.user_id))
        batches = cast(dict[tuple[str, str], tuple[tuple[ReferenceCandidate, ...], set[UUID]]], state["batches"])
        queries = []
        async with store.read_period(code) as org:
            access = await box.run(ReadPluginAccessAction, AccessParams(organization=org, account=account), {REGISTRY: store})
            if access != state["access"]:
                raise OrganizationNotFoundError("not_found")
            for peer in access.selections:
                key = peer.installation, peer.passport_id
                if key not in batches or owner.passport_id not in access.providers(peer.passport_id):
                    continue
                batch, identities = batches[key]
                process = await store.running(peer.version_id, "backend")
                if not process or not process.address:
                    continue
                body = ReferenceSourcesRequest(
                    owner_organization_plugin_id=UUID(owner.installation), target=report.target, candidates=batch,
                ).model_dump_json().encode()
                if len(body) > 65536:
                    continue
                bearer = tokens.issue_reference_read(
                    access=access, account=account, session=str(ctx.get(Ctx.User.session_id)), code=code,
                    owner=owner, consumer=peer, body=body,
                )
                path = f"/p/{peer.name}/api/{code}/references/v1/sources"
                queries.append((peer.title or peer.name, identities, process.address, path, bearer, body))
        visible: list[VisibleReference] = []
        for start in range(0, len(queries), 8):
            group = queries[start:start + 8]
            replies = await asyncio.gather(*(gateway.query(address, path, token, data) for _, _, address, path, token, data in group))
            for (title, identities, *_), response in zip(group, replies, strict=True):
                try:
                    sources = ReadReferenceSourceVisibilityResult.model_validate_json(response or b"")
                except ValueError:
                    continue
                labels = {result.generation: result.title for result in sources.visible}
                if len(labels) != len(sources.visible) or not identities.issuperset(labels):
                    continue
                visible.extend(VisibleReference(plugin=title, title=label) for label in labels.values())
        return {"access": access, "code": code, "visible": tuple(visible)}

    @summary_aspect("Discard replies when the membership or the selected releases changed during inspection")
    @context_requires(Ctx.User.user_id)
    async def visibility_summary(
        self, params: ReadReferenceBlockersParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> ReadReferenceBlockersResult:
        _ = params
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        async with store.read_period(cast(str, state["code"])) as org:
            current = await box.run(
                ReadPluginAccessAction, AccessParams(organization=org, account=str(ctx.get(Ctx.User.user_id))), {REGISTRY: store},
            )
            if current != state["access"]:
                raise OrganizationNotFoundError("not_found")
        return ReadReferenceBlockersResult(visible=cast(tuple[VisibleReference, ...], state["visible"]))
