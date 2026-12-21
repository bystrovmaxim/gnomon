"""Bounded, passive form previews scoped to a participating tab and its visible pane."""

import re
from typing import Any, Literal, Self
from urllib.parse import parse_qs

from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor.core.presence.live import Tab
from maxitor.core.presence.page_access import PageAccess, readable_page
from maxitor.core.presence.shared_anchors import readable_cards
from maxitor.core.presence.window_layout import Coordinate, WindowLayout
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

SECRET = re.compile(
    r"pass(?:word|code|phrase|wd)|(?:^|[^a-z])(?:pin|otp|totp|cvv|cvc|code|2fa|mfa)(?:$|[^a-z])"
    r"|verification|one.?time|secret|token|api.?key|парол|код|секрет", re.I,
)


class PreviewField(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["text", "textarea", "checkbox", "radio", "select"]
    label: str = Field(max_length=160)
    value: str = Field(max_length=10000)
    focus_scroll: list[Coordinate] | None = Field(alias="focusScroll", default=None, min_length=2, max_length=2)

    @model_validator(mode="after")
    def ordinary_field(self) -> Self:
        if self.focus_scroll is not None and self.kind not in ("text", "textarea"):
            raise ValueError("Only a text editor can have a focus offset")
        if SECRET.search(self.label):
            raise ValueError("Private field")
        return self


class Preview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["dialog", "menu", "editor", "fields"]
    title: str = Field(max_length=160)
    anchor: str | None = Field(default=None, max_length=200, pattern=r"^[a-zA-Z0-9_.:-]+$")
    fields: list[PreviewField] = Field(max_length=32)
    actions: list[str] = Field(max_length=80)
    layout: WindowLayout | None = None

    @model_validator(mode="after")
    def bounded_controls(self) -> Self:
        active = sum(field.focus_scroll is not None for field in self.fields)
        if active > 1 or (active and self.kind != "fields"):
            raise ValueError("Only one active editor is allowed in a local dialog")
        if self.layout:
            for box in self.layout.boxes:
                if box.field is not None and box.field >= len(self.fields):
                    raise ValueError("Missing control")
                if any(SECRET.search(label or "") for label in (box.title, box.text, box.placeholder)):
                    raise ValueError("Private caption")
        if any(len(action) > 100 or SECRET.search(action) for action in self.actions) or SECRET.search(self.title):
            raise ValueError("Unsupported preview")
        return self


PreviewPane = Literal["one", "a", "b", "header"]
PREVIEWS = TypeAdapter(dict[PreviewPane, Preview])


def _can_share_invitation(
    source: Tab, preview: Preview, origin: dict[str, Any], member: dict[str, Any]
) -> bool:
    """The shell can mirror only its native invitation form, when both sides can invite."""
    if preview.layout and any(box.kind != "native" for box in preview.layout.boxes):
        return False
    return (
        preview.kind == "fields"
        and not preview.anchor
        and source.shell.get("menu") == "invite"
        and all(person["is_admin"] or person.get("who_may_invite") == "any_user" for person in (origin, member))
    )


async def readable_previews(
    store: PluginsStorage,
    tokens: PluginTokensController,
    member: dict[str, Any],
    source: Tab,
    page: str,
    query: str,
    previews: dict[str, Preview],
    account: str,
    session: str,
    check: PageAccess | None,
) -> dict[str, dict[str, Any]]:
    """Page controls use the page grant. Record editors additionally require both record grants."""
    result: dict[str, Preview] = {}
    params = parse_qs(query)
    halves = params.get("mode") == ["side_by_side"] and bool(params.get("from"))
    origin = await store.organization_for(member["code"], source.account)
    if not origin or origin["id"] != member["id"]:
        return {}
    if await readable_page(check, origin, source.account, source.session, page, query) != page:
        return {}
    for pane, preview in previews.items():
        if pane == "header":
            if _can_share_invitation(source, preview, origin, member):
                result[pane] = preview
            continue
        if (pane in ("a", "b")) != halves:
            continue
        if preview.kind == "fields" and page.startswith("/core/"):
            if not (origin["is_admin"] and member["is_admin"]):
                continue
        if preview.anchor:
            cards = {pane: {"kind": "card", "anchor": preview.anchor}}
            granted = await readable_cards(store, tokens, origin, source.account, source.session, page, query, cards)
            if not await readable_cards(store, tokens, member, account, session, page, query, granted):
                continue
        result[pane] = preview
    return {side: preview.model_dump(exclude_none=True, by_alias=True) for side, preview in result.items()}
