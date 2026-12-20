"""Shared installation admission for owner and consumer writes."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity, BaseStateEntity, Lifecycle, value
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain


class ReferenceAdmissionStateEntity(BaseStateEntity):
    HELD = value(code="held", display_name="Held")
    OPEN = value(code="open", display_name="Open")


class ReferenceAdmissionLifecycle(Lifecycle[ReferenceAdmissionStateEntity]):
    _template = (
        Lifecycle()
        .state(ReferenceAdmissionStateEntity.HELD).to(ReferenceAdmissionStateEntity.OPEN).initial()
        .state(ReferenceAdmissionStateEntity.OPEN).to(ReferenceAdmissionStateEntity.HELD).intermediate()
    )


@entity(description="Local write admission and maintenance epoch of an installation", domain=ReferencesDomain)
class ReferenceAdmissionCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Immutable record identity inside the organization")
    organization_id: UUID = Field(description="Organization owning the local record")
    organization_plugin_id: UUID = Field(description="Continuous installation using this release")
    admission_epoch: int = Field(ge=0, description="Monotone sequence of admission changes")
    state: ReferenceAdmissionLifecycle = Field(description="Whether local reference writes may begin")
    maintenance_operation_id: UUID | None = Field(description="Maintenance request holding admission, when applicable")
    created_at: datetime = Field(description="Time this record was written")
    updated_at: datetime | None = Field(description="Last mutation, absent until the first change")
