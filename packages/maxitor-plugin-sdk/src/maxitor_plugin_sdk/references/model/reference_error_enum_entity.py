"""Closed dictionary of consumer error codes."""

from pydantic import Field

from aoa.action_machine.domain import BaseEnumEntity, value
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain


@entity(description="Reference error recorded by the consumer", domain=ReferencesDomain)
class ReferenceErrorEnumEntity(BaseEnumEntity):
    is_obsolete: bool = Field(description="Whether new records must stop using the code")

    OWNER_UNAVAILABLE = value(code="owner_unavailable", display_name="Owner unavailable", is_obsolete=False)
    ACCESS_DENIED = value(code="access_denied", display_name="Access denied", is_obsolete=False)
    REFERENCE_SLOT_CONFLICT = value(code="reference_slot_conflict", display_name="Reference slot conflict", is_obsolete=False)
    REFERENCE_CONFLICT = value(code="reference_conflict", display_name="Reference conflict", is_obsolete=False)
    TARGET_UNAVAILABLE = value(code="target_unavailable", display_name="Target unavailable", is_obsolete=False)
    EVIDENCE_MISSING = value(code="evidence_missing", display_name="Evidence missing", is_obsolete=False)
    INTERRUPTED = value(code="interrupted", display_name="Interrupted", is_obsolete=False)
