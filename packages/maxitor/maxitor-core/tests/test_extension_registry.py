# packages/maxitor/maxitor-core/tests/test_extension_registry.py
"""The canonical model, delivered migrations and the installer projection agree without a server."""

import shutil
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from maxitor.core import migrate
from maxitor.core.datamodel.platform.enabled_extension import EnabledExtension
from maxitor.core.extensions.extension_runtime import ExtensionRuntime
from maxitor.core.schemas import CoreSchemas
from maxitor.core.storage.core_storage import VERSIONED
from maxitor.core.storage.extension_storage import ExtensionStorage
from maxitor.core.storage.migrations_storage import MigrationsStorage
from schema.build import compile_schema
from schema.platform.enabled_extensions import enabled_extensions

from .extension_host.deployment import SOURCE, Deployment, RecordingRuntime
from .recording_database import recording_pool
from .schema_parity import assert_parity
from .test_extension_lifespan import app, enter

PLATFORM = "platform/0003_enabled_extensions.sql"
PLUGINS = "plugins/0009_enabled_extensions_view.sql"


def test_registry_snapshot() -> None:
    assert_parity(EnabledExtension, enabled_extensions)
    assert VERSIONED["enabled_extensions"] == ("enabled_extension_versions", ("id",))
    ddl = compile_schema()
    assert ddl["platform"] == (migrate.MIGRATIONS / PLATFORM).read_text()
    assert ddl["plugins"] == (migrate.MIGRATIONS / PLUGINS).read_text()
    installer = Path(__file__).resolve().parents[2] / "tools/plugin-installer/maxitor/plugin_installer/extensions"
    assert ddl["extensions"] == (installer / "extension_migrations.sql").read_text()
    assert "EXCLUDE USING gist (id WITH =, valid_during WITH &&)" in ddl["platform"]
    assert "WHERE valid_to_at IS NULL" in ddl["platform"]
    assert "GRANT SELECT ON enabled_extensions_view TO maxitor_installer" in ddl["plugins"]
    grants = [line for line in ddl["plugins"].splitlines() if line.startswith("GRANT")]
    assert grants == ["GRANT SELECT ON enabled_extensions_view TO maxitor_installer;"]
    assert "REVOKE ALL ON enabled_extensions_view FROM PUBLIC, maxitor_installer, maxitor_plugin" in ddl["plugins"]


@pytest.mark.parametrize("upgrade", [False, True])
async def test_install_under_renamed_schemas(upgrade: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    history = []
    schemas = CoreSchemas(platform='public"facts', plugins="packages")
    pool, db = recording_pool(lambda query, params: history)
    additions = [
        PLATFORM,
        "platform/0004_event_service_keys.sql",
        PLUGINS,
        "plugins/0010_plugin_extension_requirements.sql",
        "plugins/0011_event_registry.sql",
        "plugins/0012_journal_approval.sql",
    ]
    if upgrade:
        shutil.copytree(migrate.MIGRATIONS, tmp_path, dirs_exist_ok=True)
        for addition in additions:
            (tmp_path / addition).unlink()
        with monkeypatch.context() as patch:
            patch.setattr(migrate, "MIGRATIONS", tmp_path)
            await migrate.apply_migrations(MigrationsStorage(pool=pool), schemas)
        history.extend(
            dict(name=values[0], sha256=values[1])
            for sql, values in db.statements
            if sql.startswith("INSERT INTO migration")
        )
    ran = await migrate.apply_migrations(MigrationsStorage(pool=pool), schemas)
    assert (ran if upgrade else [name for name in ran if name in additions]) == additions
    assert 'SET LOCAL search_path TO "packages", "organization", "public""facts", "extensions"' in db.queries()


async def test_separate_inventory_reads() -> None:
    pool, db = recording_pool(lambda query, params: [])
    storage = ExtensionStorage(pool=pool)
    await storage.open()
    try:
        assert await storage.installer_inventory(CoreSchemas(plugins="renamed")) == ()
        assert '"renamed".enabled_extensions_view' in db.queries()[-1]
        assert "created_at" not in db.queries()[-1] and "*" not in db.queries()[-1]
        assert await storage.core_inventory(CoreSchemas(platform="central")) == ()
        assert '"central".enabled_extensions' in db.queries()[-1] and "created_at" in db.queries()[-1]
    finally:
        await storage.close()


class Registry:
    """Record both half-open periods and current rows under one transaction."""

    def __init__(self):
        self.writes = []
        self.previous = []
        self.events = []
        self.fail = False

    @asynccontextmanager
    async def transaction(self):
        self.events.append("begin")
        try:
            yield
        except BaseException:
            self.events.append("rollback")
            raise
        self.events.append("commit")

    async def fetch(self, sql):
        assert '"platform".enabled_extensions' in sql
        return self.previous

    async def fetchval(self, sql):
        assert "clock_timestamp()" in sql and "valid_from_at" in sql
        return datetime.now(UTC)

    async def execute(self, sql, *args):
        assert self.events[-1] == "begin"
        self.writes.append((sql, args))
        if self.fail and "probe_peer" in args:
            raise RuntimeError("last row")


async def test_registry_transaction_replay_and_upgrade(tmp_path):
    release = Deployment(tmp_path)
    release.add()
    release.add("probe_peer")
    db = Registry()
    runtime = ExtensionRuntime("unused", CoreSchemas())
    db.fail = True
    with pytest.raises(RuntimeError, match="last row"):
        await runtime.record(db, release.lock)
    assert db.events == ["begin", "rollback"]
    db.fail = False
    db.writes.clear()
    await runtime.record(db, release.lock)
    assert db.events[-2:] == ["begin", "commit"]
    assert len(db.writes) == 4
    for sql, args in db.writes:
        if ".enabled_extensions " in sql:
            assert sql.startswith("INSERT")
            fields = "id extension_key package_name version wheel_sha256 generation created_at updated_at"
            db.previous.append(dict(zip(fields.split(), args, strict=True)))
    assert len(db.previous) == 2
    db.writes.clear()
    await runtime.record(db, release.lock)
    assert not db.writes
    with pytest.raises(ValueError, match="probe_peer"):
        await runtime.record(db, replace(release.lock, extensions=release.lock.extensions[:1]))
    assert not db.writes
    update = replace(release.lock, generation="b" * 32)
    await runtime.record(db, update)
    assert len(db.writes) == 6
    histories = [args for sql, args in db.writes if sql.startswith('INSERT INTO "platform".enabled_extension_versions')]
    assert len(histories) == 2
    for row in db.previous:
        assert any(row["id"] in args and update.generation in args and row["created_at"] in args for args in histories)


async def test_last_binding_fails_with_ledger_ahead_then_missing_deployment(tmp_path, monkeypatch):
    import sys

    host = RecordingRuntime("probe", "probe_peer")
    first = Deployment(tmp_path)
    monkeypatch.syspath_prepend(str(first.site))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    first.add()
    first.add("probe_peer", source=SOURCE.replace(b"    note('enter')", b"    raise ValueError"))
    try:
        with pytest.raises(ValueError, match="binding"):
            async with enter(app(first, host)):
                pytest.fail("last binding failed")
        assert not host.stored and all(db.rows for db in host.db.values())
        assert first.calls()[-1] == "exit:startup_probe"
        for name in ("startup_probe", "startup_probe_peer"):
            sys.modules.pop(name, None)
        fixed = Deployment(tmp_path, "b" * 32)
        monkeypatch.syspath_prepend(str(fixed.site))
        fixed.add(version="1.1.0")
        fixed.add("probe_peer", version="1.1.0")
        async with enter(app(fixed, host)):
            assert host.stored == [fixed.lock]
        assert all(len(db.rows) == 1 for db in host.db.values())
        shutil.rmtree(fixed.release)
        with pytest.raises(ValueError, match=r"missing enabled.*probe"):
            async with enter(app(None, host)):
                pytest.fail("lost registry")
        renamed = Deployment(tmp_path, "c" * 32)
        renamed.add("renamed")
        with pytest.raises(ValueError, match=r"missing enabled.*probe"):
            async with enter(app(renamed, host)):
                pytest.fail("renamed extension")
        assert host.stored == [fixed.lock]
    finally:
        for name in ("startup_probe", "startup_probe_peer"):
            sys.modules.pop(name, None)
