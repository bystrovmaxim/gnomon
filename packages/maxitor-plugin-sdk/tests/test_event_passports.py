"""One core passport reader for installed packages, explicit targets and the public action."""

from __future__ import annotations

from importlib.metadata import version
from pathlib import Path

import pytest
import yaml
from maxitor_plugin_sdk.checks import passport_problems
from maxitor_plugin_sdk.compat import CorePassport
from maxitor_plugin_sdk.core_target import select_core

from tests import extension_wheels

ROOT = Path(__file__).resolve().parents[2]
NOTES = ROOT / "maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml"
CORE = ROOT / "maxitor/maxitor-core/maxitor/core/maxitor-core.yaml"


def document():
    return {**yaml.safe_load(CORE.read_bytes()), "version": version("maxitor")}


def test_installed_and_wheel_keep_the_same_offers(tmp_path):
    expected = CorePassport.of(document())
    assert expected.plugin_sdk_majors == (1, 2)
    assert expected.sends[0]["organization_field"] == "organization_id"
    assert select_core(expected.version).passport == expected
    target = tmp_path / "core.whl"
    current = extension_wheels.CORE_V2.replace(b"[3, 4, 5]", b"[3, 4, 5, 6, 7]")
    target.write_bytes(extension_wheels.core(expected.version, passport=current))
    assert select_core(expected.version, target).passport == expected
    target.write_bytes(extension_wheels.core(expected.version, passport=extension_wheels.CORE_4211))
    with pytest.raises(ValueError, match="format 2"):
        select_core(expected.version, target)


@pytest.mark.parametrize(
    "field,wrong",
    [
        ("passport", None),
        ("passport", 1),
        ("passport", 8),
        ("sdk", True),
        ("plugin_sdk_majors", None),
        ("plugin_sdk_majors", []),
        ("plugin_sdk_majors", [2, 2]),
        ("plugin_sdk_majors", [1]),
        ("plugin_sdk_majors", [True, 2]),
        ("plugin_sdk_majors", [2, 0]),
        ("events", {}),
        ("events", {"sends": [{}]}),
        ("unknown", 1),
    ],
)
def test_closed_core_document(field, wrong):
    data = document()
    if wrong is None:
        del data[field]
    else:
        data[field] = wrong
    with pytest.raises(ValueError, match=field):
        CorePassport.of(data)


def incoming():
    data = yaml.safe_load(NOTES.read_bytes())
    data.pop("references")
    data.update(
        passport=5,
        sdk=2,
        dependencies=[{"extension": "events", "version": ">=1,<2"}],
        events={
            "receives": [
                {
                    "from": "core",
                    "events": ["InvitationAcceptedEvent"],
                    "channels": ["business"],
                    "levels": ["info"],
                    "receiver": "/events/new",
                }
            ]
        },
    )
    return data


@pytest.mark.parametrize("key", ["events", "channels", "levels"])
def test_each_dimension_is_required(key):
    data = incoming()
    selector = data["events"]["receives"][0]
    assert not passport_problems(data)
    for value in ("any", [], None, ["invalid!"]):
        if value is None:
            selector.pop(key)
        else:
            selector[key] = value
        assert bool(passport_problems(data)) == (value != "any")


def test_formats_and_extension_requirements():
    for number in (3, 4):
        data = incoming()
        data.update(passport=number, dependencies=[])
        assert passport_problems(data)
        del data["events"]
        assert not passport_problems(data)
    for change in (
        {"dependencies": []},
        {"sdk": 1},
        {"receives": []},
        {"events": {}},
        {"events": {"sends": [{"event": "BadEvent", "levels": ["info"], "channels": ["missing"]}]}},
    ):
        assert passport_problems({**incoming(), **change})
    data = incoming()
    data["events"]["receives"][0]["levels"] = ["unknown"]
    assert passport_problems(data)


def test_distinct_closed_delivery_inputs_and_position_bounds():
    from maxitor_plugin_sdk.events.journal_event import JournalEvent
    from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
    from maxitor_plugin_sdk.events.received_event import ReceivedEvent
    from pydantic import BaseModel, ConfigDict, ValidationError

    class RenamedEvent(BaseModel):
        model_config = ConfigDict(frozen=True, extra="forbid")
        title: str

    data = dict(
        id="019b76da-a800-7001-8000-000000000025",
        writer="core",
        event="RenamedEvent",
        channel="business",
        level="info",
        written_at="2026-01-01T00:00:00Z",
        position=2,
        acknowledged_mark=1,
    )
    named = dict(data, fields={"title": "A"}, envelope_kind="named")
    assert ReceivedEvent[RenamedEvent](**named).fields.title == "A"
    assert ReceivedAnyEvent(**dict(named, envelope_kind="any")).fields["title"] == "A"
    assert JournalEvent(**data).position == 2
    for model, row in [
        (ReceivedAnyEvent, named),
        (JournalEvent, named),
        (JournalEvent, dict(data, detail={"title": "A"})),
        (JournalEvent, dict(data, acknowledged_mark=3)),
        (JournalEvent, dict(data, position=0)),
        (ReceivedEvent[RenamedEvent], dict(named, fields={"title": "A", "other": 3})),
    ]:
        with pytest.raises(ValidationError):
            model.model_validate(row)


@pytest.mark.parametrize("change", ["missing", "copy", "offer", "organization_field", "legacy"])
def test_catalog_validates_every_core_without_fallback(tmp_path, change):
    import json
    from hashlib import sha256
    from io import BytesIO
    from zipfile import ZipFile

    from maxitor_plugin_sdk.events.inventory import read_catalogs

    release = version("maxitor")
    key = "maxitor/core/event-contract.json"
    original = extension_wheels.core(release)
    with ZipFile(BytesIO(original)) as source:
        contract = json.loads(source.read(key))
    if change == "legacy":
        raw = extension_wheels.core(release, passport=extension_wheels.CORE_4211)
    elif change in ("missing", "copy"):
        changes = {key: None} if change == "missing" else {"other/event-contract.json": json.dumps(contract).encode()}
        raw = extension_wheels.core(release, changes=changes)
    else:
        for section in ["catalog", "events"]:
            event = contract[section]["core:InvitationAcceptedEvent"]
            if change == "offer":
                event["pairs"] = []
            else:
                del event["payload"]["properties"]["organization_id"]
        raw = extension_wheels.core(release, changes={key: json.dumps(contract).encode()})
    path = tmp_path / "catalog.json"
    (tmp_path / "core.whl").write_bytes(raw)
    path.write_text(
        json.dumps(
            {"releases": [{"id": "core", "version": release, "wheel": "core.whl", "sha256": sha256(raw).hexdigest()}]}
        )
    )
    with pytest.raises(ValueError):
        read_catalogs([path])
