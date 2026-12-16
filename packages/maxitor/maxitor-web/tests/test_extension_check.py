# packages/maxitor/maxitor-web/tests/test_extension_check.py
"""The author checks a specific installed or local build without executing either wheel."""

import hashlib
import importlib
import os
import socket
import subprocess
import sys
from collections.abc import Iterator
from importlib.metadata import version
from pathlib import Path
from types import ModuleType
from typing import Never

import pytest
from maxitor.cli import launch
from maxitor_plugin_sdk.core_target import select_core

INSTALLED = version("maxitor")


@pytest.fixture
def wheels(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[ModuleType]:
    """Share the SDK fixtures without importing another suite's tests package."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "maxitor-plugin-sdk" / "tests"))
    fixtures = importlib.import_module("extension_wheels")
    monkeypatch.chdir(tmp_path)
    Path("probe.whl").write_bytes(fixtures.extension())
    Path("target.whl").write_bytes(fixtures.core(INSTALLED))

    def forbidden(*_args: object, **_kwargs: object) -> Never:
        pytest.fail("attempted a network, database or external command during offline review")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(os, "system", forbidden)
    monkeypatch.setenv("MAXITOR_PROBE_KEY", "do-not-echo")
    before = dict(os.environ)
    yield fixtures
    assert {key: value for key, value in os.environ.items() if key != "PYTEST_CURRENT_TEST"} == {
        key: value for key, value in before.items() if key != "PYTEST_CURRENT_TEST"
    }
    assert {path.name for path in tmp_path.iterdir()} <= {"probe.whl", "target.whl"}


def run(capsys: pytest.CaptureFixture[str], *args: str, code: int = 1) -> str:
    with pytest.MonkeyPatch.context() as patch, pytest.raises(SystemExit) as stopped:
        patch.setattr(sys, "argv", ["maxitor", "extension", "check", *args])
        launch.main()
    out, err = capsys.readouterr()
    assert stopped.value.code == code, (out, err)
    assert "Traceback" not in err and "do-not-echo" not in out + err
    if code:
        assert err and not out
        return err
    assert not err
    return out


def test_explicit_build_wins_at_the_same_version(wheels: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    args = ("probe.whl", "--core", INSTALLED)
    missing = run(capsys, *args)
    assert "probe-read" in missing and INSTALLED in missing
    out = run(capsys, *args, "--core-wheel", "target.whl", code=0)
    for item in (
        "maxitor-extension-probe",
        "id=probe",
        "1.0.0",
        INSTALLED,
        hashlib.sha256(wheels.extension()).hexdigest(),
        "MAXITOR_PROBE_LABEL secret=false",
        "MAXITOR_PROBE_KEY secret=true",
        "probe-read.version",
    ):
        assert item in out


def test_another_version_needs_a_wheel(wheels: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    args = ("probe.whl", "--core", "4.99.0")
    err = run(capsys, *args, code=2)
    assert INSTALLED in err and "4.99.0" in err and "--core-wheel" in err
    mismatch = run(capsys, *args, "--core-wheel", "target.whl")
    assert INSTALLED in mismatch and "4.99.0" in mismatch
    Path("target.whl").write_bytes(wheels.core("4.99.0"))
    assert "4.99.0" in run(capsys, *args, "--core-wheel", "target.whl", code=0)


def test_no_socket_request_and_connection_only(wheels: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    args = ("probe.whl", "--core", INSTALLED)
    Path("probe.whl").write_bytes(wheels.extension(wheels.PASSPORT.replace(b"[version]", b"{}")))
    assert "probe-read" in run(capsys, *args)
    out = run(capsys, *args, "--core-wheel", "target.whl", code=0)
    assert "probe-read" in out and "probe-read.version" not in out
    Path("probe.whl").write_bytes(wheels.extension(wheels.PASSPORT.split(b"sockets:")[0] + b"sockets: {}"))
    assert "probe-read" not in run(capsys, *args, code=0)
    Path("target.whl").write_bytes(wheels.core(INSTALLED, catalog=None))
    assert "extension-sockets.yaml" in run(capsys, *args, "--core-wheel", "target.whl")


@pytest.mark.parametrize(
    ("release", "key", "navigation"), [("4.7.0", "CORE_470", [3]), ("4.21.1", "CORE_4211", [3, 4])]
)
def test_pre_socket_builds_have_their_own_passport(
    wheels: ModuleType, release: str, key: str, navigation: list[int]
) -> None:
    wheel = Path("target.whl")
    wheel.write_bytes(wheels.core(release, passport=getattr(wheels, key), catalog=None))
    with pytest.raises(ValueError, match="format 2"):
        select_core(release, wheel)
    wheel.write_bytes(wheels.core(release, passport=wheels.CORE_V2.replace(b"navigation: [3, 4]", f"navigation: {navigation}".encode())))
    assert select_core(release, wheel).passport.reads["navigation"] == navigation


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("missing", "target.whl"),
        ("invalid", "wheel"),
        ("distribution", "alien"),
        ("additional", "METADATA"),
        ("passport", "maxitor-core.yaml"),
        ("catalog", "extension-sockets.yaml"),
    ],
)
def test_no_fallback_to_installed(
    wheels: ModuleType, capsys: pytest.CaptureFixture[str], case: str, reason: str
) -> None:
    target = Path("target.whl")
    target.unlink()
    # This package succeeds with the installed build. Falling back would give a false acceptance.
    Path("probe.whl").write_bytes(wheels.extension(wheels.PASSPORT.split(b"sockets:")[0] + b"sockets: {}"))
    if case != "missing":
        target.write_bytes(
            {
                "invalid": b"no zip",
                "distribution": wheels.core(INSTALLED, name="alien"),
                "additional": wheels.core(INSTALLED, changes={"second-1.dist-info/METADATA": b"Name: second"}),
                "passport": wheels.core(INSTALLED, changes={"maxitor/core/maxitor-core.yaml": None}),
                "catalog": wheels.core(INSTALLED, catalog=None),
            }[case]
        )
    assert reason in run(capsys, "probe.whl", "--core", INSTALLED, "--core-wheel", "target.whl")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b"id: maxitor", b"id: other"),
        (b"passport: 2", b"passport: 1"),
        (b"passport: 2", b"passport: true"),
        (b"sdk: 2", b"sdk: false"),
        (b"sdk: 2", b"sdk: 0"),
        (b"reads:", b"unknown:"),
        (b"navigation: [3, 4]", b"navigation: []"),
        (b"navigation: [3, 4]", b"navigation: [true]"),
        (b"navigation: [3, 4]", b"navigation: [3, 3]"),
        (b"navigation: [3, 4]", b""),
    ],
)
def test_invalid_target_passport(
    wheels: ModuleType, capsys: pytest.CaptureFixture[str], old: bytes, new: bytes
) -> None:
    Path("target.whl").write_bytes(wheels.core(INSTALLED, passport=wheels.CORE_V2.replace(old, new)))
    assert "maxitor-core.yaml" in run(capsys, "probe.whl", "--core", INSTALLED, "--core-wheel", "target.whl")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b"format: 1", b"format: 2"),
        (b"format: 1", b"format: true"),
        (b"sockets:", b"wrong:"),
        (b"Report the core release", b"' '"),
        (b"capacity: 1", b"capacity: true"),
        (b"capacity: 1", b"capacity: 0"),
        (b"capacity: 1", b"unknown: 1"),
        (b"[probe]", b"[]"),
        (b"[probe]", b"[Bad]"),
        (b"[probe]", b"[probe, probe]"),
        (b"[version]", b"[version, version]"),
        (b"[version]", b"[1]"),
        (b"probe-read:", b"probe-read: {}\n  probe-read:"),
    ],
)
def test_invalid_catalog(wheels: ModuleType, capsys: pytest.CaptureFixture[str], old: bytes, new: bytes) -> None:
    Path("target.whl").write_bytes(wheels.core(INSTALLED, catalog=wheels.CATALOG.replace(old, new)))
    assert "extension-sockets.yaml" in run(capsys, "probe.whl", "--core", INSTALLED, "--core-wheel", "target.whl")


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        (b"[probe]", b"[other]", "consumer"),
        (b"[version]", b"[sdk]", "probe-read.version"),
    ],
)
def test_contract_denies_request(
    wheels: ModuleType, capsys: pytest.CaptureFixture[str], old: bytes, new: bytes, reason: str
) -> None:
    Path("target.whl").write_bytes(wheels.core(INSTALLED, catalog=wheels.CATALOG.replace(old, new)))
    err = run(capsys, "probe.whl", "--core", INSTALLED, "--core-wheel", "target.whl")
    assert "probe" in err and "probe-read" in err and reason in err


def test_range_and_import_refusals(wheels: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    args = ("probe.whl", "--core", INSTALLED, "--core-wheel", "target.whl")
    Path("probe.whl").write_bytes(wheels.extension(wheels.PASSPORT.replace(b">=4.22,<5", b"<4")))
    err = run(capsys, *args)
    assert "probe" in err and "<4" in err and INSTALLED in err
    Path("probe.whl").write_bytes(wheels.extension(source=b"import maxitor.core.storage"))
    err = run(capsys, *args)
    assert "maxitor_probe/__init__.py" in err and "maxitor.core.storage" in err


def test_invalid_usage_and_input(wheels: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    assert "--core" in run(capsys, "probe.whl", code=2)
    assert "--core" in run(capsys, "probe.whl", "--core", "invalid", code=2)
    assert "absent.whl" in run(capsys, "absent.whl", "--core", INSTALLED)
    Path("probe.whl").write_bytes(wheels.extension(b"settings: [do-not-echo"))
    assert "maxitor-extension.yaml" in run(capsys, "probe.whl", "--core", INSTALLED)
