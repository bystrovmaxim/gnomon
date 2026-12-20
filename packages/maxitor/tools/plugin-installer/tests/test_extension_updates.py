# packages/maxitor/tools/plugin-installer/tests/test_extension_updates.py
"""Setup checks the exact installed version in every organization twice."""

import sqlite3

import pytest
from maxitor.core.extensions.extension_runtime import ExtensionRuntime
from maxitor.plugin_installer.extensions import recovery, setup_action

from . import test_extension_publication
from .extension_bundle import Bundle

host = test_extension_publication.host
stand = test_extension_publication.stand


def installed(org, version, spec=">=1,<2"):
    return dict(
        organization_id=org, passport_id="org.example.tags", version=version, extension_key="probe", version_range=spec
    )


@pytest.mark.parametrize("state", ["enabled", "disabled"])
async def test_installed_version_in_second_organization_blocks_before_build(tmp_path, host, stand, monkeypatch, state):
    first = await setup_action.prepare(host, Bundle(tmp_path, "1.1.0").write())
    before = {p: p.read_bytes() for p in host.link.rglob("*") if p.is_file()}
    # Run the real cross-organization SELECT, including an offered-only version.
    database = stand["database"] = sqlite3.connect(":memory:")
    database.row_factory = sqlite3.Row
    database.executescript("""
        ATTACH DATABASE ':memory:' AS plugins;
        CREATE TABLE plugins.organization_plugin(organization_id, state, plugin_version_id);
        CREATE TABLE plugins.plugin_version(id, plugin_id, version);
        CREATE TABLE plugins.plugin(id, passport_id);
        CREATE TABLE plugins.plugin_extension_requirements(plugin_version_id, extension_key, version_range);
        INSERT INTO plugins.plugin VALUES (1, 'org.example.tags');
        INSERT INTO plugins.plugin_version VALUES (1,1,'1.4'),(2,1,'2.7'),(3,1,'3.0');
        INSERT INTO plugins.plugin_extension_requirements VALUES (1,'probe','>=1,<2'),(2,'probe','>=1'),(3,'probe','>=3');
    """)
    database.executemany(
        "INSERT INTO plugins.organization_plugin VALUES (?,?,?)",
        [
            ("one", "enabled", 2),
            ("two", state, 1),
            ("three", "installing", 1),
            ("four", "failed", 1),
            ("five", "removed", 1),
        ],
    )
    previous = list(database.execute("SELECT * FROM plugins.organization_plugin"))
    stand["reads"].clear()
    with monkeypatch.context() as patch:
        patch.setattr(setup_action, "build_candidate", lambda *_: pytest.fail("staged an incompatible release"))
        with pytest.raises(ValueError, match=r"two.*org.example.tags 1.4.*probe >=1,<2.*2.0.0") as exc:
            await setup_action.prepare(host, Bundle(tmp_path, "2.0.0").write())
    assert "one" not in str(exc.value) and "three" not in str(exc.value)
    assert recovery.selected(host.link) == first.lock
    assert {p: p.read_bytes() for p in host.link.rglob("*") if p.is_file()} == before
    rows = list(database.execute("SELECT * FROM plugins.organization_plugin"))
    assert [row["state"] for row in rows] == ["enabled", state, "installing", "failed", "removed"]
    assert len(stand["reads"]) == 1
    query = stand["reads"][0]
    assert [(r["organization_id"], r["version_id"]) for r in database.execute(query)] == [("one", "2"), ("two", "1")]
    result = await setup_action.prepare(host, Bundle(tmp_path, "1.2.0").write())
    assert result.lock.extensions[0].version == "1.2.0"
    assert list(database.execute("SELECT * FROM plugins.organization_plugin")) == previous
    database.close()


async def test_recheck_new_blockers_and_activation(tmp_path, host, stand, monkeypatch):
    first = await setup_action.prepare(host, Bundle(tmp_path).write())

    assert len(stand["reads"]) == 2

    async def during_build(*args):
        stand["requirements"] = [installed("two", "1.4"), installed("three", "1.3")]

    monkeypatch.setattr(setup_action, "build_candidate", during_build)
    with pytest.raises(ValueError, match=r"three.*1.3.*two.*1.4"):
        await setup_action.prepare(host, Bundle(tmp_path, "2.0.0").write())
    assert recovery.selected(host.link) == first.lock

    class Session:
        async def fetch(self, query):
            return stand["requirements"]

    runtime = ExtensionRuntime("unused", host.schemas)
    assert not await runtime.compatibility(Session(), first.lock)
    release = setup_action.review(Bundle(tmp_path, "2.0.0").write())
    assert len(await runtime.compatibility(Session(), release.lock("c" * 32))) == 2
