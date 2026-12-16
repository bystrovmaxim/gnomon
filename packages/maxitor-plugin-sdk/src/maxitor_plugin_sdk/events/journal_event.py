"""The approved journal receives plugin data separately from the verified delivery identity."""

from typing import Annotated, Self

from pydantic import JsonValue, WithJsonSchema, model_validator

from maxitor_plugin_sdk.events.delivery import Delivery

# Keep the envelope closed. The writer's own schema validates the contents of this JSON object.
JournalFields = Annotated[dict[str, JsonValue], WithJsonSchema({"type": "object", "additionalProperties": True})]


class JournalEvent(Delivery):
    fields: JournalFields | None = None

    @model_validator(mode="after")
    def plugin_fields_only(self) -> Self:
        if self.writer == "core" and self.fields is not None:
            raise ValueError("core journal entries contain metadata only")
        return self
