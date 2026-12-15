# packages/maxitor/tools/plugin-installer/tests/test_extension_profile.py
"""Setup reviews the whole dependency graph, prior identities and private inputs before any writes."""

import json
import os
from dataclasses import replace
from pathlib import Path

import pytest
from maxitor.core.schemas import CoreSchemas
from maxitor.plugin_installer.extensions.review import review
from maxitor_plugin_sdk.extensions.lock import read_lock

from .extension_bundle import Bundle


@pytest.fixture
def bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Bundle:
    monkeypatch.setenv("PROBE_KEY", "do-not-log")
    return Bundle(tmp_path)


def test_empty_initial_install_and_omissions(bundle: Bundle) -> None:
    selected = review(bundle.write()).lock("a" * 32)
    bundle.profile["extensions"] = []
    empty = review(bundle.write())
    assert empty.extensions == () and empty.core.package == "maxitor"
    with pytest.raises(ValueError, match="probe"):
        review(bundle.path, selected)
    with pytest.raises(ValueError, match=r"other.*probe"):
        review(bundle.path, selected, [replace(selected.extensions[0], id="other", package="second")])


@pytest.mark.parametrize("field", ["manifest", "sha256", "core", "extensions"])
def test_required_selection(bundle: Bundle, field: str) -> None:
    del (bundle.profile if field in bundle.profile else bundle.profile["core"])[field]
    with pytest.raises(ValueError):
        review(bundle.write())


@pytest.mark.parametrize(
    "case",
    [
        "duplicate-id",
        "duplicate-name",
        "unnormalized",
        "digest",
        "metadata",
        "escape",
        "link",
        "collision",
        "reserved",
        "unknown",
        "secret",
        "missing",
        "both",
        "empty",
        "installer",
        "duplicate-key",
    ],
)
def test_invalid_profile_is_redacted(bundle: Bundle, case: str) -> None:
    item = bundle.entry
    settings = item["settings"]
    key = "MAXITOR_PROBE_KEY"
    if case.startswith("duplicate-") and case != "duplicate-key":
        bundle.profile["extensions"].append(dict(item, id="other" if case == "duplicate-name" else "probe"))
    elif case == "unnormalized":
        item["package"] = "Maxitor_Extension.Probe"
    elif case == "digest":
        item["sha256"] = "0" * 64
    elif case == "metadata":
        item["version"] = "2.0.0"
    elif case == "escape":
        item["wheel"] = "../" + item["wheel"]
    elif case == "link":
        path = bundle.path.parent / item["wheel"]
        path.symlink_to(path.rename(path.with_suffix(".saved")))
    elif case in {"reserved", "unknown"}:
        settings["MAXITOR_EXTENSION_DB_PASSWORD" if case == "reserved" else "UNKNOWN"] = "do-not-log"
    elif case not in {"collision", "duplicate-key"}:
        settings[key] = {
            "secret": "do-not-log",
            "missing": {"env": "UNSET_127"},
            "empty": "",
            "both": {"env": "PROBE_KEY", "file": "private"},
            "installer": {"env": "MAXITOR_INSTALLER_DSN"},
        }[case]
    path = bundle.write()
    if case == "duplicate-key":
        path.write_text(path.read_text() + "\ncore: do-not-log\n")
    with pytest.raises(ValueError) as error:
        review(path, schemas=CoreSchemas(platform="ext_probe") if case == "collision" else CoreSchemas())
    assert "do-not-log" not in str(error.value)


@pytest.mark.parametrize(
    "case",
    [
        "manifest-digest",
        "duplicate",
        "transitive",
        "bad-pin",
        "identity",
        "escape",
        "absolute",
        "link",
        "malformed",
        "extra-field",
        "wrong-format",
        "duplicate-field",
        "unused",
    ],
)
def test_manifest(bundle: Bundle, case: str) -> None:
    pins = bundle.manifest["dependencies"]
    raw = None
    if case == "duplicate":
        pins.append(pins[0])
    elif case == "transitive":
        pins.pop()
    elif case == "bad-pin":
        pins[0]["sha256"] = "a" * 64
    elif case == "identity":
        pins[0]["package"] = "other"
    elif case in {"escape", "absolute"}:
        pins[0]["wheel"] = ("../bundle/" if case == "escape" else str(bundle.folder) + "/") + pins[0]["wheel"]
    elif case == "link":
        path = bundle.folder / pins[0]["wheel"]
        path.symlink_to(path.rename(path.with_suffix(".saved")))
    elif case == "malformed":
        raw = b"unknown"
    elif case == "extra-field":
        bundle.manifest["unexpected"] = 1
    elif case == "wrong-format":
        bundle.manifest["format"] = True
    elif case == "duplicate-field":
        raw = b'{"format":1,' + json.dumps(bundle.manifest).encode()[1:]
    elif case == "unused":
        from .extension_bundle import pin, wheels

        pins.append(pin(bundle.folder, "unused", "1.0", wheels.wheel("unused", "1.0", {})))
    bundle.save_manifest(raw)
    if case == "manifest-digest":
        bundle.profile["core"]["sha256"] = "a" * 64
    with pytest.raises(ValueError):
        review(bundle.write())


def test_secret_source_and_private_mode(bundle: Bundle, monkeypatch: pytest.MonkeyPatch) -> None:
    key = "MAXITOR_PROBE_KEY"
    assert review(bundle.write()).extensions[0].settings[key] == "do-not-log"
    private = bundle.path.parent / "key"
    private.write_text("a $literal\nsecond")
    bundle.entry["settings"][key] = {"file": "key"}
    private.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        review(bundle.write())
    private.chmod(0o600)
    assert review(bundle.path).extensions[0].settings[key] == private.read_text()
    monkeypatch.setenv("PROBE_KEY", "")
    bundle.entry["settings"][key] = {"env": "PROBE_KEY"}
    with pytest.raises(ValueError):
        review(bundle.write())
    assert key not in os.environ


def test_no_package_takeover_or_rebuilt_extension(bundle: Bundle) -> None:
    lock = review(bundle.write()).lock("a" * 32)
    for change in ({"package": "taken"}, {"id": "another"}, {"sha256": "0" * 64}):
        with pytest.raises(ValueError):
            review(bundle.path, enabled=[replace(lock.extensions[0], **change)])


def test_core_dependency_constraint_uses_actual_metadata(bundle: Bundle) -> None:
    from .extension_bundle import pin, wheels

    bundle.manifest["dependencies"][-1] = pin(bundle.folder, "last", "2.0", wheels.wheel("last", "2.0", {}))
    bundle.save_manifest()
    with pytest.raises(ValueError, match=r"first requires last==1, pinned 2\.0"):
        review(bundle.write())


def test_lock_is_closed_and_contains_only_public_facts(bundle: Bundle) -> None:
    lock = review(bundle.write()).lock("a" * 32)
    raw = lock.encode()
    assert b"do-not-log" not in raw and b"PROBE_KEY" not in raw and b"settings" not in raw
    assert read_lock(raw) == lock
    document = json.loads(raw)
    for bad in (
        dict(document, generation="../bad"),
        dict(document, extensions=document["extensions"] * 2),
        dict(document, settings={}),
        dict(document, format=1.0),
    ):
        with pytest.raises(ValueError):
            read_lock(json.dumps(bad).encode())
    with pytest.raises(ValueError):
        read_lock(b'{"format":1,' + raw[1:])
