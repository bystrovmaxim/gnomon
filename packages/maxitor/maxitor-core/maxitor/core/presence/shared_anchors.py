"""Resolve a card identity through the data owner's read boundary for this viewer."""

from datetime import UTC, datetime
from typing import Any, Literal, Self
from urllib.parse import parse_qs

import httpx
from maxitor.core.plugins.organization_tree import roles_of
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from pydantic import BaseModel, ConfigDict, Field, model_validator

Pane = Literal["one", "a", "b"]


class DialogFields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    email: str | None = Field(default=None, max_length=254)
    job_title: str | None = Field(alias="jobTitle", default=None, max_length=160)
    administrator: bool | None = None
    policy: Literal["any_user", "administrators"] | None = None


class CardAnchor(BaseModel):
    model_config = ConfigDict(extra="forbid")
    anchor: str = Field(min_length=1, max_length=200, pattern=r"^[a-zA-Z0-9_.:-]+$")
    kind: Literal["card", "tooltip", "dialog"]
    fields: DialogFields | None = None

    @model_validator(mode="after")
    def check_dialog_fields(self) -> Self:
        if self.fields is None:
            return self
        allowed = {"dialog:invite": {"email", "job_title", "administrator"}, "dialog:invitation-policy": {"policy"}}
        keys = {"job_title"} if self.anchor.startswith("users:") else allowed.get(self.anchor, set())
        if self.kind != "dialog" or not self.fields.model_fields_set <= keys:
            raise ValueError("fields must belong to this shared dialog")
        return self


async def readable_cards(
    store: PluginsStorage,
    tokens: PluginTokensController,
    member: dict[str, Any],
    account: str,
    session: str,
    page: str,
    query: str,
    cards: dict[str, dict[str, str]],
) -> dict[str, dict[str, str]]:
    """Check only the displayed comparison side. Missing grants and unsupported plugins suppress the card."""
    result = {}
    fields = parse_qs(query)
    halves = fields.get("mode") == ["side_by_side"] and bool(fields.get("from"))
    for pane, card in cards.items():
        if (pane in ("a", "b")) != halves:
            continue
        at = fields.get("from" if pane == "a" else "at", [None])[0]
        moments = [at]
        # Diff includes removed records from its earlier snapshot. Each A/B pane has only its own records.
        if fields.get("mode") == ["diff"] and fields.get("from"):
            moments.append(fields["from"][0])
        if card["kind"] == "dialog" and card["anchor"].startswith("dialog:"):
            if member["is_admin"] and not at and not halves and await _page_dialog(store, member["id"], page, card["anchor"]):
                result[pane] = card
            continue
        for selected in moments:
            try:
                if await _readable_at(store, tokens, member, account, session, page, fields, card["anchor"], selected):
                    result[pane] = card
                    break
            except (httpx.HTTPError, ValueError, TypeError, AttributeError):
                break
    return result


async def _page_dialog(store: PluginsStorage, organization: str, page: str, anchor: str) -> bool:
    if page == "/core/settings/users":
        return anchor == "dialog:invite"
    if page == "/core/settings/organization":
        return anchor in ("dialog:invitation-policy", "dialog:confirm-invitation-policy")
    if page == "/core/settings/plugins":
        if anchor in ("dialog:private-release", "dialog:private-upload"):
            return True
        return await _plugin_dialog(store, organization, anchor)
    return False


async def _plugin_dialog(store: PluginsStorage, organization: str, anchor: str) -> bool:
    """An offered version has no installation. A saved dialog must still belong to the same live row."""
    kind, _, subject = anchor.removeprefix("dialog:").partition(":")
    passport, separator, installation = subject.partition(":")
    if not passport or kind not in ("details", "install", "disable", "enable", "retry", "needed"):
        return False
    row = await store.plugin_for(organization, passport)
    if row is None:
        return False
    if row["row_id"] is None:
        return not installation and ((kind == "install" and not separator) or (kind == "details" and bool(separator)))
    if installation != row["row_id"] or row["row_state"] in ("removing", "removed"):
        return False
    return kind == "details" or row["row_state"] == {
        "disable": "enabled", "needed": "enabled", "enable": "disabled", "retry": "failed",
    }.get(kind)


async def _readable_at(
    store: PluginsStorage,
    tokens: PluginTokensController,
    member: dict[str, Any],
    account: str,
    session: str,
    page: str,
    fields: dict[str, list[str]],
    anchor: str,
    at: str | None,
) -> bool:
    moment = datetime.fromisoformat(at) if at else datetime.now(UTC)
    if moment.tzinfo is None or moment > datetime.now(UTC):
        return False
    owner, _, path = page.lstrip("/").partition("/")
    if owner == "core":
        section = path.removeprefix("settings/")
        if section == "users" and fields.get("tab", [""])[0] in ("invitations", "history"):
            section = "invitations"
        prefix, _, key = anchor.partition(":")
        if (
            not member["is_admin"]
            or not path.startswith("settings/")
            or prefix != section
            or section not in ("users", "invitations", "organization", "plugins")
        ):
            return False
        rows = await store.administration_snapshot(member["id"], section, moment)
        record, sep, field = key.partition(":")
        return any(str(row["id"]) == record and (
            not sep or (field in row and field not in {"id", "title", "changed_at", "author"})
        ) for row in rows)
    target = await store.pass_target(member["code"], account, owner, "backend")
    if not target or not target["address"]:
        return False
    token = tokens.issue(
        target["passport_id"],
        account,
        session,
        member["code"],
        roles_of(target["is_admin"]),
        datetime.now(UTC),
    )
    async with httpx.AsyncClient(trust_env=False, timeout=2) as client:
        response = await client.get(
            f"{target['address']}/p/{owner}/api/{member['code']}/follow-anchor",
            params={
                "page": "/" + path,
                "anchor": anchor,
                **({"at": moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")} if at else {}),
            },
            headers={"authorization": f"Bearer {token}"},
        )
    return response.status_code == 200 and response.json().get("readable") is True
