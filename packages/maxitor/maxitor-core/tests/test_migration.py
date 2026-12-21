# packages/maxitor/maxitor-core/tests/test_migration.py
"""The core's migrations keep the constitution's rules, and the migrator runs them in order under their schemas."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from maxitor.core.migrate import MIGRATIONS, MigrationChangedError, apply_migrations
from maxitor.core.schemas import CoreSchemas, identifier
from maxitor.core.storage.migrations_storage import MigrationsStorage

from aoa.action_machine.resources.postgres import PostgresStorage
from tests.recording_database import recording_pool

FILES = sorted(MIGRATIONS.glob("*/*.sql"))
BOOTSTRAP = Path(MIGRATIONS).parent / "bootstrap.sql"


def _tables(sql: str) -> dict[str, list[str]]:
    """Each CREATE TABLE of ``sql`` with its column names."""
    tables: dict[str, list[str]] = {}
    for match in re.finditer(r'CREATE TABLE ("?\w+"?) \((.*?)\n\);', sql, re.S):
        columns = []
        for line in match.group(2).splitlines():
            word = line.strip().split(" ")[0]
            if word and word.upper() not in {"PRIMARY", "CONSTRAINT", "FOREIGN", "EXCLUDE", "UNIQUE", "CHECK"}:
                columns.append(word)
        tables[match.group(1)] = columns
    return tables


def test_there_are_migrations_for_every_schema() -> None:
    assert {path.parent.name for path in FILES} == {"platform", "organization", "plugins"}


@pytest.mark.parametrize("path", FILES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_every_table_and_column_is_described(path: Path) -> None:
    sql = path.read_text(encoding="utf-8")
    for table, columns in _tables(sql).items():
        assert f"COMMENT ON TABLE {table} IS" in sql, table
        for column in columns:
            assert f"COMMENT ON COLUMN {table}.{column} IS" in sql, f"{table}.{column}"


@pytest.mark.parametrize("path", FILES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_no_default_no_cascade_no_schema(path: Path) -> None:
    sql = path.read_text(encoding="utf-8")
    code = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
    assert " DEFAULT " not in code.upper()
    assert "CASCADE" not in code.upper()
    # A COMMENT names table.column, and the table organization shares its name with its schema: skip comments.
    statements = "\n".join(line for line in code.splitlines() if not line.lstrip().startswith("COMMENT ON"))
    assert not re.search(r"\b(platform|organization|plugins|extensions|public)\.\w", statements), "a name says its schema"


@pytest.mark.parametrize("path", FILES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_every_column_states_its_nullability(path: Path) -> None:
    sql = path.read_text(encoding="utf-8")
    for match in re.finditer(r"CREATE TABLE \"?\w+\"? \((.*?)\n\);", sql, re.S):
        for line in match.group(1).splitlines():
            word = line.strip().split(" ")[0]
            if (
                not word
                or word.upper() in {"PRIMARY", "CONSTRAINT", "FOREIGN", "EXCLUDE", "UNIQUE", "CHECK"}
                or line.strip().startswith(("EXCLUDE", "id WITH"))
            ):
                continue
            if "GENERATED ALWAYS" in line:
                continue
            assert "NOT NULL" in line or " NULL" in line, line


def test_the_password_hash_is_never_versioned() -> None:
    sql = (MIGRATIONS / "platform" / "0001_platform.sql").read_text(encoding="utf-8")
    assert "password_hash" not in _tables(sql)["sign_in_versions"]
    assert "password_hash" in _tables(sql)["sign_in"]


def test_bootstrap_closes_public_and_makes_the_role() -> None:
    sql = BOOTSTRAP.read_text(encoding="utf-8")
    assert "REVOKE ALL ON SCHEMA public FROM PUBLIC" in sql
    assert "NOSUPERUSER NOCREATEDB NOCREATEROLE" in sql
    assert "CREATE SCHEMA platform AUTHORIZATION maxitor_core" in sql
    assert "CREATE SCHEMA organization AUTHORIZATION maxitor_core" in sql
    assert "btree_gist SCHEMA extensions" in sql
    assert "PASSWORD :'core_password'" in sql


def test_bootstrap_makes_the_installer_and_the_plugins_group() -> None:
    sql = BOOTSTRAP.read_text(encoding="utf-8")
    assert "CREATE ROLE maxitor_installer LOGIN NOSUPERUSER NOCREATEDB CREATEROLE PASSWORD :'installer_password'" in sql
    assert "GRANT CREATE ON DATABASE %I TO maxitor_installer" in sql
    assert "CREATE ROLE maxitor_plugin NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE" in sql
    assert "GRANT maxitor_plugin TO maxitor_installer WITH ADMIN OPTION" in sql
    assert "CREATE SCHEMA plugins AUTHORIZATION maxitor_core" in sql
    # The core's everyday role never gets to create a role or a schema in the database.
    assert "CREATE ROLE maxitor_core LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE" in sql
    assert "TO maxitor_core;" not in sql.split("GRANT CREATE ON DATABASE")[1].split("\n")[0]


def test_the_installer_may_write_only_the_schema_plugins() -> None:
    sql = (MIGRATIONS / "plugins" / "0001_plugins.sql").read_text(encoding="utf-8")
    grants = [line for line in sql.splitlines() if line.startswith("GRANT")]
    assert "GRANT USAGE ON SCHEMA plugins TO maxitor_installer;" in grants
    assert "GRANT SELECT ON organization_versions, user_versions, boundary_versions, boundary_user_versions TO maxitor_installer;" in grants
    assert not any("DELETE" in line for line in grants)


def test_one_live_row_per_organization_and_plugin() -> None:
    sql = (MIGRATIONS / "plugins" / "0001_plugins.sql").read_text(encoding="utf-8")
    assert "CREATE UNIQUE INDEX organization_plugin_one_live ON organization_plugin (organization_id, plugin_id) WHERE state <> 'removed';" in sql


def test_a_user_is_active_or_blocked_and_stays_one_per_organization_and_account() -> None:
    sql = "".join(f.read_text(encoding="utf-8") for f in sorted((MIGRATIONS / "organization").glob("*.sql")))
    assert "CONSTRAINT user_status CHECK (status IN ('active', 'blocked', 'removed'))" in sql
    assert "DROP CONSTRAINT user_once_per_account" not in sql


def test_identifier_quotes() -> None:
    assert identifier("organization") == '"organization"'
    assert identifier('we"ird') == '"we""ird"'
    with pytest.raises(ValueError):
        identifier("")


async def test_the_migrator_runs_platform_then_organization_under_their_schemas() -> None:
    def answer(query: str, params: tuple[Any, ...]) -> Any:
        return []

    pool, connection = recording_pool(answer)
    storage = MigrationsStorage(pool=pool)
    ran = await apply_migrations(storage, CoreSchemas())
    assert ran == [
        "platform/0001_platform.sql",
        "platform/0002_account_place.sql",
        "platform/0003_enabled_extensions.sql",
        "platform/0004_event_service_keys.sql",
        "organization/0001_organization.sql",
        "organization/0002_plugin_functions.sql",
        "organization/0003_organization_clock.sql",
        "organization/0004_invitations.sql",
        "organization/0005_job_title.sql",
        "plugins/0001_plugins.sql",
        "plugins/0002_plugin_processes.sql",
        "plugins/0003_plugin_nodes.sql",
        "plugins/0004_plugin_node_no_controls.sql",
        "plugins/0005_plugin_build.sql",
        "plugins/0006_frontend_generation.sql",
        "plugins/0007_page_gives_history.sql",
        "plugins/0008_a_node_opens.sql",
        "plugins/0009_enabled_extensions_view.sql",
        "plugins/0010_plugin_extension_requirements.sql",
        "plugins/0011_event_registry.sql",
        "plugins/0012_journal_approval.sql",
        "plugins/0013_plugin_optional_dependencies.sql",
        "plugins/0014_plugin_event_periods.sql",
        "plugins/0015_plugin_references.sql",
        "plugins/0016_plugin_removal.sql",
    ]
    paths = [q for q in connection.queries() if q.startswith("SET LOCAL search_path")]
    assert paths == (
        ['SET LOCAL search_path TO "platform", "extensions"'] * 5
        + ['SET LOCAL search_path TO "organization", "platform", "extensions"'] * 5
        + ['SET LOCAL search_path TO "plugins", "organization", "platform", "extensions"'] * 16
    )
    recorded = [params for query, params in connection.statements if query.startswith("INSERT INTO migration")]
    assert [name for name, _digest in recorded] == ran


async def test_an_edited_migration_stops_the_run() -> None:
    def answer(query: str, params: tuple[Any, ...]) -> Any:
        if query.startswith("SELECT name, sha256 FROM migration"):
            return [{"name": "platform/0001_platform.sql", "sha256": "an older digest"}]
        return []

    pool, _connection = recording_pool(answer)
    with pytest.raises(MigrationChangedError):
        await apply_migrations(MigrationsStorage(pool=pool), CoreSchemas())


def test_storage_is_a_postgres_storage() -> None:
    assert issubclass(MigrationsStorage, PostgresStorage)


def test_the_plugins_functions_run_as_their_owner_for_the_plugins_group_only() -> None:
    sql = (MIGRATIONS / "organization" / "0002_plugin_functions.sql").read_text(encoding="utf-8")
    created = re.findall(r"CREATE FUNCTION (\w+)\(", sql)
    assert created == ["change_time", "watermark", "is_member", "member_organization", "member_name"]
    for header in re.findall(r"CREATE FUNCTION .*?AS \$\$", sql, re.S):
        assert "SECURITY DEFINER SET search_path = " in header, header
    statements = " ".join(sql.split())
    assert "REVOKE ALL ON FUNCTION change_time(uuid), watermark(uuid), is_member(uuid, uuid), member_organization(text, uuid), member_name(uuid, uuid, timestamptz) FROM PUBLIC;" in statements
    assert "GRANT EXECUTE ON FUNCTION change_time(uuid), watermark(uuid), is_member(uuid, uuid), member_organization(text, uuid), member_name(uuid, uuid, timestamptz) TO maxitor_plugin;" in statements
    grants = [line for line in sql.splitlines() if line.startswith("GRANT")]
    assert not any("SELECT" in line or "INSERT" in line for line in grants)
    assert "status = 'active'" in sql


def test_removal_scope_model_and_snapshot_agree() -> None:
    from maxitor.core.plugins.entities import (
        OrganizationPluginCoreEntity,
        PluginRemovalScopeCoreEntity,
        PluginVersionCoreEntity,
    )
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import REGISTRY_ENTITIES
    from schema.plugins.plugin_removal_scopes import plugin_removal_scopes as table
    from sqlalchemy import Text

    from tests.schema_parity import assert_parity

    links = {"installation": "organization_plugin_id", "plugin_version": "plugin_version_id"}
    model = PluginRemovalScopeCoreEntity
    assert model in REGISTRY_ENTITIES
    assert "AccountCoreEntity" in str(OrganizationPluginCoreEntity.model_fields["author"].annotation)
    assert_parity(model, table, references=links)
    for name, parent in (("installation", OrganizationPluginCoreEntity), ("plugin_version", PluginVersionCoreEntity)):
        forward = model.model_fields[name]
        inverse = parent.model_fields["removal_scopes"]
        assert forward.is_required() and "AssociationOne" in str(forward.annotation)
        assert forward.metadata[0].field_name == "removal_scopes"
        assert inverse.metadata[0].field_name == name and "AssociationMany" in str(inverse.annotation)
    assert {tuple(key.column_keys): tuple(elem.target_fullname for elem in key.elements)
            for key in table.foreign_key_constraints} == {
        ("organization_id", "organization_plugin_id"): (
            "plugins.organization_plugin.organization_id", "plugins.organization_plugin.id",
        ),
        ("plugin_version_id",): ("plugins.plugin_version.id",),
    }
    assert all(fk.ondelete == fk.onupdate == "NO ACTION" for fk in table.foreign_key_constraints)
    assert all(c.default is c.server_default is None for c in table.c)
    assert all(i.info["description"] for i in table.indexes)
    assert any(i.unique and list(i.columns.keys()) == ["organization_id", *links.values()] for i in table.indexes)
    altered = table.to_metadata(type(table.metadata)(schema="plugins"))
    altered.c.created_at.type = Text()
    with pytest.raises(AssertionError, match="created_at"):
        assert_parity(model, altered, references=links)
    with pytest.raises(AssertionError, match="installation"):
        assert_parity(model, table, references={"plugin_version": "plugin_version_id"})


def test_removal_status_separates_an_unread_count_from_verified_zero() -> None:
    from uuid import uuid4

    from maxitor.core.datamodel.plugins.plugin_removal_status_core_entity import PluginRemovalStatusCoreEntity
    from maxitor.core.plugins.entities import PluginRemovalScopeCoreEntity
    from pydantic import ValidationError

    from aoa.action_machine.domain.exceptions import FieldNotLoadedError

    with pytest.raises(FieldNotLoadedError):
        _ = PluginRemovalScopeCoreEntity.partial(id=uuid4()).installation
    identity = uuid4()
    unknown = PluginRemovalStatusCoreEntity(id=identity, available=False, remaining=None)
    empty = PluginRemovalStatusCoreEntity(id=identity, available=True, remaining=0)
    assert unknown.remaining is None and empty.remaining == 0
    for available, remaining in ((False, 0), (True, None), (True, -1)):
        with pytest.raises(ValidationError):
            PluginRemovalStatusCoreEntity(id=identity, available=available, remaining=remaining)


def test_removal_sql_matches_the_offline_snapshot_and_scopes_access() -> None:
    from schema.build import compile_schema

    sql = compile_schema()["plugin_removal"]
    assert sql == (MIGRATIONS / "plugins/0016_plugin_removal.sql").read_text()
    assert "GRANT SELECT ON plugin_removal_scopes TO maxitor_installer" in sql
    assert "GRANT EXECUTE ON FUNCTION %I.plugin_write_selection(uuid) TO maxitor_plugin" in sql
    assert "REVOKE ALL ON FUNCTION %I.plugin_write_selection(uuid) FROM PUBLIC" in sql
    schemas = CoreSchemas(plugins="registry_94", organization="teams_94")
    assert schemas.search_path("plugins").startswith('"registry_94", "teams_94"')


async def test_removal_registry_shares_one_transaction_and_returns_linked_entities() -> None:
    from datetime import UTC, datetime
    from uuid import uuid4

    from maxitor.core.plugins.entities import OrganizationPluginCoreEntity, PluginRemovalScopeCoreEntity
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper

    from aoa.action_machine.domain import AssociationOne
    from aoa.action_machine.domain.exceptions import FieldNotLoadedError
    from aoa.action_machine.exceptions.transaction_prohibited_error import TransactionProhibitedError

    org, installation, plugin, version, actor = (uuid4() for _ in range(5))
    at = datetime.now(UTC)
    scope = PluginRemovalScopeCoreEntity(
        id=uuid4(), organization_id=org,
        installation=AssociationOne(id=str(installation)), plugin_version=AssociationOne(id=str(version)),
        wheel_digest="a" * 64, layout_digest="b" * 64, created_at=at, updated_at=None,
    )

    def answer(sql: str, values: tuple[Any, ...]) -> Any:
        assert values == (org, installation)
        if "FROM plugin_removal_scopes" in sql:
            return [dict(id=scope.id, organization_id=org, organization_plugin_id=installation, plugin_version_id=version,
                         wheel_digest=scope.wheel_digest, layout_digest=scope.layout_digest, created_at=at, updated_at=None)]
        row = dict(id=str(installation), organization_id=str(org), plugin_id=str(plugin), plugin_version_id=str(version),
                   state="disabled", installed_by=str(actor), created_at=at, updated_at=None)
        if "FROM organization_plugin_versions" in sql:
            return [dict(row, valid_from_at=at, valid_to_at=None, operation="disable", author_id=str(actor))]
        assert "FROM organization_plugin " in sql and "organization_id=$1" in sql and "id=$2" in sql
        return row

    pool, connection = recording_pool(answer)
    owner = PluginRegistryStorage(pool=pool)
    await owner.open()
    try:
        await owner.begin()
        child = PluginRegistryStorageWrapper(PluginRegistryStorageWrapper(owner))
        current = await child.removal_installation(org, installation)
        assert isinstance(current, OrganizationPluginCoreEntity) and current.state.current_state == "disabled"
        with pytest.raises(FieldNotLoadedError):
            _ = current.operation
        history, = await child.installation_intervals(org, installation)
        assert history.valid_from_at == at and history.valid_to_at is None and history.operation == "disable"
        assert history.author is not None and history.author.id == str(actor)
        await child.insert_removal_scope(scope)
        assert connection.statements[-1][1] == (scope.id, org, installation, version, "a" * 64, "b" * 64, at)
        stored, = await child.removal_scopes(org, installation)
        assert isinstance(stored, PluginRemovalScopeCoreEntity)
        assert stored.installation.id == str(installation) and stored.plugin_version.id == str(version)
        with pytest.raises(TransactionProhibitedError):
            await child.commit()
        assert connection.is_in_transaction()
    finally:
        if connection.is_in_transaction():
            await owner.rollback()
        await owner.close()
    assert connection.queries()[-1] == "ROLLBACK"
