# packages/maxitor/maxitor-core/tests/test_extension_registry.py
"""The canonical model, delivered migrations and the installer projection agree without a server."""

import shutil
from pathlib import Path

import pytest
from maxitor.core import migrate
from maxitor.core.datamodel.platform.enabled_extension import EnabledExtension
from maxitor.core.schemas import CoreSchemas
from maxitor.core.storage.core_storage import VERSIONED
from maxitor.core.storage.extension_storage import ExtensionStorage
from maxitor.core.storage.migrations_storage import MigrationsStorage
from schema.build import compile_schema
from schema.platform.enabled_extensions import enabled_extensions

from .recording_database import recording_pool
from .schema_parity import assert_parity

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
    if upgrade:
        shutil.copytree(migrate.MIGRATIONS, tmp_path, dirs_exist_ok=True)
        for addition in (PLATFORM, PLUGINS):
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
    assert (ran if upgrade else [ran[2], ran[-1]]) == [PLATFORM, PLUGINS]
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
