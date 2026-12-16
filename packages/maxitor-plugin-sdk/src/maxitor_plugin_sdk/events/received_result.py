"""Positive acknowledgement of a committed delivery."""

from typing import Literal

from pydantic import UUID7, Field

from aoa.action_machine.model import BaseResult


class ReceivedResult(BaseResult):
    id: UUID7 = Field(description="Committed event id")
    received: Literal[True] = Field(description="The effect was committed or already confirmed")
