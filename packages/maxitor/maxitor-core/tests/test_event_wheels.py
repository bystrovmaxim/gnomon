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


@pytest.fixture(scope="module")
def optional_releases(tmp_path_factory):
    from tests.events_host.optional_build import build

    return build(tmp_path_factory.mktemp("optional-wheels"))


def test_format_six_wheels_admit_only_the_standalone_project_without_other_plugins(optional_releases):
    import os
    import subprocess
    import sys
    from importlib.metadata import version
    from pathlib import Path

    from tests.events_host.optional_build import OBSERVER, WRITER, writer_catalog

    def check(project, *catalogs):
        return subprocess.run(
            [
                Path(sys.executable).with_name("maxitor"),
                "plugin",
                "check",
                project,
                "--core",
                version("maxitor"),
                "--extension",
                "events=1.5.0",
                *catalogs,
            ],
            env={**os.environ, "PYTHONPATH": ""},
            capture_output=True,
            text=True,
        )

    releases = []
    for variant in ("standalone", "mixed"):
        path = optional_releases[variant]
        contents = read_wheel(path.read_bytes())
        assert contents.passport["id"] == OBSERVER and contents.passport["passport"] == 6
        assert contents.plugin_schema().table("observation_counts")
        assert contents.contract["version"] == contents.dist_version
        assert len(contents.contract["receivers"]) == (2 if variant == "standalone" else 4)
        releases.append(
            (contents.dist_version, hashlib.sha256(path.read_bytes()).hexdigest(), contents.contract["graph_sha256"])
        )
        project = path.parent / "project"
        result = check(project)
        if variant == "standalone":
            assert result.returncode == 0 and result.stdout.count("pending") == 2, result.stdout + result.stderr
            source = Path(__file__).parent / "events_host/fixtures/optional_observer"
            assert check(source).returncode == 0
            document = source / "src/optional_observer/event-contract.json"
            assert contents.contract == json.loads(document.read_bytes())
        else:
            assert result.returncode == 1 and WRITER in result.stdout, result.stdout + result.stderr
            result = check(project, "--event-catalog", writer_catalog(optional_releases))
            assert result.returncode == 0, result.stdout + result.stderr
    assert all(first != second for first, second in zip(*releases, strict=True))


def test_additive_writer_and_both_dependency_kinds_have_immutable_public_evidence(optional_releases):
    from maxitor_plugin_sdk.events.inventory import read_catalogs
    from maxitor_plugin_sdk.events.subscription import review_subscriptions

    from tests.events_host.optional_build import WRITER, writer_catalog

    early, later = read_catalogs([writer_catalog(optional_releases)]).writers
    assert list(early.contract["events"]) == [WRITER + ":ItemAddedEvent"]
    assert set(later.contract["events"]) == {WRITER + ":ItemAddedEvent", WRITER + ":ItemRenamedEvent"}
    for variant, expected in (("separate", (1, 2)), ("grouped", (0, 1)), ("overlap", (2, 2))):
        contents = read_wheel(optional_releases[variant].read_bytes())
        for writer, active in zip((early, later), expected, strict=True):
            checks = review_subscriptions(contents.passport, contents.contract["receivers"], [writer])
            assert sum(review.status == "compatible" for review in checks) == active
    optional = read_wheel(optional_releases["optional"].read_bytes())
    mixed = read_wheel(optional_releases["mixed"].read_bytes())
    assert mixed.passport["events"] == optional.passport["events"]
    assert mixed.contract["receivers"] == optional.contract["receivers"]
    assert mixed.passport["dependencies"][-1].get("optional") is None
    assert optional.passport["dependencies"][-1]["optional"]
    assert all(read_wheel(path.read_bytes()).contract for path in optional_releases.values())


def test_packaged_observer_receipts_follow_the_effect_and_the_verified_organization(optional_releases):
    import os
    import subprocess
    import sys
    from pathlib import Path

    from tests.events_host.installation import local_only
    from tests.events_host.plugin_database import isolated_server, prepare_plugin

    host = Path(__file__).parent / "events_host"
    local_only()
    with isolated_server() as postgres:
        for variant, expected in (("standalone", 2), ("mixed", 4), ("wildcard", 3)):
            wheel_path = optional_releases[variant]
            schema = read_wheel(wheel_path.read_bytes()).plugin_schema()
            dsn = prepare_plugin(postgres, schema)
            result = subprocess.run(
                [sys.executable, host / "fixtures/check_observer.py", "--optional", variant],
                env={**os.environ, "PYTHONPATH": os.pathsep.join((str(wheel_path.parent / "unpacked"), str(host)))},
                input=dsn,
                capture_output=True,
                text=True,
            )
            assert result.returncode == 0, (variant, result.returncode)
            assert json.loads(result.stdout.splitlines()[-1]) == {"count": expected}
