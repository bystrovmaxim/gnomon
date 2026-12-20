"""The common immutable portion of a consumer generation and its owner protection."""

from dataclasses import dataclass
from uuid import UUID

from maxitor_plugin_sdk.references.reference_object import ReferenceObject


@dataclass(frozen=True)
class ReferenceLinkEvidence:
    owner: UUID
    consumer: UUID
    source: ReferenceObject
    target: ReferenceObject
    relation: str
    slot_id: UUID
    slot_key: str
    generation: UUID
    operation: UUID
