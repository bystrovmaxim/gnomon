"""A protected journal entry carries metadata and only a reviewed title projection."""

from typing import Self

from pydantic import model_validator

from maxitor_plugin_sdk.events.delivery import Delivery
from maxitor_plugin_sdk.events.item_detail import ItemDetail


class JournalEvent(Delivery):
    detail: ItemDetail | None = None

    @model_validator(mode="after")
    def reviewed_detail(self) -> Self:
        if self.detail is not None:
            expected = "ItemAddedEvent" if self.detail.old_title is None else "ItemRenamedEvent"
            if (self.writer, self.event, self.channel, self.level) != (
                "io.github.bystrovmaxim.notes",expected,"business","info"
            ):
                raise ValueError("unapproved journal detail")
        return self
