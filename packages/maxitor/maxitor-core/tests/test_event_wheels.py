"""Offline wheel evidence must match the owner, digest, API and declared SDK."""

import hashlib
import io
import json
from zipfile import ZipFile

import pytest
from maxitor.core.plugins.wheel import WheelRefusedError, read_wheel
from maxitor_plugin_sdk.events.catalog import MAX_CONTRACT_BYTES, verify_loaded

from tests.plugin_wheels import PASSPORT, wheel

PATH = "maxitor_notes/event-contract.json"
META = "maxitor_notes-0.4.0.dist-info/METADATA"
RELEASE = {
    "version": "0.4.0",
    "producer": "run.aoa.maxitor.notes",
    "graph_version": "2.1",
    "graph_sha256": "a" * 64,
    "capture": False,
    "events": {},
    "receivers": {},
    "catalog": {},
}


def artifact(**changes):
    return wheel(
        {
            "maxitor_notes/maxitor-plugin.yaml": PASSPORT.replace("sdk: 1", "sdk: 2"),
            META: "Name: maxitor-notes\nVersion: 0.4.0\nRequires-Dist: maxitor-plugin-sdk>=2,<3\n",
            PATH: json.dumps(RELEASE),
            "maxitor_notes/__init__.py": "raise AssertionError('wheel imported')",
            **changes,
        }
    )


def test_verified_without_extraction(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data = artifact()
    contents = read_wheel(data, expected_sha256=hashlib.sha256(data).hexdigest())
    assert contents.contract == RELEASE
    assert read_wheel(wheel()).contract is None
    with pytest.raises(WheelRefusedError, match="digest"):
        read_wheel(data, expected_sha256="0" * 64)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "value",
    [
        None,
        "{}",
        "x" * (MAX_CONTRACT_BYTES + 1),
        '{"version":"1","version":"2"}',
        *[
            json.dumps({**RELEASE, **change})
            for change in (
                {"producer": "another.plugin"},
                {"version": "1.1.1"},
                {"capture": 1},
                {"graph_sha256": "invalid"},
                {"grant": True},
                {"receivers": {"/ghost": {}}},
                {"events": {"GhostEvent": {}}},
            )
        ],
    ],
)
def test_invalid_evidence(value):
    with pytest.raises(WheelRefusedError):
        read_wheel(artifact(**{PATH: value}))


def test_duplicate_and_other_module():
    buffer = io.BytesIO(artifact())
    with pytest.warns(UserWarning, match="Duplicate"), ZipFile(buffer, "a") as archive:
        archive.writestr(PATH, "{}")
    for data in (buffer.getvalue(), artifact(**{"other/event-contract.json": "{}"})):
        with pytest.raises(WheelRefusedError):
            read_wheel(data)


@pytest.mark.parametrize("requires", ["", "maxitor-plugin-sdk>=1,<2", "maxitor-plugin-sdk>=3"])
def test_sdk_mismatch(requires):
    with pytest.raises(WheelRefusedError, match="SDK"):
        read_wheel(artifact(**{META: f"Name: maxitor-notes\nVersion: 0.4.0\nRequires-Dist: {requires}\n"}))


def test_live_projection_must_reproduce_all_claimed_routes():
    with pytest.raises(ValueError, match="receivers"):
        verify_loaded({**RELEASE, "receivers": {"/missing": {}}}, RELEASE, 2, 2)
    with pytest.raises(ValueError, match="SDK"):
        verify_loaded(RELEASE, RELEASE, 1, 2)


def test_duplicate_passport():
    buffer = io.BytesIO(artifact())
    with pytest.warns(UserWarning, match="Duplicate"), ZipFile(buffer, "a") as archive:
        archive.writestr("maxitor_notes/maxitor-plugin.yaml", PASSPORT)
    with pytest.raises(WheelRefusedError, match="duplicate"):
        read_wheel(buffer.getvalue())


def test_reserved_journal_requires_its_reviewed_distribution_and_single_entry():
    import yaml
    from maxitor_plugin_sdk.events.journal_event import JournalEvent

    doc = yaml.safe_load(PASSPORT)
    owner = "maxitor_event_log"
    path = "/events/organization"
    doc.update(
        passport=5,
        sdk=2,
        id="io.github.bystrovmaxim.event-log",
        name="event_log",
        dependencies=[{"extension": "events", "version": ">=1,<2"}],
        events={"journal": {"scope": "organization", "receiver": path}},
        backend={"app": f"{owner}.app:create_app"},
    )
    key = "maxitor_plugin_event_log-0.4.0.dist-info/"
    binding = {
        "action": "maxitor_event_log.ReceiveAction",
        "path": path,
        "route": "/p/event_log/api/{organization}" + path,
        "roles": ["maxitor_plugin_sdk.events.events_role.EventsRole"],
        "subscriptions": [{"scope": "organization"}],
        "envelope": JournalEvent.model_json_schema(),
    }
    evidence = {**RELEASE, "producer": doc["id"], "receivers": {path: binding}}
    entries = key + "entry_points.txt"
    files = {
        META: None,
        PATH: None,
        "maxitor_notes/maxitor-plugin.yaml": None,
        key + "METADATA": "Name: maxitor-plugin-event-log\nVersion: 0.4.0\nRequires-Dist: maxitor-plugin-sdk>=2,<3\n",
        entries: "[maxitor.plugins]\nevent_log = maxitor_event_log\n",
        owner + "/maxitor-plugin.yaml": yaml.safe_dump(doc),
        owner + "/event-contract.json": json.dumps(evidence),
    }
    assert read_wheel(wheel(files)).contract == evidence
    for entry in (None, "[maxitor.plugins]\nevent_log = unreviewed\n", files[entries] + "other = other\n"):
        with pytest.raises(WheelRefusedError, match="entry"):
            read_wheel(wheel({**files, entries: entry}))
