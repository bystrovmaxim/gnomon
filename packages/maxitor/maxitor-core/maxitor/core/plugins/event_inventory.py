"""Reconstruct reviewed event inputs under the same transaction guard as release selection."""

import json
from collections.abc import Mapping, Sequence
from hashlib import sha256
from typing import Any

from maxitor_plugin_sdk.compat import within
from maxitor_plugin_sdk.core_target import CoreTarget
from maxitor_plugin_sdk.events.inventory import checked_writers
from maxitor_plugin_sdk.events.journal_policy import DISTRIBUTION
from maxitor_plugin_sdk.events.release import Release
from maxitor_plugin_sdk.events.subscription import check_subscriptions

type Document = dict[str, Any]


def inventory_sql(namespace: str = "") -> str:
    """Read one consistent snapshot, including legacy versions without any declaration rows."""
    prefix = namespace + "." if namespace else ""
    return f"""
    SELECT v.id::text AS version_id, v.sha256, v.version, v.core_range, p.passport_id, p.name,
      EXISTS (SELECT 1 FROM {prefix}organization_plugin op WHERE op.plugin_version_id = v.id
              AND op.state IN ('enabled','disabled')) AS installed,
      json_build_object(
        'dependencies', (SELECT json_agg(json_build_object('id', d.passport_id, 'version', d.version_range))
                         FROM {prefix}plugin_dependency d WHERE d.plugin_version_id = v.id),
        'catalog', (SELECT json_agg(json_build_object('name', t.name, 'payload', t.payload_schema,
                     'digest', t.schema_digest, 'pairs', (SELECT json_agg(json_build_object(
                       'channel', o.channel_code, 'level', o.level_code) ORDER BY o.channel_code, o.level_code)
                       FROM {prefix}plugin_event_offers o WHERE o.plugin_event_type_id = t.id)))
                    FROM {prefix}plugin_event_types t WHERE t.plugin_version_id = v.id),
        'capture', EXISTS (SELECT 1 FROM {prefix}plugin_event_captures c WHERE c.plugin_version_id = v.id),
        'rules', (SELECT json_agg(json_build_object(
                   'from', s.writer_key, 'receiver', s.receiver, 'schema', s.receiver_schema,
                   'events', CASE WHEN s.any_event THEN to_json('any'::text) ELSE
                     (SELECT json_agg(n.name) FROM {prefix}plugin_event_names n
                       WHERE n.plugin_event_subscription_id = s.id) END,
                   'channels', CASE WHEN s.any_channel THEN to_json('any'::text) ELSE
                     (SELECT json_agg(c.channel_code) FROM {prefix}plugin_event_channels c
                       WHERE c.plugin_event_subscription_id = s.id) END,
                   'levels', CASE WHEN s.any_level THEN to_json('any'::text) ELSE
                     (SELECT json_agg(l.level_code) FROM {prefix}plugin_event_levels l
                       WHERE l.plugin_event_subscription_id = s.id) END) ORDER BY s.ordinal)
                  FROM {prefix}plugin_event_subscriptions s WHERE s.plugin_version_id = v.id),
        'journal', (SELECT json_build_object('receiver', j.receiver, 'scope', j.scope, 'schema', j.receiver_schema)
                    FROM {prefix}plugin_event_journals j WHERE j.plugin_version_id = v.id)
      )::text AS declarations
    FROM {prefix}plugin_version v
    JOIN {prefix}plugin p ON p.id = v.plugin_id
    WHERE v.state = 'active' OR EXISTS (SELECT 1 FROM {prefix}organization_plugin op
          WHERE op.plugin_version_id = v.id AND op.state IN ('enabled','disabled'))
    ORDER BY p.passport_id, v.version
    """


def _saved(row: Mapping[str, Any]) -> tuple[Document, Document, Release]:
    data = json.loads(row["declarations"])
    events = {}
    for item in data["catalog"] or []:
        name = f"{row['passport_id']}:{item['name']}"
        if sha256(item["payload"].encode()).hexdigest() != item["digest"]:
            raise ValueError(f"{name} {row['version']}: payload schema digest mismatch")
        if item["pairs"]:
            events[name] = {
                "qualified_name": name,
                "organization": "address",
                "payload": json.loads(item["payload"]),
                "pairs": item["pairs"],
            }
    writer = Release.of(
        {"producer": row["passport_id"], "version": row["version"], "events": events, "capture": data["capture"]},
        row["sha256"],
    )
    rules = data["rules"] or []
    journal = data["journal"]
    declarations = {}
    bindings = {}
    for rule in rules + ([journal] if journal else []):
        bindings[rule["receiver"]] = json.loads(rule.pop("schema"))
    if rules:
        declarations["receives"] = rules
    if journal:
        declarations["journal"] = journal
    passport = {
        "id": row["passport_id"],
        "name": row["name"],
        "version": row["version"],
        "requires": {"maxitor": row["core_range"]},
        "dependencies": data["dependencies"] or [],
        "events": declarations,
    }
    return passport, bindings, writer


def review_inventory(
    rows: Sequence[Mapping[str, Any]],
    target: CoreTarget,
    *,
    candidate: Document | None = None,
    contract: Document | None = None,
    digest: str = "",
    distribution: str = "",
    version_id: str | None = None,
) -> None:
    """Review a draft and its dependents, one final admission or all installed subscribers on upgrade."""
    saved = [(_saved(row), row) for row in rows]
    writers = [entry[2] for entry, _ in saved]
    if target.writer:
        writers.append(target.writer)
    if candidate:
        evidence = contract or {
            "producer": candidate["id"],
            "version": candidate["version"],
            "events": {},
            "capture": False,
        }
        writers.append(Release.of(evidence, digest))
    checked = checked_writers(writers)
    if candidate:
        check_subscriptions(candidate, (contract or {}).get("receivers", {}), checked, distribution=distribution)
    if version_id and not any(row["version_id"] == version_id for _, row in saved):
        raise ValueError(f"version {version_id}: missing reviewed release")
    for (passport, bindings, _), row in saved:
        rules = passport["events"].get("receives", ())
        if candidate:
            affected = any(rule["from"] == candidate["id"] for rule in rules)
        else:
            affected = row["version_id"] == version_id if version_id else row["installed"]
        if affected and passport["events"] and not within(target.passport.version, row["core_range"]):
            raise ValueError(
                f"{row['passport_id']} {row['version']} requires.maxitor: incompatible core {target.passport.version}"
            )
        if affected and bindings:
            # The reserved distribution was checked when its immutable digest entered the registry.
            check_subscriptions(passport, bindings, checked, distribution=DISTRIBUTION)
