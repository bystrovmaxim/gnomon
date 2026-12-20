"""The card used by the approved private fixture pages."""

from maxitor_plugin_sdk.references import ReferenceObject
from pydantic import BaseModel, ConfigDict

from .slot_view import SlotView


class CardView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    source: ReferenceObject
    title: str
    text: str
    author: str
    caption: str
    slots: tuple[SlotView, ...]
