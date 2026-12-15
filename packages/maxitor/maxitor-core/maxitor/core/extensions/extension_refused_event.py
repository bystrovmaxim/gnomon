# packages/maxitor/maxitor-core/maxitor/core/extensions/extension_refused_event.py
"""A safe, typed account of a binding or socket refusal."""

from pydantic import Field

from aoa.action_machine.model.base_event import BaseEvent


class ExtensionRefusedEvent(BaseEvent):
    """The host refused a connection or call. Input and output values never enter the event."""

    stage: str = Field(description="The stage at which the core refused access")
    extension_id: str = Field(description="The extension claiming access")
    socket: str = Field(description="The named socket, or an empty string for the binding itself")
    reason: str = Field(description="A stable refusal code")
