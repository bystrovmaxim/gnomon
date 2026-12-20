"""A current location and public identity, with no copy of target content."""

from maxitor_plugin_sdk.references import ReferenceObject, ReferenceSlot
from pydantic import BaseModel, ConfigDict


class SlotView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    relation: str
    label: str
    slot: ReferenceSlot
    owner: str
    target: ReferenceObject | None
    pending: bool
