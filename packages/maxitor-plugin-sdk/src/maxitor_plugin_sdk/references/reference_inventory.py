"""Held evidence returned by a reviewed backend to its private maintenance host."""

from dataclasses import dataclass
from uuid import UUID

from maxitor_plugin_sdk.references.reference_link_evidence import ReferenceLinkEvidence
from maxitor_plugin_sdk.references.reference_object import ReferenceObject
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant


@dataclass(frozen=True)
class ReferenceInventory:
    participant: ReferenceParticipant
    epoch: int
    operation_id: UUID
    targets: tuple[ReferenceObject, ...] = ()
    protections: tuple[ReferenceLinkEvidence, ...] = ()
    attachments: tuple[ReferenceLinkEvidence, ...] = ()
    pending_links: tuple[ReferenceLinkEvidence, ...] = ()
    live: tuple[UUID, ...] = ()
    pending: tuple[UUID, ...] = ()
    terminal: tuple[UUID, ...] = ()
    releases: tuple[UUID, ...] = ()
    history: str = ""
    pending_generations: tuple[tuple[UUID, UUID], ...] = ()
