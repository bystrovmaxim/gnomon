# packages/maxitor-plugin-sdk/tests/test_extension_passport.py
"""Review the extension and its packaging as one release."""

import hashlib
import json

import pytest
import yaml
from jsonschema import Draft202012Validator
from maxitor_plugin_sdk.extensions.passport import SCHEMA, read_passport
from maxitor_plugin_sdk.extensions.wheel import review

from .extension_wheels import ENTRY, PACKAGE, PASSPORT, extension


def test_schema_and_release() -> None:
    Draft202012Validator.check_schema(json.loads(SCHEMA.read_bytes()))
    data = extension()
    release = review(data)
    assert release.name == "maxitor-extension-probe"
    assert release.sha256 == hashlib.sha256(data).hexdigest()
    assert release.package == "maxitor_probe"
    assert release.passport.id == "probe"
    assert release.passport.version == "1.0.0"
    assert release.passport.settings == {"MAXITOR_PROBE_LABEL": False, "MAXITOR_PROBE_KEY": True}
    assert release.passport.sockets == {"probe-read": ("version",)}
    assert review(extension(source=b"# change one file")).sha256 != release.sha256


def test_minimal_and_connection_only() -> None:
    assert read_passport(PASSPORT.replace(b"[version]", b"{}")).sockets == {"probe-read": ()}
    data = yaml.safe_load(PASSPORT)
    data.update(id="a" * 59, settings=[], sockets={})
    parsed = read_passport(yaml.safe_dump(data).encode())
    assert parsed.id == "a" * 59 and not parsed.settings and not parsed.sockets


@pytest.mark.parametrize("key", ["id", "version", "core", "database", "settings", "sockets"])
def test_missing_fields(key: str) -> None:
    data = yaml.safe_load(PASSPORT)
    del data[key]
    with pytest.raises(ValueError, match=key):
        read_passport(yaml.safe_dump(data).encode())


@pytest.mark.parametrize(
    ("key", "value"),
    [("id", key) for key in ["", "maxitor", "Probe", "_probe", "prоbe", "a-b", "a" * 60, "probe\n", 1]]
    + [
        ("role", "root"),
        ("schema", "maxitor"),
        ("version", "1.0"),
        ("version", "1.0.0.dev1"),
        ("version", "01.0.0"),
        ("version", 1),
        ("core", ""),
        ("core", "  "),
        ("core", ","),
        ("core", ">=broken"),
        ("database", {"migrations": "sql/", "role": "root"}),
        ("database", {"schema": "mine", "migrations": "sql/"}),
        ("database", {}),
        ("database", {"migrations": "../sql/"}),
        ("database", {"migrations": "/sql/"}),
        ("database", {"migrations": "."}),
        ("database", {"migrations": "x/../../sql/"}),
        ("settings", [{"name": "KEY", "secret": False}, {"name": "KEY", "secret": True}]),
        ("settings", [{"name": "KEY", "secret": 1}]),
        ("settings", [{"name": "KEY", "secret": "false"}]),
        ("settings", [{"name": "KEY"}]),
        ("settings", [{"name": "lower", "secret": True}]),
        ("settings", [{"name": "1X", "secret": False}]),
        ("settings", [{"name": "KEY", "secret": True, "value": "hidden"}]),
        ("sockets", []),
        ("sockets", {"probe-read": []}),
        ("sockets", {"probe-read": {"read": True}}),
        ("sockets", {"probe-read": ["version", "version"]}),
        ("sockets", {"probe-read": [1]}),
        ("sockets", {"bad socket": {}}),
        ("sockets", {"probe-read": [""]}),
    ],
)
def test_closed_passport(key: str, value: object) -> None:
    data = yaml.safe_load(PASSPORT)
    data[key] = value
    with pytest.raises(ValueError, match=r"maxitor-extension\.yaml") as refused:
        read_passport(yaml.safe_dump(data).encode())
    assert "hidden" not in str(refused.value)


@pytest.mark.parametrize(
    "name",
    [
        "MAXITOR_EXTENSION_DB_PASSWORD",
        "MAXITOR_INSTALLER_DSN",
        "MAXITOR_CORE_DSN",
        "MAXITOR_SESSION_SECRET",
        "MAXITOR_CORE_PASSWORD",
    ],
)
def test_cannot_replace_credentials(name: str) -> None:
    with pytest.raises(ValueError, match="settings"):
        read_passport(PASSPORT.replace(b"MAXITOR_PROBE_KEY", name.encode()))


@pytest.mark.parametrize(
    "entry",
    [
        b"",
        ENTRY.replace(b"probe =", b"other ="),
        ENTRY + b"other = pkg:bind\n",
        ENTRY + b"probe = maxitor_probe:other\n",
        ENTRY.replace(b":bind", b""),
        ENTRY.replace(b"probe =", b"Probe ="),
        ENTRY + b"[console_scripts]\nmaxitor = maxitor_probe:bind\n",
        ENTRY.replace(b"maxitor_probe:", b"foreign:"),
        ENTRY.replace(b"maxitor_probe:", b"maxitor_probe.missing:"),
        ENTRY.replace(b":bind", b":bind()"),
        ENTRY + b"[maxitor.extensions]\nprobe = pkg:bind\n",
    ],
)
def test_one_owned_entry_point(entry: bytes) -> None:
    with pytest.raises(ValueError, match=r"maxitor\.extensions"):
        review(extension(entry=entry))


@pytest.mark.parametrize(
    "change",
    [
        {PACKAGE + "maxitor-extension.yaml": None},
        {"unrelated/maxitor-extension.yaml": PASSPORT},
        {PACKAGE + "maxitor-extension.yaml": None, "other/maxitor-extension.yaml": PASSPORT},
        {PACKAGE + "migrations/0001_probe.sql": None},
        {PACKAGE + "migrations/0001_probe.sql": b"  "},
        {PACKAGE + "migrations/0001_probe.sql": b"\xff"},
        {"other-1.dist-info/entry_points.txt": ENTRY},
    ],
)
def test_required_members(change: dict[str, bytes | None]) -> None:
    with pytest.raises(ValueError):
        review(extension(changes=change))


def test_version_must_agree() -> None:
    with pytest.raises(ValueError, match=r"1\.0\.0.*1\.1\.0"):
        review(extension(version="1.1.0"))


def test_must_not_replace_an_installed_host_distribution() -> None:
    with pytest.raises(ValueError, match="maxitor-plugin-sdk"):
        review(extension(name="maxitor_plugin_sdk"))
