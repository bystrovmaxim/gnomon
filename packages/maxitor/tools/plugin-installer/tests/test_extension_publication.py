# packages/maxitor/tools/plugin-installer/tests/test_extension_publication.py
"""A failed candidate never changes what an existing process has pinned."""

import asyncio
import os
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from maxitor.core.extensions import prepare_settings, settings_file
from maxitor.core.storage import deployment_guard
from maxitor.plugin_installer.extensions import build_release, publication, recovery, settings, setup_action
from maxitor.plugin_installer.extensions.review import review
from maxitor_plugin_sdk.extensions.lock import read_lock

from .extension_bundle import Bundle, wheels


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.setenv("PROBE_KEY", "private-value")
    monkeypatch.setenv("MAXITOR_INSTALLER_DSN", "never-pass-to-a-child")
    return settings.Host(tmp_path / "deploy/current", "postgresql://installer:private@127.0.0.1:1/db", os.geteuid())


def test_format_one_refused_before_provisioning(tmp_path, host):
    bundle = Bundle(tmp_path, passport=wheels.CORE_4211)
    with pytest.raises(ValueError, match="format 2"):
        review(bundle.write())
    assert not host.link.parent.exists()


def test_install_uses_the_reviewed_core_and_transitive_bytes(tmp_path, host, monkeypatch):
    bundle = Bundle(tmp_path)
    release = review(bundle.write())
    for item in (bundle.manifest["core"], bundle.manifest["dependencies"][-1]):
        (bundle.folder / item["wheel"]).write_bytes(wheels.core(catalog=None))
    candidate = publication.allocate(host.link)
    monkeypatch.chdir(tmp_path)
    build_release.build(candidate, release)
    python = candidate / "runtime/bin/python"
    code = "import importlib.util; print(importlib.util.find_spec('last').origin)"
    module = Path(subprocess.check_output([python, "-I", "-c", code], text=True).strip())
    assert module.is_relative_to(candidate) and module.read_bytes() == b"# last\n"
    assert (module.parent / "maxitor/core/extension-sockets.yaml").read_bytes().startswith(b"format: 1")
    assert not list(tmp_path.rglob("*-ran"))
    script = python.parent / "last-script"
    original = script.read_bytes()
    script.write_bytes(original + b"# changed")
    with pytest.raises(ValueError, match="last-script"):
        build_release.verify(candidate, release)
    script.write_bytes(original)
    module.write_text("changed")
    with pytest.raises(ValueError, match="last"):
        build_release.verify(candidate, release)


def test_pip_and_conflict_refusals(tmp_path, host, monkeypatch):
    bundle = Bundle(tmp_path)
    release = review(bundle.write())
    seen = []

    def fail(command, **kwargs):
        assert "MAXITOR_INSTALLER_DSN" not in kwargs["env"] and "PROBE_KEY" not in kwargs["env"]
        assert "PYTHONPATH" not in kwargs["env"]
        seen.append(command)
        raise subprocess.CalledProcessError(1, command, stderr=b"private-value")

    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(ValueError, match="pip check") as failure:
        build_release.pip_check(tmp_path)
    assert "private-value" not in str(failure.value) and seen[-1][-1] == "check"
    assert release.core.package == "maxitor"
    bundle.manifest["dependencies"][-1]["version"] = "2"
    bundle.save_manifest()
    with pytest.raises(ValueError):
        review(bundle.write())


def test_private_operation_rejects_wrong_uid_and_stale_source(tmp_path, host):
    with pytest.raises(ValueError, match="account"):
        prepare_settings.prepare(host.link, os.geteuid() + 1, {}, {})
    with pytest.raises(ValueError, match="selection"):
        prepare_settings.prepare(host.link, os.geteuid(), {}, dict(baseline="c" * 32))


def test_interrupted_write_and_private_codec(tmp_path, monkeypatch):
    path = tmp_path / "probe.env"
    values = {"MAXITOR_PROBE_KEY": "Ю\n$var='a'", settings_file.PASSWORD: "private"}
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", lambda fd: (_ for _ in ()).throw(OSError("disk")))
        with pytest.raises(OSError):
            settings_file.write_settings(path, values)
    assert not path.exists()
    settings_file.write_settings(path, values)
    assert path.stat().st_mode & 0o777 == 0o600
    assert settings_file.read_settings(path) == values
    with pytest.raises(FileExistsError):
        settings_file.write_settings(path, values)
    path.chmod(0o644)
    with pytest.raises(ValueError):
        settings_file.read_settings(path)
    link = tmp_path / "other.env"
    link.symlink_to(path)
    with pytest.raises(ValueError):
        settings_file.read_settings(link)


async def test_private_channel_has_no_fallback(tmp_path, host, monkeypatch):
    bundle = review(Bundle(tmp_path).write())
    candidate = publication.allocate(host.link)
    publication.payload(candidate, bundle, host.uid)
    item = bundle.extensions[0]

    async def denied(*args, **kwargs):
        assert "private-value" not in repr(args) + repr(kwargs) and "installer:" not in repr(args) + repr(kwargs)
        raise PermissionError

    with monkeypatch.context() as patch:
        patch.setattr(asyncio, "create_subprocess_exec", denied)
        with pytest.raises(ValueError, match="launch"):
            await settings.transfer(host, candidate, item, None, None)
    verifier = await settings.transfer(host, candidate, item, None, None)
    assert verifier.startswith("SCRAM-SHA-256$") and "private-value" not in verifier
    public = candidate / "extensions"
    assert (public / "probe/probe.env").stat().st_mode & 0o777 == 0o600
    publication.seal(candidate, bundle.lock(candidate.name))
    publication.switch(host.link, candidate)
    second = publication.allocate(host.link)
    publication.payload(second, bundle, host.uid)
    with pytest.raises(ValueError, match="settings"):
        await settings.transfer(host, second, item, candidate.name, candidate.name)
    assert not (second / "extensions/probe/probe.env").exists()


@pytest.mark.parametrize("after", [False, True])
def test_process_exit_during_switch(tmp_path, host, after):
    release = review(Bundle(tmp_path).write())
    old, new = publication.allocate(host.link), publication.allocate(host.link)
    for path in [old, new]:
        publication.seal(path, release.lock(path.name))
    publication.switch(host.link, old)
    code = """
import os, sys
from pathlib import Path
from maxitor.plugin_installer.extensions import publication
replace = os.replace
def stop(*args, **kwargs):
    if sys.argv[3] == 'True':
        replace(*args, **kwargs)
    os._exit(76)
os.replace = stop
publication.switch(Path(sys.argv[1]), Path(sys.argv[2]))
"""
    result = subprocess.run([sys.executable, "-I", "-c", code, host.link, new, str(after)], check=False)
    assert result.returncode == 76
    assert recovery.selected(host.link).generation == (new if after else old).name
    assert read_lock((old / "extensions/extensions.lock").read_bytes()).generation == old.name


async def test_guard_closes_on_cancellation(monkeypatch):
    events = []

    class Session:
        def is_in_transaction(self):
            return True

        async def execute(self, sql, *args):
            events.append((sql, args))

        async def close(self):
            events.append("closed")

    async def connect(*args, **kwargs):
        return Session()

    monkeypatch.setattr(deployment_guard.asyncpg, "connect", connect)
    with pytest.raises(asyncio.CancelledError):
        async with deployment_guard.dedicated("private", exclusive=True):
            raise asyncio.CancelledError
    assert "pg_advisory_lock(" in events[0][0] and "pg_advisory_unlock(" in events[1][0] and events[-1] == "closed"
    await deployment_guard.shared(Session())
    assert "pg_advisory_xact_lock_shared(" in events[-1][0] and events[0][1] == events[-1][1]


@pytest.fixture
def stand(monkeypatch):
    """Emulate the protected database facts, keeping real generations and link replacement."""
    state = {"created": False, "lost": False, "passwords": [], "verifiers": []}
    lock = asyncio.Lock()

    class Session:
        async def fetch(self, sql):
            rows = state.get("requirements", [])
            if "database" in state:
                # Keep the version ID textual when replaying the PostgreSQL query on SQLite.
                sql = sql.replace("v.id::text", "CAST(v.id AS TEXT)")
                rows = list(state["database"].execute(sql))
            state.setdefault("reads", []).append(sql)
            return rows

    @asynccontextmanager
    async def dedicated(dsn, *, exclusive):
        async with lock:
            yield Session()

    async def inventory(*args):
        return ()

    async def inspect(db, identity, known):
        if state["lost"]:
            raise ValueError("probe extension_migrations missing")
        return state["created"]

    async def transfer(host, candidate, item, baseline, source):
        folder = candidate / "extensions/probe"
        password = (
            "new-password"
            if source is None
            else settings_file.read_settings(host.link.parent / "releases" / source / "extensions/probe/probe.env")[
                settings_file.PASSWORD
            ]
        )
        state["passwords"].append(password)
        settings_file.write_settings(folder / "probe.env", {**item.settings, settings_file.PASSWORD: password})
        return "verifier" if source is None else None

    async def provision(db, verifiers):
        state["verifiers"].append(verifiers)
        if verifiers:
            assert not state["created"]
            state["created"] = True

    monkeypatch.setattr(setup_action, "dedicated", dedicated)
    monkeypatch.setattr(setup_action, "installer_inventory", inventory)
    monkeypatch.setattr(setup_action, "inspect_role", inspect)
    monkeypatch.setattr(setup_action, "transfer", transfer)
    monkeypatch.setattr(setup_action, "provision", provision)
    monkeypatch.setattr(build_release, "build", lambda *args: None)
    return state


@pytest.mark.parametrize("fault", ["build", "transfer", "seal", "provision", "compatibility"])
async def test_failure_preserves_selected_files(tmp_path, host, stand, monkeypatch, fault):
    initial = await setup_action.prepare(host, Bundle(tmp_path).write())
    pinned = host.link.resolve()
    saved = {p: p.read_bytes() for p in pinned.rglob("*") if p.is_file()}

    def fail(*args):
        raise ValueError("fault")

    if fault in {"build", "seal"}:
        monkeypatch.setattr(build_release if fault == "build" else publication, fault, fail)
    elif fault != "compatibility":
        monkeypatch.setattr(setup_action, fault, fail)

    async def conflicts(*args):
        return ["one", "two"] if fault == "compatibility" else []

    if fault == "compatibility":
        monkeypatch.setattr(setup_action, "installed_conflicts", conflicts)
    with pytest.raises(ValueError, match="one.*two" if fault == "compatibility" else "fault"):
        await setup_action.prepare(host, Bundle(tmp_path, "1.1.0").write())
    assert recovery.selected(host.link) == initial.lock
    assert {p: p.read_bytes() for p in pinned.rglob("*") if p.is_file()} == saved


async def test_commit_before_switch_and_acknowledgment_loss(tmp_path, host, stand, monkeypatch):
    path = Bundle(tmp_path).write()
    with monkeypatch.context() as patch:
        patch.setattr(publication, "switch", lambda *args: (_ for _ in ()).throw(OSError("interrupted")))
        with pytest.raises(OSError):
            await setup_action.prepare(host, path)
    assert stand["created"] and not host.link.exists()
    stand["lost"] = True
    with pytest.raises(ValueError, match="extension_migrations"):
        await setup_action.prepare(host, path)
    stand["lost"] = False
    original = publication.switch

    def uncertain(*args):
        original(*args)
        raise OSError("lost reply")

    monkeypatch.setattr(publication, "switch", uncertain)
    result = await setup_action.prepare(host, path)
    assert recovery.selected(host.link) == result.lock and result.warning
    assert stand["verifiers"] == [{"probe": "verifier"}, {}]
    assert stand["passwords"] == ["new-password"] * 2
    for record in host.link.parent.rglob("*.json"):
        assert "new-password" not in record.read_text() and "verifier" not in record.read_text()


async def test_cleanup_warning_preserves_confirmed_selection(tmp_path, host, stand, monkeypatch):
    def cannot_clean(*args):
        raise OSError("cleanup failed")

    monkeypatch.setattr(recovery, "forget", cannot_clean)
    result = await setup_action.prepare(host, Bundle(tmp_path).write())
    assert "cleanup" in result.warning
    assert recovery.selected(host.link) == result.lock


async def test_stale_candidate_cannot_replace_verified_dependencies(tmp_path, host, stand, monkeypatch):
    initial = Bundle(tmp_path)
    path = initial.write()

    async def replace_input(*args):
        package = initial.manifest["dependencies"][-1]
        (initial.folder / package["wheel"]).write_bytes(b"changed")

    monkeypatch.setattr(setup_action, "build_candidate", replace_input)
    with pytest.raises(ValueError, match=r"last.*sha256"):
        await setup_action.prepare(host, path)
    assert not host.link.exists() and not stand["verifiers"]


async def test_concurrent_candidates_only_one_wins(tmp_path, host, stand, monkeypatch):
    barrier = asyncio.Barrier(2)

    async def ready(*args):
        await barrier.wait()

    monkeypatch.setattr(setup_action, "build_candidate", ready)
    path = Bundle(tmp_path).write()
    results = await asyncio.wait_for(
        asyncio.gather(*(setup_action.prepare(host, path) for _ in range(2)), return_exceptions=True), timeout=10
    )
    assert sum("stale" in str(result) for result in results) == 1
    assert len(stand["verifiers"]) == 1
