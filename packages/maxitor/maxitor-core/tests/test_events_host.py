"""Boundary tests run without a Docker daemon or a developer database."""

import json
from pathlib import Path

import pytest

from tests.events_host import installation as host


@pytest.mark.parametrize("value", ["localhost", "127.0.0.1", "postgresql://db.internal/project"])
def test_no_environment_database(monkeypatch, value):
    for key in ("PGHOST", "DATABASE_URL", "MAXITOR_CORE_DSN", "MAXITOR_EVENTS_DATABASE_URL"):
        with monkeypatch.context() as env:
            env.setenv(key, value)
            with pytest.raises(ValueError, match="database"):
                host.local_only()


def test_remote_daemon(monkeypatch):
    monkeypatch.setenv("DOCKER_HOST", "ssh://host")
    with pytest.raises(ValueError):
        host.local_only()


def test_reject_foreign_root(tmp_path):
    folder = tmp_path / "new"
    folder.mkdir()
    link = tmp_path / "link"
    link.symlink_to(folder)
    with pytest.raises(ValueError):
        host.claim(link)
    with pytest.raises(ValueError):
        host.owned(folder)
    (folder / "deployment").mkdir()
    with pytest.raises(ValueError):
        host.claim(folder)
    assert (folder / "deployment").is_dir()


def test_marker_cannot_be_moved_or_linked(tmp_path):
    state = host.claim(tmp_path)
    assert host.owned(tmp_path) == state
    path = tmp_path / host.MARKER
    assert path.stat().st_mode & 0o777 == 0o600
    child = tmp_path / "copy"
    child.mkdir(mode=0o700)
    marker = child / host.MARKER
    marker.write_text(json.dumps({**state, "root": str(child)}))
    marker.chmod(0o600)
    with pytest.raises(ValueError):
        host.owned(child)
    marker.unlink()
    marker.symlink_to(path)
    with pytest.raises(ValueError):
        host.owned(child)
    tmp_path.chmod(0o755)
    with pytest.raises(ValueError):
        host.owned(tmp_path)


@pytest.mark.parametrize("foreign", ["db", "app", "data", None])
def test_cleanup_preflights_all_resources(monkeypatch, tmp_path, foreign):
    state = host.claim(tmp_path)
    removed = []

    def fake(*args):
        if "inspect" in args:
            return "foreign" if foreign and args[-1].endswith(foreign) else state["id"]
        if "ls" in args:
            return args[-1].partition("=")[2].strip("^$/")
        if "rm" in args:
            removed.append(args[-1])
            return ""
        pytest.fail(str(args))

    monkeypatch.setattr(host, "docker", fake)
    if foreign:
        with pytest.raises(ValueError):
            host.cleanup(state)
        assert not removed
    else:
        host.cleanup(state)
        assert removed == [host.name(state, suffix) for suffix in ("app", "db", "data")]


def test_credentials_and_redaction(tmp_path):
    host.claim(tmp_path)
    credentials = host.secrets_for_run()
    assert len(set(credentials.values())) == len(credentials) >= 8
    for secret in credentials.values():
        with pytest.raises(ValueError, match="sensitive") as caught:
            host.safe("failure " + secret, credentials)
        assert secret not in str(caught.value)
    assert host.safe("OK", credentials) == "OK"
    assert not any(value in (tmp_path / host.MARKER).read_text() for value in credentials.values())


def test_faults_are_not_production_options():
    root = Path(__file__).parents[1] / "maxitor" / "core"
    for path in root.rglob("*.py"):
        assert "events_host.controls" not in path.read_text()
        assert "MAXITOR_EVENTS_FAULT" not in path.read_text()


def test_setup_can_create_the_first_selection_without_a_live_sender(tmp_path, monkeypatch):
    from maxitor.plugin_installer import setup
    from maxitor.plugin_installer.settings import InstallerSettings

    link = tmp_path / "current"
    profile = tmp_path / "events.yaml"
    profile.write_text("extensions: []")
    monkeypatch.setenv("MAXITOR_EXTENSIONS_DIR", str(link))
    monkeypatch.setenv("MAXITOR_INSTALLER_DSN", "fixture")

    async def prepare(path, settings):
        from types import SimpleNamespace

        assert path == profile and settings.extensions_dir == link and settings.writer is None
        return SimpleNamespace(report="prepared", accepted=True)

    monkeypatch.setattr(setup, "_run", prepare)
    assert setup.main(["--profile", str(profile)]) == 0
    with pytest.raises(ValueError, match="deployment link"):
        InstallerSettings.from_environment()
