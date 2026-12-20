"""Observe release history, database permissions and selected plugin identities independently of the installer."""

from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage

from tests.test_plugins_check import MOMENT, VERSION


def assert_declaration(connection, kind, fields):
    """Compare the row and its first history entry inside the same transaction."""
    queries = connection.queries()
    rows = []
    for suffix in ("s", "_versions"):
        prefix = f"INSERT INTO plugin_reference_{kind}{suffix} ("
        (index,) = [i for i, q in enumerate(queries) if q.startswith(prefix)]
        assert queries.index("BEGIN") < index < queries.index("COMMIT")
        sql, values = connection.statements[index]
        rows.append(dict(zip(sql.removeprefix(prefix).partition(")")[0].split(", "), values, strict=True)))
    current, history = rows
    expected = fields | {"plugin_version_id": VERSION, "contract_version": 1, "created_at": MOMENT}
    assert expected.items() <= current.items()
    assert current.items() <= history.items()
    assert history["valid_from_at"] == MOMENT and history["valid_to_at"] is None


def assert_publication_lock(world, evidence, outcome):
    """The review cannot publish a plugin before checking local owner distributions under the inventory lock."""
    statements = world.connection.statements
    (lookup,) = [i for i, (query, _) in enumerate(statements) if "p.passport_id = ANY(" in query]
    assert any(args == ("plugins:event-inventory",) for _, args in statements[:lookup])
    assert statements[-1] == ("SELECT pg_advisory_unlock(hashtext($1))", (f"check:{VERSION}",))
    if outcome == "rejected":
        assert statements[lookup + 1][0] == "ROLLBACK"
        assert not world.updates("plugin")
        assert not any(query.startswith("INSERT INTO plugin_reference_") for query, _ in statements)
        if evidence == "visible":
            assert "must be installed separately" in world.updates("plugin_version")[-1][1][1]


def assert_schema_mapping(sql, model, table, history, fields):
    """The release relation, composite uniqueness, history and installer privileges are part of the migration."""
    from maxitor.core.plugins.entities import PluginVersionCoreEntity
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import REGISTRY_ENTITIES
    from sqlalchemy import UniqueConstraint

    from tests.schema_parity import assert_history, assert_parity

    assert model in REGISTRY_ENTITIES
    assert_parity(model, table, references={"plugin_version": "plugin_version_id"})
    assert_history(table, history)
    name = table.name.removeprefix("plugin_")
    assert name in PluginVersionCoreEntity.model_fields
    assert PluginRegistryStorage.versioned[table.name] == (history.name, ("id",))
    assert [key.target_fullname for key in table.foreign_keys] == ["plugins.plugin_version.id"]
    assert any(isinstance(c, UniqueConstraint) and list(c.columns.keys()) == fields for c in table.constraints)
    assert any(index.unique and index.dialect_options["postgresql"]["where"] is not None for index in history.indexes)
    pair = f"{table.name}, {history.name}"
    assert f"GRANT SELECT, INSERT ON {pair} TO maxitor_installer;" in sql
    assert f"REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON {pair} FROM CURRENT_USER;" in sql


async def assert_one_release_lookup(wrapper, db, owner, consumer, replacement):
    """Both roles and an older release with no declarations are returned in one query."""
    versions = await wrapper.releases([owner, consumer, replacement])
    assert len([sql for sql in db.queries() if "plugin_reference_" in sql]) == 1
    target, use, legacy = versions
    assert target.reference_targets.entities[0].plugin_version.id == owner
    assert use.reference_uses.entities[0].plugin_version.id == consumer
    assert legacy.reference_targets.is_loaded and not legacy.reference_targets.ids


def assert_calendar_installation(site, tab, owner, optional, owner_first):
    """Require a fresh plan after an absent required owner returns. Optional consumers can start disconnected."""
    from tests.test_plugins_marketplace import _preview

    plan = _preview(site, tab, "org.calendar", "install").json()
    assert plan["current_reference_uses"] == []
    assert plan["reference_uses"][0]["reason"] == ("connected" if owner_first else "missing")
    if not owner_first and not optional:
        assert plan["blocked"] == ["org.catalog"] and not plan["review"]
        owner["state"] = "enabled"
        plan = _preview(site, tab, "org.calendar", "install").json()
    assert plan["review"] and not plan["blocked"]
    result = site.client.post("/api/v1/plugins/install", headers=tab, json=dict(
        code="atlas", passport_id="org.calendar", review=plan["review"]
    ))
    assert result.is_success, result.text
    site.plugins.set_state(owner["organization_id"], "org.calendar", "enabled")
    if not owner_first and optional:
        unavailable = site.client.get("/api/v1/organizations/atlas/plugins/org.calendar").json()
        assert unavailable["reference_uses"][0]["reason"] == "missing"
        owner["state"] = "enabled"


def assert_connected_details(site, owner, optional):
    """The same connected use must appear in both the owner and the consumer details."""
    path = "/api/v1/organizations/atlas/plugins/org."
    details = site.client.get(path + "catalog").json()
    assert details["reference_targets"] == ["item"] and details["reference_installation"] == owner["id"]
    assert {row["consumer"] for row in details["reference_uses"]} == {"org.board", "org.projects", "org.calendar"}
    use, = site.client.get(path + "calendar").json()["reference_uses"]
    assert use["reason"] == "connected" and use["optional"] is optional and use in details["reference_uses"]
