"""The verified scope returned to the core without installer storage bindings."""

from uuid import UUID

from maxitor.core.plugins.verified_removal_release import VerifiedRemovalRelease
from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
from pydantic import ConfigDict, Field

from aoa.action_machine.model import BaseSchema


class RemovalScopeReport(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    operation_id: UUID = Field(description="Echo of the inspection identity")
    inventories: tuple[ReferenceInventory, ...] = Field(default=(), repr=False, description="Private paired SDK evidence")
    epochs: tuple[tuple[UUID, int], ...] = Field(default=(), repr=False, description="Independent admission observations")
    verified: bool = Field(description="Whether every relevant release is accounted for")
    guarded_writes: bool = Field(default=False, description="All affected releases declare the installation write check")
    worker_ready: bool = Field(default=False, description="Paired installer can resume accepted removals")
    releases: tuple[VerifiedRemovalRelease, ...] = Field(default=(), description="Complete scope or no evidence")
