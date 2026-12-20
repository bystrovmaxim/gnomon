"""Expose the reserved endpoints through the plugin's normal AOA FastAPI adapter."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from aoa.action_machine.adapters.base_route_record import extract_action_types
from aoa.action_machine.intents.connection.connection_intent_resolver import ConnectionIntentResolver
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.depends.depends_intent_resolver import DependsIntentResolver
from aoa.action_machine.model import BaseAction
from aoa.action_machine.resources.per_call_connection import ConnectionValue, PerCallConnection
from aoa.action_machine.resources.sql.sql_storage_wrapper import SqlStorageWrapper
from maxitor_plugin_sdk.references.actions.cancel_reference_action import CancelReferenceAction
from maxitor_plugin_sdk.references.actions.check_reference_access_action import (
    CheckReferenceAccessAction,
    ReferenceAccessParams,
    ReferenceAccessResult,
)
from maxitor_plugin_sdk.references.actions.confirm_reference_action import ConfirmReferenceAction
from maxitor_plugin_sdk.references.actions.open_reference_target_action import OpenReferenceTargetAction
from maxitor_plugin_sdk.references.actions.read_reference_candidates_action import ReadReferenceCandidatesAction
from maxitor_plugin_sdk.references.actions.read_reference_source_visibility_action import (
    ReadReferenceSourceVisibilityAction,
    ReferenceSourceAccessParams,
    ReferenceSourceAccessResult,
)
from maxitor_plugin_sdk.references.actions.reference_status_action import ReferenceStatusAction
from maxitor_plugin_sdk.references.actions.release_reference_action import ReleaseReferenceAction
from maxitor_plugin_sdk.references.actions.reserve_reference_action import ReserveReferenceAction
from maxitor_plugin_sdk.references.actions.resolve_reference_target_action import ResolveReferenceTargetAction
from maxitor_plugin_sdk.references.declarations import reference_declarations
from maxitor_plugin_sdk.references.reference_auth_coordinator import ReferenceAuthCoordinator
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER

if TYPE_CHECKING:
    from fastapi import Request
    from fastapi.responses import JSONResponse

    from aoa.fastapi import FastApiAdapter


def register_reference_routes(
    adapter: "FastApiAdapter", *, passport: Mapping[str, Any], storage: PerCallConnection, auth: ReferenceAuthCoordinator,
    targets: Mapping[str, type[BaseAction[Any, Any]]], panels: tuple[str, ...],
    sources: Mapping[str, type[BaseAction[Any, Any]]] | None = None,
) -> None:
    """Require a typed access action for each declared use before admitting any request."""
    declared = reference_declarations(passport)
    uses = tuple((use.source, use.relation, use.target) for use in declared.uses)
    if set(targets) != set(declared.targets) or set(sources or {}) != {use.source for use in declared.uses}:
        raise ValueError("reference access bindings differ from declared types")
    if targets and (not panels or len(set(panels)) != len(panels)):
        raise ValueError("each reference owner needs registered internal panels")
    contracts = (
        (targets, CheckReferenceAccessAction, ReferenceAccessParams, ReferenceAccessResult),
        (sources or {}, ReadReferenceSourceVisibilityAction, ReferenceSourceAccessParams, ReferenceSourceAccessResult),
    )
    for actions, _, request, result in contracts:
        for binding in actions.values():
            if not isinstance(binding, type) or not issubclass(binding, BaseAction):
                raise ValueError("reference access requires an AOA action")
            if extract_action_types(binding) != (request, result):
                raise ValueError("reference access action has incompatible parameters or result")
            declared_keys = ConnectionIntentResolver.resolve_connection_types_and_keys(binding)
            if len(declared_keys) != 1 or declared_keys[0][1] != OWNER or not issubclass(declared_keys[0][0], SqlStorageWrapper):
                raise ValueError("reference access must use the caller's local storage wrapper")
    for actions, caller, _, _ in contracts:
        for binding in actions.values():
            if binding not in DependsIntentResolver.resolve_dependency_types(caller):
                depends(binding, mode=UseCase.extend, description="Plugin-defined object access")(caller)
    bindings = ReferenceBindingsController(targets=targets, panels=panels, sources=sources, uses=uses)
    connections: dict[str, ConnectionValue] = {OWNER: storage, BINDINGS: bindings}
    prefix = f"/p/{passport['name']}/api/{{organization}}/references/v1"
    if declared.targets:
        adapter.get(f"{prefix}/targets/{{type}}", ResolveReferenceTargetAction, connections=connections, auth_coordinator=auth)
        adapter.get(f"{prefix}/targets/{{type}}/open", OpenReferenceTargetAction, connections=connections, auth_coordinator=auth)
        adapter.post(f"{prefix}/reserve", ReserveReferenceAction, connections=connections, auth_coordinator=auth)
        adapter.get(f"{prefix}/operations/{{operation_id}}/{{generation}}", ReferenceStatusAction,
                    connections={OWNER: storage}, auth_coordinator=auth)
        adapter.post(f"{prefix}/confirm", ConfirmReferenceAction, connections=connections, auth_coordinator=auth)
        adapter.post(f"{prefix}/cancel", CancelReferenceAction, connections=connections, auth_coordinator=auth)
        adapter.post(f"{prefix}/release", ReleaseReferenceAction, connections=connections, auth_coordinator=auth)
        adapter.post(f"{prefix}/candidates", ReadReferenceCandidatesAction, connections=connections, auth_coordinator=auth)
    if declared.uses:
        adapter.post(f"{prefix}/sources", ReadReferenceSourceVisibilityAction, connections=connections, auth_coordinator=auth)


async def reference_refusal(_request: "Request", error: Exception) -> "JSONResponse":
    """Keep refusal bodies independent of source visibility."""
    from fastapi.responses import JSONResponse  # pylint: disable=import-outside-toplevel

    if not isinstance(error, ReferenceRefusalError):
        raise error
    payload = {"error": error.reason}
    if error.target_locator:
        payload["target_locator"] = error.target_locator
    return JSONResponse(status_code=error.status, content=payload)
