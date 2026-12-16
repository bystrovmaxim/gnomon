"""Closed event reason vocabulary."""

from maxitor_events.events_domain import EventsDomain
from pydantic import Field

from aoa.action_machine.domain import BaseEnumEntity, value
from aoa.action_machine.intents.entity import entity


@entity(description="Closed event reason dictionary.", domain=EventsDomain)
class ReasonEnumEntity(BaseEnumEntity):
    is_obsolete: bool = Field(description="Whether new records must stop using this code.")

    INVALID_RECORD = value(code="invalid_record", display_name="Invalid record", is_obsolete=False)
    INVALID_TIMESTAMP = value(code="invalid_timestamp", display_name="Invalid timestamp", is_obsolete=False)
    UNKNOWN_ORGANIZATION = value(code="unknown_organization", display_name="Unknown organization", is_obsolete=False)
    WRITER_DISABLED = value(code="writer_disabled", display_name="Writer disabled", is_obsolete=False)
    UNDECLARED_EVENT = value(code="undeclared_event", display_name="Undeclared event", is_obsolete=False)
    INVALID_PAYLOAD = value(code="invalid_payload", display_name="Invalid payload", is_obsolete=False)
    IDENTITY_CONFLICT = value(code="identity_conflict", display_name="Identity conflict", is_obsolete=False)
