"""A populated local marketplace can gain an independent journal without changing any installation."""

import importlib.util
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("core_stand_events", ROOT / "scripts/core_stand_events.py")
assert SPEC is not None and SPEC.loader is not None
stand = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(stand)
NOTES = "maxitor-plugin-template"
JOURNAL = "maxitor-plugin-event-log"


def _purl(project: str) -> str:
    with (ROOT / "packages" / project / "pyproject.toml").open("rb") as stream:
        version = tomllib.load(stream)["project"]["version"]
    return f"pkg:generic/{project}@{version}?checksum=sha256:" + "a" * 64


def test_existing_notes_still_gets_the_journal_offer(monkeypatch):
    calls = []
    monkeypatch.setattr(stand.subprocess, "check_output", lambda *a, **kw: _purl(NOTES) + "\n")
    monkeypatch.setattr(stand, "build", lambda project, folder: folder / f"{project}.whl")
    monkeypatch.setattr(stand.subprocess, "run", lambda args, *, check: calls.append([str(arg) for arg in args]))
    stand.publish("local-stand")
    (command,) = calls
    assert [Path(part).name for part in command] == ["maxitor-plugin-installer", "add-wheel", JOURNAL + ".whl"]


def test_legacy_notes_does_not_hide_the_current_release():
    assert stand.missing_plugins([_purl(JOURNAL), f"pkg:generic/{NOTES}@0.16.0"]) == [NOTES]


def test_restarting_a_prepared_marketplace_has_no_work():
    assert stand.missing_plugins([_purl(JOURNAL), _purl(NOTES)]) == []
