# packages/maxitor/maxitor-core/tests/test_extension_launch.py
"""Serve re-enters exactly one selected interpreter. Migrate stays in the launcher."""

import os
from pathlib import Path

import pytest
import uvicorn
from maxitor.core import launch, migrate, server
from maxitor.core.extensions.selection import Selection

from tests.extension_host.deployment import Deployment


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.delenv("MAXITOR_EXTENSIONS_DIR", raising=False)
    monkeypatch.delenv("_MAXITOR_PINNED_GENERATION", raising=False)


def test_clean_start_and_migrate_ignore_package_tools(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(server, "create_app", lambda **kwargs: "application")
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: seen.append(app))
    monkeypatch.setattr(os, "execve", lambda *args: pytest.fail("unexpected relaunch"))
    launch.main(["serve"])
    assert seen == ["application"]
    monkeypatch.setenv("MAXITOR_EXTENSIONS_DIR", str(tmp_path / "missing"))
    monkeypatch.setenv("MAXITOR_CORE_DSN", "test")

    async def apply(*args):
        seen.append("migrated")
        return []

    monkeypatch.setattr(migrate, "apply_migrations", apply)
    launch.main(["migrate"])
    assert seen[-1] == "migrated"


@pytest.mark.parametrize(
    "case", ["absent", "directory", "outside", "broken", "wrong-generation", "missing-runtime", "system-site"]
)
def test_malformed_selection_is_terminal(tmp_path, monkeypatch, case, capsys):
    deployment = Deployment(tmp_path)
    if case in {"absent", "directory", "outside", "broken"}:
        deployment.link.unlink()
        if case == "directory":
            deployment.link.mkdir()
        if case == "outside":
            deployment.link.symlink_to("../foreign")
        if case == "broken":
            deployment.link.symlink_to("releases/" + "e" * 32 + "/extensions")
    if case == "wrong-generation":
        path = deployment.folder / "extensions.lock"
        path.write_text(path.read_text().replace("a" * 32, "b" * 32))
    if case == "missing-runtime":
        (deployment.runtime / "bin/python").unlink()
    if case == "system-site":
        (deployment.runtime / "pyvenv.cfg").write_text("include-system-site-packages = true\n")
    monkeypatch.setenv("MAXITOR_EXTENSIONS_DIR", str(deployment.link))
    monkeypatch.setattr(os, "execve", lambda *args: pytest.fail("bad selection executed"))
    with pytest.raises(SystemExit) as refused:
        launch.main(["serve"])
    assert refused.value.code == 1 and "deployment" in capsys.readouterr().err


def test_exec_is_isolated_pinned_and_never_recursive(tmp_path, monkeypatch):
    deployment = Deployment(tmp_path)
    monkeypatch.setenv("MAXITOR_EXTENSIONS_DIR", str(deployment.link))
    monkeypatch.setenv("MAXITOR_INSTALLER_DSN", "never-echo-this")
    monkeypatch.setenv("PYTHONPATH", "live-checkout")
    before = sorted(deployment.runtime.rglob("*"))
    invocations = []

    def execute(executable, args, env):
        invocations.append((Path(executable), args, env))
        raise SystemExit(75)

    monkeypatch.setattr(os, "execve", execute)
    with pytest.raises(SystemExit) as exited:
        launch.main(["serve", "--port", "9001"])
    assert exited.value.code == 75
    binary, args, env = invocations[0]
    assert binary == deployment.runtime / "bin/python"
    assert "-I" in args and "-B" in args and args[-3:] == ["serve", "--port", "9001"]
    assert env["_MAXITOR_PINNED_GENERATION"] == deployment.generation
    assert env["MAXITOR_EXTENSIONS_DIR"] == str(deployment.link)
    assert "MAXITOR_INSTALLER_DSN" not in env and "PYTHONPATH" not in env
    monkeypatch.setenv("_MAXITOR_PINNED_GENERATION", deployment.generation)
    with pytest.raises(SystemExit) as wrong:
        launch.main(["serve"])
    assert wrong.value.code == 1 and len(invocations) == 1
    assert sorted(deployment.runtime.rglob("*")) == before


def test_old_paths_stay_pinned_and_a_stale_boot_is_refused(tmp_path):
    deployment = Deployment(tmp_path)
    selected = Selection.pin(deployment.link)
    Deployment(tmp_path, "b" * 32)
    assert selected.folder == deployment.folder and selected.runtime == deployment.runtime
    with pytest.raises(ValueError, match="changed"):
        selected.recheck()
