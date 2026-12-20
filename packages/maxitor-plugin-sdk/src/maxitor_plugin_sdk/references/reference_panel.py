"""A destination inside the owner's declared internal panels."""

from typing import Self
from urllib.parse import unquote

from pydantic import ConfigDict, Field, model_validator

from aoa.action_machine.model.base_schema import BaseSchema


class ReferencePanel(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str = Field(pattern=r"^/[^/\\?#\s][^\\?#\s]*$", max_length=512, description="Owner-relative panel path")
    query: dict[str, str] = Field(description="Separate values to encode once in the panel")

    @model_validator(mode="after")
    def check_segments(self) -> Self:
        for segment in self.path[1:].split("/"):
            value = unquote(segment)
            if value in ("", ".", "..") or any(c in value for c in "/\\?#%") or not value.isprintable():
                raise ValueError("invalid panel segment")
        return self
