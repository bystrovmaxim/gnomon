# packages/maxitor/maxitor-core/tests/test_plugins_storage.py
"""
PluginsStorage writes a row with its version under the right lock, names no schema, reads an organization's plugins
only by its organization, and shows a private plugin only to its owner; the lifecycles allow only their transitions.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

import pytest
from maxitor.core.plugins.entities import OrganizationPluginLifecycle, PluginLifecycle, PluginVersionLifecycle
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage, like_pattern

from tests.recording_database import RecordingConnection, recording_pool

MOMENT = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)
ORG = "0b9c2c8e-9a43-4d0e-8f3f-5d0f1b8b6a11"


def _storage() -> tuple[PluginsStorage, RecordingConnection]:
    def answer(query: str, params: tuple[Any, ...]) -> Any:
        if query.startswith("SELECT greatest"):
            return MOMENT
        if query.startswith("SELECT * FROM organization_plugin"):
            return {"organization_id": ORG, "id": "r1", "state": "enabled", "updated_at": MOMENT}
        return None

    pool, connection = recording_pool(answer)
    return PluginsStorage(pool=pool), connection


async def test_a_plugin_and_its_versions_change_under_the_plugins_lock() -> None:
    storage, connection = _storage()
    await storage.open()
    assert await storage.plugin_lock("p1") == MOMENT
    queries = connection.queries()
    assert connection.statements[0] == ("SELECT pg_advisory_xact_lock(hashtext($1))", ("plugin:p1",))
    assert "plugin_versions WHERE id = $1" in queries[1] and "plugin_version_versions WHERE plugin_id = $2" in queries[1]


async def test_the_organizations_lock_follows_its_plugins_too() -> None:
    storage, connection = _storage()
    await storage.open()
    await storage.organization_lock(ORG)
    assert connection.statements[0][1] == (f"organization:{ORG}",)
    assert "organization_plugin_versions" in connection.queries()[1]
    assert "user_versions" in connection.queries()[1]


async def test_insert_and_update_write_the_version_table() -> None:
    storage, connection = _storage()
    await storage.open()
    row = {
        "organization_id": ORG,
        "id": "r1",
        "plugin_id": "p1",
        "plugin_version_id": "v1",
        "state": "installing",
        "reason": None,
        "installed_by": "u1",
        "created_at": MOMENT,
        "updated_at": None,
    }
    await storage.insert("organization_plugin", row, MOMENT, "a1", "RequestInstallAction")
    await storage.update(
        "organization_plugin", {"organization_id": ORG, "id": "r1"}, {"state": "enabled"}, MOMENT, None, "Deploy"
    )
    q = connection.queries()
    assert q[0].startswith("INSERT INTO organization_plugin (organization_id, id, plugin_id")
    assert q[1].startswith("INSERT INTO organization_plugin_versions (organization_id, id, valid_from_at")
    assert q[2].startswith("UPDATE organization_plugin_versions SET valid_to_at")
    assert q[3] == "UPDATE organization_plugin SET state = $1 WHERE organization_id = $2 AND id = $3"


async def test_no_sql_names_a_schema_and_an_organizations_rows_name_it() -> None:
    storage, connection = _storage()
    await storage.open()
    await storage.installed(ORG, "")
    await storage.offered(ORG, "notes")
    await storage.private_pending(ORG, "")
    await storage.plugin_for(ORG, "run.aoa.maxitor.notes")
    await storage.live_states(ORG)
    await storage.enabled_dependents(ORG, "run.aoa.maxitor.notes")
    await storage.enabled_plugins(ORG)
    for query in connection.queries():
        assert not re.search(r"\b(platform|organization|plugins|extensions|public)\.\w", query), query
        assert "SELECT *" not in query and "o.*" not in query, query
        if "FROM organization_plugin op" in query or "JOIN organization_plugin op" in query:
            assert "op.organization_id = $1::text::uuid" in query, query
    # Every reading of the marketplace shows a private plugin only to its owner.
    offered = connection.queries()[1]
    assert "p.owner_organization_id IS NULL OR p.owner_organization_id = $1::text::uuid" in offered


def test_a_search_takes_its_wildcards_literally() -> None:
    assert like_pattern("") == ""
    assert like_pattern("  notes ") == "%notes%"
    assert like_pattern("50%_off\\") == "%50\\%\\_off\\\\%"


@pytest.mark.parametrize(
    ("lifecycle", "state", "targets"),
    [
        (PluginLifecycle, "listed", {"withdrawn"}),
        (PluginLifecycle, "withdrawn", {"listed"}),
        (PluginVersionLifecycle, "draft", {"active", "rejected"}),
        (PluginVersionLifecycle, "active", {"withdrawn"}),
        (PluginVersionLifecycle, "rejected", set()),
        (OrganizationPluginLifecycle, "installing", {"enabled", "failed"}),
        (OrganizationPluginLifecycle, "enabled", {"disabled", "removing"}),
        (OrganizationPluginLifecycle, "disabled", {"enabled", "removing"}),
        (OrganizationPluginLifecycle, "failed", {"installing", "removed"}),
        (OrganizationPluginLifecycle, "removing", {"removed"}),
        (OrganizationPluginLifecycle, "removed", set()),
    ],
)
def test_the_lifecycles_allow_only_their_transitions(lifecycle: Any, state: str, targets: set[str]) -> None:
    assert set(lifecycle(state).available_transitions) == targets


def test_the_domain_registers_every_plugin_event_once() -> None:
    names = {event.__name__ for event in PluginsDomain.events}
    assert len(PluginsDomain.events) == len(names) == 30
    assert {"PluginRemovalStartedEvent", "PluginRemovalResumedEvent", "PluginRemovedEvent"} <= names


def test_requirement_model_history_and_grants():
    from maxitor.core.datamodel.plugins.plugin_extension_requirement import PluginExtensionRequirementCoreEntity
    from maxitor.core.migrate import MIGRATIONS
    from maxitor.core.plugins.entities import PluginVersionCoreEntity
    from schema.build import compile_schema
    from schema.plugins.plugin_extension_requirement_versions import plugin_extension_requirement_versions as history
    from schema.plugins.plugin_extension_requirements import plugin_extension_requirements as table

    from tests.schema_parity import assert_parity

    assert_parity(PluginExtensionRequirementCoreEntity, table, references={"plugin_version": "plugin_version_id"})
    assert "extension_requirements" in PluginVersionCoreEntity.model_fields
    assert PluginVersionCoreEntity.model_fields["extension_requirements"].metadata[0].field_name == "plugin_version"
    assert {fk.target_fullname for fk in table.foreign_keys} == {"plugins.plugin_version.id"}
    assert set(table.c.keys()) <= set(history.c.keys())
    for column in table.c:
        assert history.c[column.name].nullable == column.nullable
        assert str(history.c[column.name].type) == str(column.type)
    assert PluginsStorage.versioned[table.name] == (history.name, ("id",))
    ddl = compile_schema()["plugin_requirements"]
    assert ddl == (MIGRATIONS / "plugins/0010_plugin_extension_requirements.sql").read_text()
    assert "UNIQUE (plugin_version_id, extension_key)" in ddl and "(extension_key)" in ddl
    assert "WHERE valid_to_at IS NULL" in ddl and "EXCLUDE USING gist" in ddl
    assert "enabled_extensions" not in ddl and "GRANT ALL" not in ddl and "maxitor_installer" in ddl
    assert "maxitor_plugin;" not in ddl


async def test_requirement_batch_preserves_versions_without_targets():
    rows = [
        dict(version_id=key, extension_key="probe", version_range=spec) for key, spec in (("v1", ">=1"), ("v2", "<1"))
    ]
    pool, db = recording_pool(lambda sql, args: rows)
    storage = PluginsStorage(pool=pool)
    await storage.open()
    try:
        assert not await storage.extension_requirements([])
        requirements = await storage.extension_requirements(["v1", "v2"])
        assert [(row.plugin_version.id, row.extension_key, row.version_range) for row in requirements] == [
            ("v1", "probe", ">=1"),
            ("v2", "probe", "<1"),
        ]
        (query,) = db.queries()
        assert "ANY(" in query and "enabled_extension" not in query
    finally:
        await storage.close()


def test_optional_schema_and_release_model_are_one_graph():
    from maxitor.core.datamodel.plugins.plugin_optional_dependency_core_entity import (
        PluginOptionalDependencyCoreEntity as Edge,
    )
    from maxitor.core.datamodel.plugins.plugin_version_core_entity import PluginVersionCoreEntity as Version
    from maxitor.core.datamodel.plugins.plugin_version_core_entity import PluginVersionLifecycle as Lifecycle
    from maxitor.core.migrate import MIGRATIONS
    from maxitor.core.plugins.entities import PluginVersionCoreEntity
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
    from schema.build import compile_schema
    from schema.plugins.plugin_optional_dependencies import plugin_optional_dependencies as table
    from schema.plugins.plugin_optional_dependency_versions import plugin_optional_dependency_versions as history

    from tests.schema_parity import assert_history, assert_parity

    assert Version is PluginVersionCoreEntity and Lifecycle is PluginVersionLifecycle
    assert_parity(Edge, table, references={"plugin_version": "plugin_version_id"})
    assert_history(table, history)
    assert {fk.target_fullname for fk in table.foreign_keys} == {"plugins.plugin_version.id"}
    assert Version.model_fields["optional_dependencies"].metadata[0].field_name == "plugin_version"
    assert Edge.model_fields["plugin_version"].metadata[0].field_name == "optional_dependencies"
    assert PluginRegistryStorage.versioned[table.name] == (history.name, ("id",))
    ddl = compile_schema()["plugin_optional_dependencies"]
    assert ddl == (MIGRATIONS / "plugins/0013_plugin_optional_dependencies.sql").read_text()
    assert "CASCADE" not in ddl
    for key in ("passport_id", "provider_name"):
        assert f"UNIQUE (plugin_version_id, {key})" in ddl
    assert "EXCLUDE USING gist" in ddl and "WHERE valid_to_at IS NULL" in ddl


@pytest.mark.parametrize("count", [0, 1, 3])
async def test_registry_uses_one_connection_and_typed_links_at_both_depths(count):
    from uuid import uuid4

    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper

    from aoa.action_machine.exceptions.transaction_prohibited_error import TransactionProhibitedError
    from aoa.action_machine.resources.postgres import PostgresPool, PostgresStorage
    from tests.recording_database import RecordingPool

    class Single(RecordingPool):
        calls = 0

        async def acquire(self, **kwargs):
            self.calls += 1
            assert self.calls == 1
            return await super().acquire(**kwargs)

    release = str(uuid4())
    edges = [
        dict(
            id=uuid4(),
            version_id=release,
            passport_id=f"test.p{i}",
            provider_name=f"p{i}",
            version_range=">=1",
            created_at=MOMENT,
            updated_at=None,
        )
        for i in range(count)
    ]

    def answer(query, _):
        if "FROM plugin_optional_dependencies" in query:
            return edges
        if "FROM plugin_version" in query:
            return [
                dict(
                    id=release,
                    plugin_id=ORG,
                    passport_id="test.a",
                    name="a",
                    title="A",
                    version="1.0.0",
                    sha256="b" * 64,
                    state="active",
                    core_range=">=4",
                    protected=False,
                )
            ]
        return []

    pool = Single(answer)
    assert PluginRegistryStorage.__bases__ == (PostgresStorage,)
    owner = PluginRegistryStorage(pool=PostgresPool(pool=pool))
    await owner.open()
    try:
        await owner.begin()
        child = owner
        for _ in range(2):
            assert child.get_wrapper_class() is PluginRegistryStorageWrapper
            child = child.get_wrapper_class()(child)
            for name in ("open", "begin", "commit", "rollback", "close"):
                with pytest.raises(TransactionProhibitedError):
                    await getattr(child, name)()
            (version,) = await child.releases([release])
            assert version.optional_dependencies.ids == tuple(e["id"] for e in edges)
            assert all(edge.plugin_version.id == release for edge in version.optional_dependencies.entities)
            assert not version.dependencies.ids and not version.nodes.ids
            with pytest.raises(AttributeError):
                _ = version.purl
        await owner.rollback()
    finally:
        await owner.close()
    assert pool.calls == 1 and pool.connection.queries()[-1] == "ROLLBACK"


def test_installer_graph_has_one_release_and_both_inverse_ends():
    import json
    import subprocess
    import sys

    graph = json.loads(subprocess.check_output([sys.executable, "-m", "maxitor.plugin_installer.build_graph"]))
    entities = [n["id"] for n in graph["nodes"] if n["type"] == "Entity"]
    (version,) = [key for key in entities if key.endswith(".PluginVersionCoreEntity")]
    (declaration,) = [key for key in entities if key.endswith(".PluginOptionalDependencyCoreEntity")]
    properties = {e["id"]: e["properties"] for e in graph["edges"]}
    for owner, name, target, inverse, count in (
        (version, "optional_dependencies", declaration, "plugin_version", "many"),
        (declaration, "plugin_version", version, "optional_dependencies", "one"),
    ):
        link = properties[f"{owner}|entity_relation|{name}"]
        assert link["inverse_entity_id"] == target and link["inverse_field"] == inverse
        assert link["cardinality"] == count and link["has_inverse"]
