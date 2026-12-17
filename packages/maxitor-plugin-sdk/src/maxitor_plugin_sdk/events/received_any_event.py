"""A wildcard preserves every validated public JSON field."""

from typing import Literal

from pydantic import Field, JsonValue

from maxitor_plugin_sdk.events.delivery import Delivery


class ReceivedAnyEvent(Delivery):
    """Only an event-name wildcard selects this envelope."""

    envelope_kind: Literal["any"]
    fields: dict[str, JsonValue] = Field(json_schema_extra={"additionalProperties": True})
