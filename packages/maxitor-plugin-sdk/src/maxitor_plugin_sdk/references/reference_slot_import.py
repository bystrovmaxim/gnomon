"""One authoritative existing use read by the domain's isolated inventory action."""

from dataclasses import dataclass
from uuid import UUID

from maxitor_plugin_sdk.references.reference_body import ReferenceBody
from maxitor_plugin_sdk.references.reference_link_evidence import ReferenceLinkEvidence


@dataclass(frozen=True)
class ReferenceSlotImport:
    consumer: UUID
    owner: UUID
    owner_passport_id: str
    organization_code: str
    body: ReferenceBody

    def evidence(self) -> ReferenceLinkEvidence:
        b = self.body
        return ReferenceLinkEvidence(
            self.owner, self.consumer, b.source, b.target, b.relation, b.slot.id, b.slot.key, b.generation, b.operation_id,
        )
