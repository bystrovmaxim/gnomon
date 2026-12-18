"""Resolve only enabled sources in this organization. Keep review separate from approval."""

from importlib.metadata import version
from typing import Any
from uuid import uuid4

from maxitor.core.plugins.actions.inspect_plugin_change_action import InspectResult
from maxitor.core.plugins.event_preview_schema import EventPreviewSchema
from maxitor.core.plugins.event_source_schema import EventSourceSchema
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor.core.plugins.subscription_schema import SubscriptionSchema
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from maxitor_plugin_sdk.events.subscription import select_input


def subscription_preview(rule: dict[str, Any], offers: list[tuple[str, str, str]]) -> SubscriptionSchema:
    selectors = {k: ["any"] if rule[k] == "any" else sorted(rule[k]) for k in ("events", "channels", "levels")}
    return SubscriptionSchema(
        writer=rule["from"],
        receiver=rule["receiver"],
        events=selectors["events"],
        channels=selectors["channels"],
        levels=selectors["levels"],
        sensitive=bool(set(selectors["channels"]) & {"any", "debug", "security", "compliance"}),
        future=any("any" in dimension for dimension in selectors.values()),
        matches=["/".join(triple) for triple in sorted(set(offers)) if select_input([rule], rule["from"], *triple)],
    )


async def source_coverage(store: PluginsStorage | PluginRegistryStorage, organization: str) -> list[EventSourceSchema]:
    sources = [EventSourceSchema(writer="core", version=version("maxitor"), capture=True)]
    for source in await store.event_sources(organization):
        if source.plugin.entity:
            sources.append(
                EventSourceSchema(
                    writer=source.plugin.entity.passport_id,
                    version=source.version,
                    capture=bool(source.event_captures.ids),
                )
            )
    return sources


async def event_preview(
    store: PluginsStorage | PluginRegistryStorage,
    organization: str,
    found: dict[str, Any],
    tokens: PluginTokensController,
    principal: tuple[str, str, str],
    extension: str | None,
    installation: str | None = None,
    inspection: InspectResult | None = None,
) -> EventPreviewSchema:
    journal = found["passport_id"] == JOURNAL_ID
    preview = []
    sources = []
    previous = None
    if journal:
        previous = await store.last_journal_grant(organization)
        sources = await source_coverage(store, organization)
    else:
        active = {
            row.plugin.entity.passport_id: row.id
            for row in await store.event_sources(organization)
            if row.plugin.entity
        }
        offers: dict[str, list[tuple[str, str, str]]] = {}
        for rule in await store.event_rules(found["version_id"], None):
            writer = rule.writer_key
            if writer not in offers:
                if writer == "core":
                    release = select_core(version("maxitor")).writer
                    events = release.contract["events"] if release else {}
                    offers[writer] = [
                        (name.split(":", 1)[-1], p["channel"], p["level"])
                        for name, event in events.items()
                        for p in event["pairs"]
                    ]
                elif writer in active:
                    offers[writer] = [
                        (row.plugin_event_type.entity.name, str(row.channel.id), str(row.level.id))
                        for row in await store.public_offers(active[writer])
                        if row.plugin_event_type.entity
                    ]
                else:
                    offers[writer] = []
            preview.append(subscription_preview(rule.declaration(), offers[writer]))
    generation = str(previous.generation) if previous and previous.ended_at is None else None
    target = found["row_id"] or installation or str(uuid4())
    result = EventPreviewSchema(
        subscriptions=sorted(preview, key=lambda p: p.writer),
        journal=journal,
        sources=sources,
        installation=target,
        version_id=found["version_id"],
        generation=generation,
        review="",
        effects=inspection.effects if inspection else (),
    )
    if journal and principal[2]:
        proof = tokens.review_proof(
            [
                principal,
                inspection.review if inspection else None,
                {None: "install", "disabled": "enable", "failed": "retry"}.get(found["row_state"], "grant"),
                organization,
                found["row_state"],
                found["sha256"],
                extension,
                str(previous.generation) if previous else None,
                result.model_dump(mode="json"),
            ]
        )
        return result.model_copy(update={"review": proof})
    return result
