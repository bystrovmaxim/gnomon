"""Compare the version registry to the domain and exercise its write boundary."""

from datetime import UTC, datetime
from uuid import uuid4

from maxitor.core import migrate
from maxitor.core.plugins.event_registry import declaration_rows
from maxitor.core.plugins.storage.plugins_storage import PLUGIN_VERSIONED
from schema.build import compile_schema
from schema.plugins.event_registry import HISTORIES, TABLES

from tests.schema_parity import assert_parity


def test_snapshot_parity_and_rights():
    from maxitor.core.plugins import entities

    ddl = compile_schema()["event_registry"]
    assert ddl == (migrate.MIGRATIONS / "plugins/0011_event_registry.sql").read_text()
    assert (
        compile_schema()["journal_approval"] == (migrate.MIGRATIONS / "plugins/0012_journal_approval.sql").read_text()
    )
    assert "ON DELETE CASCADE" not in ddl
    for table, history in zip(TABLES, HISTORIES, strict=True):
        assert table.c.id.default is None
        assert list(table.c.keys())[-2:] == ["created_at", "updated_at"]
        assert all(column.comment for column in table.c)
        assert all(column.comment for column in history.c)
        assert PLUGIN_VERSIONED[table.name] == (history.name, ("id",))
        assert set(table.c.keys()) <= set(history.c.keys())
        assert "valid_during" in history.c
        mapping = {
            "plugin_event_offers": (
                entities.PluginEventOfferCoreEntity,
                {"plugin_event_type": "plugin_event_type_id", "channel": "channel_code", "level": "level_code"},
                (),
            ),
            "organization_journal_grants": (
                entities.OrganizationJournalGrantCoreEntity,
                {"plugin_version": "plugin_version_id", "organization_plugin": "organization_plugin_id"},
                (),
            ),
            "plugin_event_types": (
                entities.PluginEventTypeCoreEntity,
                {"plugin_version": "plugin_version_id"},
                ("offers",),
            ),
            "plugin_event_subscriptions": (
                entities.PluginEventSubscriptionCoreEntity,
                {"plugin_version": "plugin_version_id"},
                ("names", "channels", "levels"),
            ),
            "plugin_event_captures": (
                entities.PluginEventCaptureCoreEntity,
                {"plugin_version": "plugin_version_id"},
                (),
            ),
            "plugin_event_journals": (
                entities.PluginEventJournalCoreEntity,
                {"plugin_version": "plugin_version_id"},
                (),
            ),
            "plugin_event_names": (
                entities.PluginEventNameCoreEntity,
                {"plugin_event_subscription": "plugin_event_subscription_id"},
                (),
            ),
        }
        if table.name in mapping:
            model, links, inverse = mapping[table.name]
            assert_parity(model, table, references=links, inverse=inverse)
    assert ddl.count("EXCLUDE USING gist") == len(TABLES) == 9
    assert "WHERE ended_at IS NULL" in ddl


def test_code_tables_and_installer_permissions():
    ddl = compile_schema()["event_registry"]
    for code in ("channel", "level"):
        table = next(t for t in TABLES if t.name == f"plugin_event_{code}s")
        fields = {"id", "plugin_event_subscription_id", f"{code}_code", "created_at", "updated_at"}
        assert set(table.c.keys()) == fields
        link = next(iter(table.c[f"{code}_code"].foreign_keys))
        assert link.target_fullname == f"plugins.{code}_codes.code"
    grants = [line for line in ddl.splitlines() if line.startswith("GRANT")]
    assert len(grants) == 9 and all(
        "organization_journal" not in line and "UPDATE" not in line and "maxitor_plugin;" not in line for line in grants
    )


def test_wildcards_and_legacy_coverage():
    version = str(uuid4())
    at = datetime.now(UTC)
    assert list(declaration_rows(version, {}, None, at)) == []
    path = "/events/test"
    subscription = {"from": "core", "events": "any", "channels": ["business"], "levels": ["info"], "receiver": path}
    passport = {"events": {"receives": [subscription]}}
    contract = {"catalog": {}, "capture": False, "receivers": {path: {"envelope": {}}}}
    rows = dict(declaration_rows(version, passport, contract, at))
    assert set(rows) == {"plugin_event_subscriptions", "plugin_event_channels", "plugin_event_levels"}
    sub = rows["plugin_event_subscriptions"]
    assert sub["any_event"] and not sub["any_channel"] and sub["ordinal"] == 0
    assert rows["plugin_event_levels"]["plugin_event_subscription_id"] == sub["id"]
    assert rows["plugin_event_channels"]["channel_code"] == "business"
    assert all(row["created_at"] == at for row in rows.values())
    assert "plugin_event_captures" in dict(declaration_rows(version, passport, {**contract, "capture": True}, at))
