"""An ordinary delivery projected onto the receiver's declared payload."""

from typing import Literal

from pydantic import BaseModel

from maxitor_plugin_sdk.events.delivery import Delivery


class ReceivedEvent[E: BaseModel](Delivery):
    """The generic argument is a local, closed representation of the writer's event."""

    envelope_kind: Literal["named"]
    fields: E
