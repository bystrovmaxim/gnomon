"""Convert one reviewed release into relational rows in its existing marketplace transaction."""

from collections.abc import Iterator, Mapping
from datetime import datetime
from hashlib import sha256
from typing import Any
from uuid import uuid4

from maxitor_plugin_sdk.events.projection import canonical

type Row = tuple[str, dict[str, Any]]


def declaration_rows(
    version: str, passport: Mapping[str, Any], contract: Mapping[str, Any] | None, at: datetime
) -> Iterator[Row]:
    """Assign ids before writing child rows and use one instant for the entire review."""
    events = passport.get("events", {})
    if contract is None:
        if events:
            raise ValueError(f"{version}: missing event contract")
        return

    def row(**fields: Any) -> dict[str, Any]:
        return {"id": str(uuid4()), **fields, "created_at": at, "updated_at": None}

    catalog = contract["catalog"]
    if contract["capture"]:
        yield (
            "plugin_event_captures",
            row(plugin_version_id=version, capture_format=1, catalog_digest=sha256(canonical(catalog)).hexdigest()),
        )
    for name, event in sorted(catalog.items()):
        payload = canonical(event["payload"])
        record = row(
            plugin_version_id=version,
            name=name.split(":", 1)[1],
            payload_schema=payload.decode(),
            schema_digest=sha256(payload).hexdigest(),
        )
        yield "plugin_event_types", record
        for pair in event["pairs"]:
            yield (
                "plugin_event_offers",
                row(plugin_event_type_id=record["id"], channel_code=pair["channel"], level_code=pair["level"]),
            )
    # Persist every declaration in passport order, independently of present writer compatibility.
    for ordinal, selection in enumerate(events.get("receives", [])):
        path = selection["receiver"]
        record = row(
            plugin_version_id=version,
            ordinal=ordinal,
            writer_key=selection["from"],
            receiver=path,
            receiver_schema=canonical(contract["receivers"][path]).decode(),
            any_event=selection["events"] == "any",
            any_channel=selection["channels"] == "any",
            any_level=selection["levels"] == "any",
        )
        yield "plugin_event_subscriptions", record
        for key, table, column in (
            ("events", "names", "name"),
            ("channels", "channels", "channel_code"),
            ("levels", "levels", "level_code"),
        ):
            if selection[key] != "any":
                for value in selection[key]:
                    yield f"plugin_event_{table}", row(plugin_event_subscription_id=record["id"], **{column: value})
    if "journal" in events:
        path = events["journal"]["receiver"]
        yield (
            "plugin_event_journals",
            row(
                plugin_version_id=version,
                scope="organization",
                receiver=path,
                receiver_schema=canonical(contract["receivers"][path]).decode(),
            ),
        )
