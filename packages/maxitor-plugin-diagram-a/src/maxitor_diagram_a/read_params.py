"""Closed query contracts. The shell's moments are always UTC with six decimal places."""

from typing import Literal

from maxitor_plugin_sdk.moments import MOMENT_PATTERN
from pydantic import Field

from aoa.action_machine.model import BaseParams


class ReadParams(BaseParams):
    op: str
    family: Literal["erd", "events", "events_all", "use_case", "use_case_all", "lifecycle_fsm", "interchange_graph"]
    mode: Literal["one", "diff", "split"] = "one"
    at: str | None = Field(default=None, pattern=MOMENT_PATTERN)
    against: str | None = Field(default=None, pattern=MOMENT_PATTERN)
    side: Literal["a", "b", "union"] = "b"
    key: str = Field(default="", max_length=1536)
