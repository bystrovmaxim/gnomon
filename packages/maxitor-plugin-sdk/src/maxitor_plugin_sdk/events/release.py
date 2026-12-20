"""Immutable release evidence shared by the CLI, installer and lifecycle checks."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from maxitor_plugin_sdk.events.projection import canonical


@dataclass(frozen=True)
class Release:
    """The wheel hash pins an exact build, even when its public contract is unchanged."""

    producer: str
    version: str
    digest: str
    evidence: bytes
    short_name: str = ""

    @classmethod
    def of(cls, contract: Mapping[str, Any], digest: str, *, short_name: str = "") -> "Release":
        return cls(contract["producer"], contract["version"], digest, canonical(contract), short_name)

    @property
    def contract(self) -> dict[str, Any]:
        data: dict[str, Any] = json.loads(self.evidence)
        return data
