# packages/maxitor/maxitor-core/tests/test_extension_preflight.py
"""A fault in the last identity must keep the entire set passive."""

import json
from contextlib import AsyncExitStack
from dataclasses import replace

import pytest
from maxitor.core.datamodel.platform.enabled_extension import EnabledExtension
from maxitor.core.extensions.preflight import preflight
from maxitor.core.extensions.selection import Selection

from tests.extension_host.contracts import PAIR
from tests.extension_host.deployment import Deployment, RecordingRuntime


async def inspect(deployment, host):
    selected = Selection.pin(deployment.link)
    async with AsyncExitStack() as stack, host.guard() as session:
        return await preflight(selected, host, session, stack)


def enabled(name):
    return EnabledExtension.partial(
        extension_key=name,
        package_name="startup-" + name.replace("_", "-"),
        version="0.9.0",
        wheel_sha256="0" * 64,
        generation="e" * 32,
    )


def damage_release(tmp_path, deployment, last, case):
    wheel = next(last.glob("*.whl"))
    settings = last / "probe_peer.env"
    info = next(deployment.site.glob("startup_probe_peer-*.dist-info"))
    package = deployment.site / "startup_probe_peer"
    if case == "folder":
        last.rename(tmp_path / "gone")
    if case == "unknown":
        (deployment.folder / "unlisted").mkdir()
    if case == "linked":
        last.symlink_to(last.rename(tmp_path / "linked"))
    if case == "wheel":
        wheel.write_bytes(b"changed")
    if case == "passport":
        (last / "maxitor-extension.yaml").write_bytes(b"changed")
    if case == "identity":
        deployment.entries[1] = replace(deployment.entries[1], id="probe_other")
        deployment.seal()
    if case == "installed":
        info.rename(info.with_name("startup_probe_peer-2.0.0.dist-info"))
    if case == "origin":
        (info / "direct_url.json").write_text("{}")
    if case == "code":
        (package / "__init__.py").write_text("raise AssertionError")
    if case == "extra":
        (package / "extra.py").write_text("raise AssertionError")
    if case == "bytecode":
        cache = package / "__pycache__"
        cache.mkdir()
        (cache / "__init__.cpython-312.pyc").write_bytes(b"unexpected")
    if case == "settings":
        settings.unlink()
    if case == "mode":
        settings.chmod(0o644)
    if case == "missing-setting":
        settings.write_text(settings.read_text().replace("MAXITOR_PROBE_LABEL", "OTHER"))
    if case == "lock":
        (deployment.folder / "extensions.lock").write_text(json.dumps({"format": 1, "secret": "never-echo-this"}))


def configure_registry(host, case):
    host.fault = case
    if case == "active-ledger":
        host.active = (enabled("probe_peer"),)
        host.fault = "ledger"
    if case == "missing-enabled":
        host.active = (enabled("missing"), enabled("alpha"))
    if case == "conflict":
        host.conflicts = ("two", "one")
    if case == "renamed":
        host.active = (enabled("probe_peer").model_copy(update={"package_name": "different"}),)
    if case == "tamper":
        host.active = (enabled("probe_peer").model_copy(update={"version": "1.0.0"}),)


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("folder", "probe_peer"),
        ("unknown", "unlisted"),
        ("linked", "probe_peer"),
        ("wheel", "sha256"),
        ("passport", "maxitor-extension.yaml"),
        ("identity", "probe_peer"),
        ("installed", "startup-probe-peer"),
        ("origin", "origin"),
        ("code", "payload"),
        ("extra", "payload"),
        ("bytecode", "payload"),
        ("settings", "settings"),
        ("mode", "settings"),
        ("missing-setting", "settings"),
        ("approval", "permission_denied"),
        ("range", "requires maxitor"),
        ("role", "probe_peer"),
        ("schema", "probe_peer"),
        ("ledger", "extension_migrations"),
        ("active-ledger", "extension_migrations"),
        ("missing-enabled", "alpha.*missing"),
        ("conflict", "one.*two"),
        ("renamed", "probe_peer"),
        ("tamper", "probe_peer"),
        ("lock", "lock"),
    ],
)
async def test_reject_whole_set(tmp_path, case, expected):
    deployment = Deployment(tmp_path)
    deployment.add()
    last = deployment.add("probe_peer", approved=case != "approval", core="<1" if case == "range" else ">=4")
    host = RecordingRuntime(*PAIR)
    damage_release(tmp_path, deployment, last, case)
    configure_registry(host, case)
    with pytest.raises(ValueError, match=expected) as refusal:
        await inspect(deployment, host)
    assert "never-echo-this" not in str(refusal.value) and "login-secret" not in str(refusal.value)
    assert not deployment.calls() and not any(step.startswith("migrate:") for step in host.events)
    assert not host.stored


@pytest.mark.parametrize("order", [PAIR, PAIR[::-1]])
async def test_capacity_before_loading_in_either_order(tmp_path, order, monkeypatch):
    deployment = Deployment(tmp_path)
    for identity in order:
        deployment.add(identity)
    host = RecordingRuntime(*PAIR)
    host.capacity = 1
    # The disk encoding is sorted. Exercise both orders of the decoded claims at the policy boundary.
    decoded = replace(deployment.lock, extensions=tuple(deployment.entries))
    assert tuple(item.id for item in decoded.extensions) == order
    monkeypatch.setattr(Selection, "lock", lambda self: decoded)
    with pytest.raises(ValueError, match="capacity_exceeded"):
        await inspect(deployment, host)
    assert not deployment.calls() and not any(e.startswith("open:") for e in host.events)


async def test_free_socket_does_not_admit_an_unlisted_consumer(tmp_path):
    deployment = Deployment(tmp_path)
    deployment.add("probe_peer")
    with pytest.raises(ValueError, match="permitted consumer"):
        await inspect(deployment, RecordingRuntime())
    assert not deployment.calls()


async def test_host_registry_must_match_its_running_catalog(tmp_path, monkeypatch):
    from tests.extension_host.contracts import target
    from tests.extension_host.private_read import registry

    deployment = Deployment(tmp_path)
    deployment.add()
    host = RecordingRuntime()
    monkeypatch.setattr(host, "build", lambda selection, lock: (target(1), registry(2)))
    with pytest.raises(ValueError, match=r"probe-read.*catalog"):
        await inspect(deployment, host)
    assert not deployment.calls()


async def test_unselected_installed_distribution_is_invisible(tmp_path):
    deployment = Deployment(tmp_path)
    deployment.add()
    unrelated = deployment.site / "foreign-1.0.dist-info"
    unrelated.mkdir()
    (unrelated / "entry_points.txt").write_text("[maxitor.extensions]\nintruder = outsider:bind\n")
    host = RecordingRuntime()
    plan = await inspect(deployment, host)
    assert [item.entry.id for item in plan.items] == ["probe"]
    assert not deployment.calls()
    assert "never-echo-this" not in repr(plan) and "login-secret" not in repr(plan)
