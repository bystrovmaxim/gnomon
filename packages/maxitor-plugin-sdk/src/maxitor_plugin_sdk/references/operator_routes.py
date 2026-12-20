"""Specific operator pathways, registered only for the participating role."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from aoa.action_machine.resources.per_call_connection import PerCallConnection
from maxitor_plugin_sdk.references.actions.read_pending_references_action import ReadPendingReferencesAction
from maxitor_plugin_sdk.references.actions.recover_reference_step_action import RecoverReferenceStepAction
from maxitor_plugin_sdk.references.actions.repair_reference_action import RepairReferenceAction
from maxitor_plugin_sdk.references.declarations import reference_declarations
from maxitor_plugin_sdk.references.reference_auth_coordinator import ReferenceAuthCoordinator
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER
from maxitor_plugin_sdk.references.storage.reference_gateway import REFERENCE_GATEWAY
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER

if TYPE_CHECKING:
    from aoa.fastapi import FastApiAdapter
    from maxitor_plugin_sdk.references.storage.reference_gateway import ReferenceGateway


def register_operator_routes(
    adapter: FastApiAdapter, *, passport: Mapping[str, Any], storage: PerCallConnection,
    gateway: ReferenceGateway | None, auth: ReferenceAuthCoordinator,
) -> None:
    declared = reference_declarations(passport)
    prefix = f"/p/{passport['name']}/api/{{organization}}/references/v1"
    if declared.targets:
        adapter.post(f"{prefix}/pending", ReadPendingReferencesAction, connections={OWNER: storage}, auth_coordinator=auth)
        adapter.post(
            f"{prefix}/repair", RepairReferenceAction, auth_coordinator=auth,
            connections={OWNER: storage, BINDINGS: ReferenceBindingsController(targets={}, panels=())},
        )
    if declared.uses:

        if gateway is None:
            raise ValueError("reference recovery requires the selected consumer gateway")
        for action in ("evidence", "reschedule", "redeliver"):
            adapter.post(
                f"{prefix}/{action}", RecoverReferenceStepAction, connections={CONSUMER: storage, REFERENCE_GATEWAY: gateway},
                auth_coordinator=auth,
            )
