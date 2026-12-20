"""Panel metadata obtained from the authorized source listing."""

from pydantic import BaseModel, ConfigDict


class Choice(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    key: str
    title: str
    author: str
