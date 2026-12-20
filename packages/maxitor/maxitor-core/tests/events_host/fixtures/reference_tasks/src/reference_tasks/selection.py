"""A verified current identity and display-only labels."""

from maxitor_plugin_sdk.references import ReferenceObject
from pydantic import BaseModel, ConfigDict


class Selection(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    target: ReferenceObject
    title: str
    author: str
