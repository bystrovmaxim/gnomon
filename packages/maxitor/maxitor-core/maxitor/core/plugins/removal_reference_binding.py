"""Installer-local binding for a reference participant and its guarded admission epoch."""

from dataclasses import dataclass

from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant


@dataclass(frozen=True)
class RemovalReferenceBinding:
    participant: ReferenceParticipant
    namespace: str | None
    epoch: int
