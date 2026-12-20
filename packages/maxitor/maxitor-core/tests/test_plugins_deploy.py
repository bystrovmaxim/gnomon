# packages/maxitor/maxitor-core/tests/test_plugins_deploy.py
"""
Deploying a version: one transaction that builds the user, the schema, the tables and the rights and enables the
plugin; the plain password reaches no statement, only the version's environment file; a failure at any step leaves
nothing and records the reason; a version already deployed is not built again; a row another installer holds is
left alone; a version whose frontend has no built build for the running core version is not deployed, and the
install fails with the build's error.
"""

from __future__ import annotations

import io
import stat
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from maxitor.core.plugins.actions.deploy_and_install_action import DeployAndInstallAction, DeployParams
from maxitor.core.plugins.frontend_builder import core_version
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_runtime_storage import RUNTIME_CONNECTION_KEY, PluginRuntimeStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage

from aoa.action_machine.context.context import Context
from aoa.action_machine.context.user_info import UserInfo
from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.resources.postgres import PostgresPool
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from tests.recording_database import RecordingConnection

MOMENT = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)
ORG = "0b9c2c8e-9a43-4d0e-8f3f-5d0f1b8b6a11"
ROW = "6f1d6b70-2a0b-4b61-9a3e-0a6e9a0f7c22"
VERSION = "9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d"
INSTALLER = Context(user=UserInfo(user_id="plugin-installer", roles=(InstallerRole,)))

PASSPORT = """passport: 3
id: run.aoa.maxitor.notes
name: notes
title: Notes
sdk: 1
version: 0.4.0
database:
  schema: maxitor_notes/schema.yaml
  foreign_keys: maxitor_notes/foreign-keys.yaml
frontend:
  source: maxitor_notes/web
  navigation: maxitor_notes/navigation.yaml
"""
SCHEMA = """schema: 1
tables:
  note:
    description: A note.
    columns:
      writer_id: {type: uuid, nullable: false, description: The user who wrote it.}
      body: {type: text, nullable: false, description: The text.}
"""
KEYS = """foreign_keys:
  - from: { table: note, columns: [organization_id, writer_id] }
    to:   { schema: core, table: user, columns: [organization_id, id] }
"""


def wheel(files: dict[str, str] | None = None) -> bytes:
    """A plugin wheel of the template's shape, as bytes."""
    contents = {
        "maxitor_notes-0.4.0.dist-info/METADATA": "Metadata-Version: 2.1\nName: maxitor-notes\nVersion: 0.4.0\nRequires-Dist: maxitor-plugin-sdk>=1,<2\n",
        "maxitor_notes/maxitor-plugin.yaml": PASSPORT,
        "maxitor_notes/schema.yaml": SCHEMA,
        "maxitor_notes/foreign-keys.yaml": KEYS,
        "maxitor_notes/navigation.yaml": "navigation: 3\n",
    } | (files or {})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in contents.items():
            archive.writestr(name, text)
    return buffer.getvalue()


class FailingConnection(RecordingConnection):
    """A recording connection whose statement containing ``fail_on`` raises, as the database would."""

    def __init__(self, answer: Any, fail_on: str | None) -> None:
        super().__init__(answer)
        self.fail_on = fail_on

    async def fetchrow(self, query, *params):
        if self.fail_on and self.fail_on in query:
            self.statements.append((query, params))
            raise RuntimeError(f"the database refused: {self.fail_on}")
        return await super().fetchrow(query, *params)

    async def execute(self, query: str, *params: Any) -> str:
        if self.fail_on and self.fail_on in query:
            self.statements.append((query, params))
            raise RuntimeError(f"the database refused: {self.fail_on}")
        return await super().execute(query, *params)


class Pool:
    def __init__(self, connection: RecordingConnection) -> None:
        self.connection = connection

    async def acquire(self, *, timeout: float | None = None) -> RecordingConnection:
        return self.connection

    async def release(self, connection: RecordingConnection) -> None:
        return None

    async def close(self) -> None:
        return None


class World:
    """The installer's connections over a recording database, a wheel store and a runtime directory."""

    def __init__(
        self,
        tmp: Path,
        *,
        deployed: str | None = None,
        claimed: bool = True,
        fail_on: str | None = None,
        build: dict[str, Any] | str | None = "built",
    ) -> None:
        self.store = WheelStorage(tmp / "wheels")
        self.sha = self.store.put(wheel())
        self.runtime = PluginRuntimeStorage(tmp / "runtime", "postgresql://maxitor_installer:secret@db.local:5432/maxitor")
        self.deployed, self.claimed = deployed, claimed
        # The installer's build of the version's frontend for the running core version: built unless a test says.
        self.build = (
            {"id": "b1", "version_id": VERSION, "core_version": core_version(), "state": "built",
             "image": "maxitor-plugin/notes_0_4_0-frontend:aaaaaaaaaaaa", "error": None, "started_at": MOMENT, "finished_at": MOMENT}
            if build == "built"
            else build
        )
        self.connection = FailingConnection(self.answer, fail_on)

    def periods(self):
        return [
            dict(
                id=ROW,
                organization_id=ORG,
                plugin_id="p1",
                plugin_version_id=VERSION,
                state="installing",
                since=MOMENT,
                created_at=MOMENT,
                updated_at=None,
            )
        ]

    def releases(self):
        return [
            dict(
                id=VERSION,
                plugin_id="p1",
                passport_id="run.aoa.maxitor.notes",
                name="notes",
                title="Notes",
                version="0.4.0",
                state="active",
                core_range=">=4,<5",
                sha256=self.sha,
                protected=False,
            )
        ]

    def answer(self, query: str, params: tuple[Any, ...]) -> Any:
        if "AS registry_period" in query:
            return self.periods()
        if "AS protected" in query:
            return self.releases()
        if query.startswith("SELECT pg_try_advisory_xact_lock"):
            return self.claimed
        if query.startswith("SELECT greatest"):
            return MOMENT
        if "FROM organization_plugin op JOIN plugin p" in query and "op.id = $2" in query:
            return {"id": ROW, "organization_id": ORG, "state": "installing", "plugin_id": "p1", "version_id": VERSION,
                    "passport_id": "run.aoa.maxitor.notes", "version": "0.4.0", "schema_name": self.deployed, "database_user": None}
        if "FROM plugin_version v JOIN plugin p" in query:
            return {"id": VERSION, "plugin_id": "p1", "version": "0.4.0", "purl": "pkg:pypi/maxitor-notes@0.4.0",
                    "sha256": self.sha, "state": "active", "reason": None, "core_range": ">=4,<5",
                    "schema_name": self.deployed, "database_user": None, "passport_id": "run.aoa.maxitor.notes",
                    "name": "notes", "title": "Notes", "owner_organization_id": None}
        if "FROM plugin_build" in query:
            return self.build
        if query.startswith("UPDATE ") and " RETURNING " in query:
            return {"id": VERSION, "organization_id": ORG, "state": "enabled", "updated_at": MOMENT}
        return None

    async def run(self) -> str:
        storage = PluginRegistryStorage(pool=PostgresPool(pool=Pool(self.connection)),selection_link=getattr(self,"selection_link",None))
        await storage.open()
        machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
        result = await machine.run(
            INSTALLER,
            DeployAndInstallAction(),
            DeployParams(organization_id=ORG, row_id=ROW),
            {REGISTRY: storage, WHEELS_CONNECTION_KEY: self.store, RUNTIME_CONNECTION_KEY: self.runtime},
        )
        await storage.close()
        return str(result.state)

    def queries(self) -> list[str]:
        return self.connection.queries()

    def env(self) -> Path:
        return self.runtime.env_path("notes_0_4_0")


async def test_a_first_install_builds_the_version_in_one_transaction(tmp_path: Path) -> None:
    world = World(tmp_path)
    assert await world.run() == "enabled"
    q = world.queries()
    begin, commit = q.index("BEGIN"), q.index("COMMIT")
    assert q.count("BEGIN") == 1 and "ROLLBACK" not in q
    inside = q[begin:commit]
    assert any(s.startswith('CREATE ROLE "plg_notes_0_4_0" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE INHERIT CONNECTION LIMIT 20 PASSWORD \'SCRAM-SHA-256$4096:') for s in inside)
    assert 'GRANT maxitor_plugin TO "plg_notes_0_4_0"' in inside
    assert 'CREATE SCHEMA "notes_0_4_0"' in inside
    assert any(s.startswith('CREATE TABLE "note" (') for s in inside)
    assert any(s.startswith('CREATE TABLE "note_versions" (') for s in inside)
    assert any(s.startswith('ALTER TABLE "note" ADD CONSTRAINT "xfk_') and 'REFERENCES "organization"."user" ("organization_id", "id")' in s for s in inside)
    assert 'GRANT USAGE ON SCHEMA "notes_0_4_0" TO "plg_notes_0_4_0"' in inside
    assert 'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA "notes_0_4_0" TO "plg_notes_0_4_0"' in inside
    assert inside.index('CREATE SCHEMA "notes_0_4_0"') < next(i for i, s in enumerate(inside) if s.startswith("UPDATE plugin_version SET"))
    assert any(s.startswith("UPDATE organization_plugin SET state = $1") for s in inside)
    assert not any(s.startswith(("GRANT CREATE", "GRANT ALL", "ALTER DEFAULT PRIVILEGES")) for s in q)


async def test_the_password_goes_only_into_the_environment_file(tmp_path: Path) -> None:
    world = World(tmp_path)
    await world.run()
    env = world.env().read_text(encoding="utf-8")
    assert stat.S_IMODE(world.env().stat().st_mode) == 0o600
    dsn = next(line for line in env.splitlines() if line.startswith("MAXITOR_PLUGIN_DSN="))
    password = dsn.split("plg_notes_0_4_0:")[1].split("@")[0]
    assert len(password) >= 40 and dsn.endswith("@db.local:5432/maxitor")
    for query, params in world.connection.statements:
        assert password not in query and all(password not in str(p) for p in params)
    assert "secret" not in env  # the installer's own password stays its own


@pytest.mark.parametrize("step", ['CREATE ROLE', 'CREATE SCHEMA', 'CREATE TABLE "note_versions"', 'ADD CONSTRAINT "xfk_', "GRANT SELECT", "UPDATE plugin_version SET"])
async def test_a_failure_at_any_step_leaves_nothing_and_records_why(tmp_path: Path, step: str) -> None:
    world = World(tmp_path, fail_on=step)
    assert await world.run() == "failed"
    q = world.queries()
    assert q.count("BEGIN") == 2 and q.count("ROLLBACK") == 1 and q.count("COMMIT") == 1
    failed = [p for s, p in world.connection.statements if s.startswith("UPDATE organization_plugin SET state = $1")]
    assert failed and failed[-1][0] == "failed" and step in failed[-1][1]
    assert not world.env().exists()


async def test_a_version_already_deployed_is_not_built_again(tmp_path: Path) -> None:
    world = World(tmp_path, deployed="notes_0_4_0")
    assert await world.run() == "enabled"
    q = world.queries()
    assert not any(s.startswith(("CREATE ROLE", "CREATE SCHEMA", "CREATE TABLE", "UPDATE plugin_version")) for s in q)
    assert any(s.startswith("UPDATE organization_plugin SET state = $1") for s in q)
    assert not world.env().exists()


async def test_a_row_another_installer_holds_is_left_alone(tmp_path: Path) -> None:
    world = World(tmp_path, claimed=False)
    assert await world.run() == "busy"
    assert not any(s.startswith(("CREATE", "UPDATE")) for s in world.queries())


async def test_a_key_to_a_dependency_is_refused_before_any_sql(tmp_path: Path) -> None:
    world = World(tmp_path)
    world.store = WheelStorage(tmp_path / "other")
    world.sha = world.store.put(wheel({"maxitor_notes/foreign-keys.yaml": KEYS.replace("schema: core, table: user", "schema: tags, table: tag")}))
    assert await world.run() == "failed"
    assert not any(s.startswith(("CREATE ROLE", "CREATE SCHEMA")) for s in world.queries())


@pytest.mark.parametrize(
    ("build", "reason"),
    [
        (None, "the frontend is not built for the core {core}"),
        ({"state": "building", "error": None}, "the frontend is not built for the core {core}"),
        ({"state": "failed", "error": "./app/page.tsx:3:7 Type error: Cannot find name 'x'."},
         "the frontend could not be built for the core {core}: ./app/page.tsx:3:7 Type error: Cannot find name 'x'."),
    ],
)
async def test_a_version_without_a_built_frontend_is_not_deployed_and_the_install_says_why(
    tmp_path: Path, build: dict[str, Any] | None, reason: str
) -> None:
    world = World(tmp_path, build=None if build is None else {"id": "b1", "version_id": VERSION, "core_version": core_version(), **build})
    assert await world.run() == "failed"
    assert not any(s.startswith(("CREATE ROLE", "CREATE SCHEMA", "UPDATE plugin_version")) for s in world.queries())
    failed = [p for s, p in world.connection.statements if s.startswith("UPDATE organization_plugin SET state = $1")]
    assert failed[-1][:2] == ("failed", reason.format(core=core_version()))
    assert not world.env().exists()

@pytest.mark.parametrize("state", ["enabled", "failed", "removed"])
async def test_stale_worker_never_updates_completed_row(tmp_path, state):
    site = World(tmp_path)

    def answer(sql, args):
        row = site.answer(sql, args)
        if "op.id = $2" in sql and site.connection.is_in_transaction():
            row["state"] = state
        return row

    site.connection.answer = answer
    assert await site.run() == "gone"
    assert not site.env().exists() and not any(q.startswith(("CREATE", "UPDATE")) for q in site.queries())


async def test_failed_worker_reclaims_before_reporting(tmp_path):
    site = World(tmp_path, fail_on="CREATE SCHEMA")

    def answer(sql, args):
        row = site.answer(sql, args)
        if "op.id = $2" in sql and "ROLLBACK" in site.queries():
            row["state"] = "enabled"
        return row

    site.connection.answer = answer
    assert await site.run() == "gone"
    assert not any(q.startswith("UPDATE organization_plugin SET") for q in site.queries())


async def test_storage_free_deployment_has_only_a_service_key(tmp_path: Path) -> None:
    world = World(tmp_path)
    passport = PASSPORT[:PASSPORT.index("database:")] + PASSPORT[PASSPORT.index("frontend:"):]
    world.sha = world.store.put(wheel({"maxitor_notes/maxitor-plugin.yaml": passport}))
    assert await world.run() == "enabled"
    assert not any(q.startswith(("CREATE SCHEMA","CREATE ROLE","CREATE TABLE")) for q in world.queries())
    assert [line.split("=")[0] for line in world.env().read_text().splitlines()]==["MAXITOR_PLUGIN_SERVICE_KEY"]


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("incoming", "failed"),
        ("missing_period", "failed"),
        ("disabled", "failed"),
        ("lost_provider", "failed"),
        ("same_second", "failed"),
        ("foreign_org", "failed"),
        ("wrong_owner", "failed"),
        ("missing_proof", "failed"),
        ("absent", "enabled"),
        ("connected", "enabled"),
        ("restored", "failed"),
    ],
)
async def test_activation_compares_the_pinned_attempt_in_both_directions(tmp_path, change, expected):
    from datetime import timedelta
    from uuid import uuid4

    site = World(tmp_path)
    other_id, other_version, other_plugin = (str(uuid4()) for _ in range(3))
    provider = dict(
        id=other_id,
        organization_id=ORG,
        plugin_id=other_plugin,
        plugin_version_id=other_version,
        state="disabled" if change == "disabled" else "enabled",
        since=MOMENT - timedelta(seconds=1),
    )
    if change == "foreign_org":
        provider["organization_id"] = str(uuid4())
    if change == "wrong_owner":
        provider["plugin_id"] = str(uuid4())
    protected = change in {"same_second", "missing_proof", "absent"}

    def answer(sql, args):
        if "FROM installing_approvals_view" in sql:
            assert site.connection.is_in_transaction()
            if change == "missing_proof" or ("AND same_generation" in sql and change == "same_second"):
                return []
            if change == "absent" and any(s in sql for s in ("AND approved_now", "AND approved_at_review")):
                return []
            return [dict(id=other_id, plugin_version_id=other_version, organization_id=ORG)]
        if "AS registry_period" in sql:
            if change == "missing_period":
                return []
            rows = site.periods()
            if (change == "incoming" and args[1]) or (change == "lost_provider" and not args[1]):
                return rows
            period = MOMENT + timedelta(microseconds=1) if change == "restored" and not args[1] else provider["since"]
            return [*rows, dict(provider, since=period, created_at=provider["since"], updated_at=period)]
        if "AS protected" in sql:
            return [
                *site.releases(),
                dict(
                    id=other_version,
                    plugin_id=other_plugin,
                    passport_id="io.test.peer",
                    title="Peer",
                    name="peer",
                    version="1.0.0",
                    state="active",
                    core_range=">=4",
                    sha256="a" * 64,
                    protected=protected,
                ),
            ]
        if "FROM plugin_dependency" in sql and change == "disabled":
            return [dict(id=str(uuid4()), version_id=VERSION, passport_id="io.test.peer", version_range=">=0")]
        if "FROM plugin_optional_dependencies" in sql and change != "disabled":
            incoming = change == "incoming"
            return [
                dict(
                    id=uuid4(),
                    version_id=other_version if incoming else VERSION,
                    passport_id="run.aoa.maxitor.notes" if incoming else "io.test.peer",
                    provider_name="notes" if incoming else "peer",
                    version_range=">=0",
                    created_at=MOMENT,
                    updated_at=None,
                )
            ]
        return site.answer(sql, args)

    site.connection.answer = answer
    assert await site.run() == expected
    if change == "connected":
        # Connecting a compatible peer must leave the installer's permissions and references unchanged.
        standalone = World(tmp_path / "standalone")
        assert await standalone.run() == "enabled"

        def grants_and_references(world):
            return [q for q in world.queries() if q.startswith(("GRANT ", "ALTER ROLE ")) or "REFERENCES " in q]

        actual = grants_and_references(site)
        assert any(q.startswith("GRANT SELECT") for q in actual)
        assert actual == grants_and_references(standalone)
    if expected == "failed":
        assert not site.env().exists()
        assert [
            p[0] for q, p in site.connection.statements if q.startswith("UPDATE organization_plugin SET state")
        ] == ["failed"]


async def test_deploy_opens_only_the_reviewed_optional_match_in_the_selection_transaction(tmp_path):
    import json
    from datetime import timedelta
    from uuid import uuid4

    from tests.test_event_admission import WRITER, _observer, _registry, writer

    site = World(tmp_path)
    installed, provider = str(uuid4()), str(uuid4())
    reader = _registry(_observer(optional=True), installed)
    source = _registry(writer(), VERSION)
    source.update(plugin_id="p1", sha256=site.sha)
    declaration = json.loads(reader["declarations"])
    (rule,) = declaration["rules"]
    (need,) = declaration["optional"]
    before = MOMENT - timedelta(seconds=1)

    def answer(sql, args):
        if "AS declarations" in sql:
            return [reader, source]
        if "AS registry_period" in sql:
            return [
                *site.periods(),
                dict(
                    id=provider,
                    organization_id=ORG,
                    plugin_id=reader["plugin_id"],
                    plugin_version_id=installed,
                    state="enabled",
                    since=before,
                    created_at=before,
                    updated_at=None,
                ),
            ]
        if "AS protected" in sql:
            return [
                *site.releases(),
                dict(
                    id=installed,
                    plugin_id=reader["plugin_id"],
                    passport_id=reader["passport_id"],
                    title="Observer",
                    name=reader["name"],
                    version=reader["version"],
                    state="active",
                    core_range=">=4",
                    sha256=reader["sha256"],
                    protected=False,
                    subscription_ids=[rule["id"]],
                    subscription_writers=[WRITER],
                ),
            ]
        if "FROM plugin_optional_dependencies" in sql:
            return [
                dict(
                    id=uuid4(),
                    version_id=installed,
                    passport_id=WRITER,
                    provider_name=need["name"],
                    version_range=need["version"],
                    created_at=before,
                    updated_at=None,
                )
            ]
        return site.answer(sql, args)

    site.connection.answer = answer
    assert await site.run() == "enabled"
    writes = [(sql, args) for sql, args in site.connection.statements if "INSERT INTO plugin_event_periods" in sql]
    ((statement, args),) = writes
    assert args[2:5] == (provider, ROW, "ItemAddedEvent") and args[-1] == MOMENT
    queries = site.queries()
    assert queries.index("BEGIN") < queries.index(statement) < queries.index("COMMIT")
