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


def test_optional_inputs_reject_links_foreign_paths_and_digest_drift(tmp_path):
    from hashlib import sha256

    from tests.events_host.admission import fixture_file

    root = tmp_path / "stand"
    root.mkdir()
    host.claim(root)
    other = tmp_path / "foreign"
    other.write_bytes(b"other")
    artifact = root / "optional" / "writer" / "release.whl"
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(b"verified")
    digest = sha256(artifact.read_bytes()).hexdigest()
    assert fixture_file(root, artifact.relative_to(root), digest) == artifact
    artifact.write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest"):
        fixture_file(root, artifact.relative_to(root), digest)
    artifact.unlink()
    artifact.symlink_to(other)
    (root / "elsewhere").symlink_to(tmp_path, target_is_directory=True)
    for path in (other, "../foreign", "elsewhere/foreign", artifact.relative_to(root)):
        with pytest.raises(ValueError, match="stand"):
            fixture_file(root, path)


def test_optional_cli_requires_the_private_marker_before_reading_release_data(tmp_path):
    from tests.events_host.admission import optional_cli

    (tmp_path / "optional").mkdir()
    with pytest.raises(ValueError, match="stand"):
        optional_cli(tmp_path)


def test_optional_boundaries_use_the_controlled_writing_clock():
    from datetime import UTC, datetime

    from tests.events_host.controls import Clock

    start = datetime(2026, 1, 3, 10, tzinfo=UTC)
    clock = Clock(start)
    withdrawn = clock.advance(minutes=10)
    before_restore = clock.advance(minutes=5)
    restored = clock.advance(minutes=5)
    assert start < withdrawn < before_restore < restored
    assert restored == start.replace(minute=20)


def test_pinned_optional_release_cannot_move_or_change_after_prepare(tmp_path, monkeypatch):
    from tests.events_host import admission
    from tests.events_host.optional_build import VERSIONS, build

    host.claim(tmp_path)
    monkeypatch.setattr(admission, "VERSIONS", {"standalone": VERSIONS["standalone"]})
    releases = build(tmp_path, ("standalone",))
    admission.write_release_manifest(tmp_path, releases)
    verified = admission.optional_releases(tmp_path)
    assert verified["standalone"]["id"] == "io.test.optional-observer"
    manifest = tmp_path / "optional/manifest.json"
    original = json.loads(manifest.read_bytes())
    manifest.write_text(json.dumps({**original, "stand": "foreign"}))
    with pytest.raises(ValueError, match="Foreign stand"):
        admission.optional_releases(tmp_path)
    pin = original["releases"]["standalone"]
    manifest.write_text(json.dumps({**original, "releases": {"standalone": {**pin, "sha256": None}}}))
    with pytest.raises(ValueError, match="digest"):
        admission.optional_releases(tmp_path)
    manifest.write_text(json.dumps(original))
    package = releases["standalone"].parent / "unpacked/optional_observer"
    (package / "unreviewed.py").write_text("raise RuntimeError()")
    with pytest.raises(ValueError, match="Unpacked"):
        admission.optional_releases(tmp_path)
    (package / "unreviewed.py").unlink()
    (package / "app.py").write_text("raise RuntimeError()")
    with pytest.raises(ValueError, match="Unpacked"):
        admission.optional_releases(tmp_path)
    releases["standalone"].write_bytes(b"damaged")
    with pytest.raises(ValueError, match="digest"):
        admission.optional_releases(tmp_path)


def test_missing_optional_provider_never_triggers_a_catalog_lookup_outside_the_stand(tmp_path):
    from maxitor.core.plugins.wheel import read_wheel
    from maxitor_plugin_sdk.events.subscription import review_subscriptions

    from tests.events_host.optional_build import WRITER, build

    host.claim(tmp_path)
    wheel = build(tmp_path, ("separate",))["separate"]
    contents = read_wheel(wheel.read_bytes())
    checks = review_subscriptions(contents.passport, contents.contract["receivers"], ())
    assert [(c.writer, c.status) for c in checks] == [(WRITER, "pending"), (WRITER, "pending")]
    assert not (tmp_path / "optional/writer").exists()
