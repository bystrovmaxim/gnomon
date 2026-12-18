"""A populated local marketplace can gain an independent journal without changing any installation."""

import importlib.util
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("core_stand_events", ROOT / "scripts/core_stand_events.py")
assert SPEC is not None and SPEC.loader is not None
stand = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(stand)
DASHBOARD = "maxitor-plugin-dashboard"
NOTES = "maxitor-plugin-template"
JOURNAL = "maxitor-plugin-event-log"


def _purl(project: str) -> str:
    with (ROOT / "packages" / project / "pyproject.toml").open("rb") as stream:
        version = tomllib.load(stream)["project"]["version"]
    return f"pkg:generic/{project}@{version}?checksum=sha256:" + "a" * 64


def test_existing_notes_still_gets_the_journal_offer(monkeypatch):
    calls = []
    monkeypatch.setattr(stand.subprocess, "check_output", lambda *a, **kw: _purl(NOTES) + "|hash|active\n")
    monkeypatch.setattr(stand, "diagram_offers", lambda rows, work: [])
    monkeypatch.setattr(stand, "build", lambda project, folder: folder / f"{project}.whl")
    monkeypatch.setattr(stand.subprocess, "run", lambda args, *, check: calls.append([str(arg) for arg in args]))
    stand.publish("local-stand")
    command, dashboard = calls
    assert [Path(part).name for part in dashboard] == ["maxitor-plugin-installer", "add-wheel", DASHBOARD + ".whl"]
    assert [Path(part).name for part in command] == ["maxitor-plugin-installer", "add-wheel", JOURNAL + ".whl"]


def test_legacy_notes_does_not_hide_the_current_release():
    assert stand.missing_plugins([_purl(JOURNAL), f"pkg:generic/{NOTES}@0.16.0"]) == [NOTES, DASHBOARD]


def test_restarting_a_prepared_marketplace_has_no_work():
    assert stand.missing_plugins([_purl(JOURNAL), _purl(NOTES), _purl(DASHBOARD)]) == []


def test_diagrams_require_manual_installation_and_exact_bytes(monkeypatch):
    submitted = []
    catalog = [_purl(NOTES) + "|hash|active", _purl(JOURNAL) + "|hash|active", _purl(DASHBOARD) + "|hash|active"]

    def build_example(project, folder):
        name = project.replace("-", "_")
        version = _purl(project).partition("@")[2].partition("?")[0]
        path = folder / f"{name}-{version}-py3-none-any.whl"
        path.write_bytes(project.encode())
        return path

    def submit(args, *, check):
        assert check and args[1] == "add-wheel"
        item = stand.pin(args[-1])
        submitted.append(item["package"])
        catalog.append(_purl(item["package"]) + "|" + item["sha256"] + "|draft")

    monkeypatch.setattr(stand, "build", build_example)
    monkeypatch.setattr(stand.subprocess, "check_output", lambda *a, **kw: "\n".join(catalog))
    monkeypatch.setattr(stand.subprocess, "run", submit)
    stand.publish("demo")
    assert submitted == list(stand.DIAGRAMS)
    stand.publish("demo")
    catalog[:] = [row.replace("|draft", "|active") for row in catalog]
    stand.publish("demo")
    assert submitted == list(stand.DIAGRAMS)
    previous = catalog[3].partition("@")[0] + "@0.9.0|older|active"
    catalog[3] = previous
    stand.publish("demo")
    assert submitted == [*stand.DIAGRAMS, stand.DIAGRAMS[0]]
    assert previous in catalog
    catalog.pop()
    catalog[4] = catalog[4].split("|")[0] + "|different|active"
    with pytest.raises(ValueError, match=r"diagram-b .*different.*Raise"):
        stand.publish("demo")
    assert len(submitted) == 3  # B's conflict was detected before submitting A again.
    assert all(project not in str(stand.PLUGINS) for project in stand.DIAGRAMS)


def test_diagram_wheels_are_not_in_the_core_profile(monkeypatch, tmp_path):
    """The marketplace setup cannot turn an example into a core dependency or a grant."""
    def wheel(project, folder):
        folder.mkdir(exist_ok=True)
        path = folder / (project.replace("-", "_") + "-1.0.0-py3-none-any.whl")
        path.write_bytes(project.encode())
        return path

    monkeypatch.setattr(stand, "build", wheel)
    monkeypatch.setattr(stand, "dependencies", lambda folder, bundle: None)
    profile = stand.profile(tmp_path)
    manifest = (tmp_path / "bundle/manifest.json").read_text()
    for project in stand.DIAGRAMS:
        assert project not in profile.read_text() + manifest
        assert project.replace("-", "_") not in profile.read_text() + manifest

def test_journal_stand_offers_both_examples_without_installation(monkeypatch):
    commands = []
    monkeypatch.setattr(stand.subprocess, "check_output", lambda *a, **kw: _purl(JOURNAL) + "|hash|active")
    monkeypatch.setattr(stand, "diagram_offers", lambda rows, work: [])
    monkeypatch.setattr(stand, "build", lambda project, folder: folder / (project + ".whl"))
    monkeypatch.setattr(stand.subprocess, "run", lambda args, *, check: commands.append((args[1], args[2].name)))
    stand.publish("isolated")
    assert commands == [("add-wheel", project + ".whl") for project in (NOTES, DASHBOARD)]
