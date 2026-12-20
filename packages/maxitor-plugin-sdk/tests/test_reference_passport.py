"""Reference declarations, peer evidence and legacy event contracts at the SDK boundary."""

import json
from dataclasses import FrozenInstanceError, replace
from hashlib import sha256

import pytest
import yaml
from maxitor_plugin_sdk.checks import SCHEMAS, passport_problems, read_plugin
from maxitor_plugin_sdk.compat import Change, CorePassport, PluginPassport, decide, decide_change
from maxitor_plugin_sdk.events.catalog import review_wheel
from maxitor_plugin_sdk.events.inventory import read_catalogs
from maxitor_plugin_sdk.events.projection import project
from maxitor_plugin_sdk.extensions.files import open_wheel
from maxitor_plugin_sdk.plugin_requirements import applicable_packages

from tests import test_event_subscriptions as events
from tests.extension_wheels import wheel
from tests.test_passport_6 import EXTENSION, OPTIONAL, PASSPORT

CORE = CorePassport("4.27.0", {"plugin-passport": [5, 6, 7]}, 2, (1, 2))
SDK = "maxitor-plugin-sdk>=2.4,<3"
SCHEMA = b"""schema: 1
tables:
  entry:
    description: A digest entry.
    columns:
      title: {type: text, nullable: false, description: Title}
"""
REQUIRED = {"id": OPTIONAL["id"], "version": OPTIONAL["version"], "source": {"pip": "stock-tools"}}
BASE = PASSPORT | {"passport": 7, "database": {"schema": "digest/schema.yaml"}}
USE = {"owner": OPTIONAL["id"], "target": "stock_item", "source": "entry", "relation": "attachment"}
CONSUMER = BASE | {"dependencies": [OPTIONAL], "references": {"version": 1, "uses": [USE]}}
OWNER = BASE | {
    "id": OPTIONAL["id"],
    "name": OPTIONAL["name"],
    "version": "2.2.0",
    "references": {"version": 1, "targets": ["stock_item"]},
}


def test_immutable_declarations_preserve_distinct_roles_and_ignore_changes_to_the_input():
    from maxitor_plugin_sdk.references import ReferenceDeclarations, ReferenceUse, reference_declarations

    section = {"version": 1, "targets": ["entry"], "uses": [dict(USE), USE | {"relation": "brief"}]}
    document = CONSUMER | {"references": section}
    assert passport_problems(document) == []
    actual = reference_declarations(document)
    assert PluginPassport.of(document).references == actual
    section["targets"].clear()
    section["uses"][0]["source"] = "changed"
    assert actual == ReferenceDeclarations(1, ("entry",), (ReferenceUse(**USE), ReferenceUse(**(USE | {"relation": "brief"}))))
    with pytest.raises(FrozenInstanceError):
        actual.uses[0].source = "changed"
    assert reference_declarations(BASE) == reference_declarations(PASSPORT) == ReferenceDeclarations()


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"targets": ["item"]},
        {"version": 1},
        {"version": 1, "targets": [], "uses": [USE]},
        {"version": 1, "uses": [], "targets": ["item"]},
        {"version": 1, "targets": ["item", "item"]},
        {"version": 1, "uses": [USE, dict(reversed(list(USE.items())))]},
        {"version": 1, "targets": ["item"], "other": True},
        {"version": 1, "uses": [USE | {"other": "value"}]},
        {"version": 1, "uses": [{"owner": OPTIONAL["id"], "target": "stock_item", "source": "entry"}]},
        *[{"version": value, "targets": ["item"]} for value in (True, 1.0, "1", 0, 2)],
        *[{"version": 1, "targets": [name]} for name in ("*", "Item", "_id", "task\n", "é", "a" * 32)],
        *[{"version": 1, "uses": [USE | {key: "*"}]} for key in USE],
        *[{"version": 1, "uses": [USE | {"owner": name}]} for name in (OPTIONAL["name"], BASE["id"], "org.example.indirect")],
    ],
)
def test_malformed_reference_declaration_is_rejected_before_looking_up_an_owner(fields):
    problems = passport_problems(CONSUMER | {"references": fields})
    assert problems and "references" in problems[0]


@pytest.mark.parametrize("number", [3, 4, 5, 6])
def test_earlier_formats_remain_closed_to_references(number):
    assert any("references" in problem for problem in passport_problems(OWNER | {"passport": number}))


def test_format7_requires_backend_and_storage_only_participants_need_a_database():
    assert passport_problems(PASSPORT | {"passport": 7}) == []
    for passport in (OWNER, CONSUMER):
        for key in ("backend", "database"):
            assert passport_problems({k: v for k, v in passport.items() if k != key})
    assert passport_problems(CONSUMER | {"dependencies": [OPTIONAL, REQUIRED]})
    assert passport_problems(CONSUMER | {"dependencies": [OPTIONAL | {"id": BASE["id"]}]})


@pytest.mark.parametrize("edge", [REQUIRED, OPTIONAL])
def test_verdict_binds_exact_declaration_to_current_direct_peer(edge):
    from maxitor_plugin_sdk.references import reference_status, target_compatible

    document = CONSUMER | {"dependencies": [edge]}
    assert passport_problems(document) == passport_problems(OWNER) == []
    consumer, owner = PluginPassport.of(document), PluginPassport.of(OWNER)
    (use,) = consumer.references.uses
    assert reference_status(consumer, use, None) == "missing"
    assert reference_status(consumer, use, owner) == "compatible"
    assert target_compatible(consumer.references, use, owner.references)
    assert not target_compatible(consumer.references, use, replace(owner.references, version=2))
    assert reference_status(replace(consumer, dependencies=()), use, owner) == "undeclared"
    for key in USE:
        wrong = replace(use, **{key: "other"})
        assert reference_status(consumer, wrong, owner) == "undeclared"
        assert not target_compatible(consumer.references, wrong, owner.references)
    assert decide(CORE, [owner, consumer]) == decide(CORE, [consumer, owner]) == []
    assert bool(decide(CORE, [consumer])) == (edge == REQUIRED)
    for peer in (
        replace(owner, id="org.other.inventory"),
        replace(owner, version="3.1.0"),
        PluginPassport.of(OWNER | {"references": {"version": 1, "targets": ["other"]}}),
        PluginPassport.of({k: v for k, v in OWNER.items() if k != "references"}),
    ):
        assert reference_status(consumer, use, peer) == "incompatible"
        if peer.id == owner.id:
            refusals = decide_change(CORE, [owner, consumer], Change("upgrade", peer))
            assert bool(refusals) == (edge == REQUIRED)
    if edge == OPTIONAL:
        assert reference_status(consumer, use, replace(owner, name="wrong")) == "incompatible"


@pytest.mark.parametrize("requirement", ["", ">=2,<3", "<2.4", "==2.3.*", ">=2.4,<3; python_version<'3'"])
def test_declared_sdk_cannot_admit_a_pre_reference_release(requirement):
    with pytest.raises(ValueError, match="SDK"):
        applicable_packages(["maxitor-plugin-sdk" + requirement], CONSUMER)


def test_sdk_floor_is_limited_to_participants_and_plugins_stay_separate():
    for passport in (BASE, PASSPORT, PASSPORT | {"passport": 5}):
        assert applicable_packages(["maxitor-plugin-sdk>=2.1,<3"], passport) == {"maxitor-plugin-sdk"}
    assert applicable_packages([SDK], OWNER) == {"maxitor-plugin-sdk"}
    assert applicable_packages(["maxitor-plugin-sdk==2.4.0"], CONSUMER) == {"maxitor-plugin-sdk"}
    with pytest.raises(ValueError, match="installed separately"):
        applicable_packages([SDK, "Stock.Tools[extra]>=1"], CONSUMER | {"dependencies": [REQUIRED]})


def test_source_checks_the_applicable_sdk_and_known_optional_distributions(tmp_path):
    package = tmp_path / "src/digest"
    package.mkdir(parents=True)
    (package / "maxitor-plugin.yaml").write_text(yaml.safe_dump(CONSUMER))
    (package / "navigation.yaml").write_text("navigation: 4\nnodes: [{id: today, attach: root, title: Today, page: /}]")
    (package / "schema.yaml").write_bytes(SCHEMA)
    for requirements, expected in (([SDK], None), (["maxitor-plugin-sdk>=2.1,<3"], "SDK"), ([SDK, "Stock.Tools"], "separately")):
        (tmp_path / "pyproject.toml").write_text(
            f'[project]\nname = "daily-views"\nversion = "1.0.0"\ndependencies = {json.dumps(requirements)}\n'
        )
        _, problems = read_plugin(tmp_path, plugin_distributions=[(OPTIONAL["id"], "stock-tools")])
        if expected:
            assert problems and expected in problems[0]
        else:
            assert not problems


def _wheel(passport, dist, *, schema=SCHEMA, extra=""):
    version = passport["version"]
    graph = {"schema_version": "2.1", "event_source": {"writer": passport["id"], "capture": False}, "edges": [], "nodes": []}
    metadata = f"Name: {dist}\nVersion: {version}\nRequires-Dist: {SDK}\n{extra}"
    files = {
        "digest/maxitor-plugin.yaml": yaml.safe_dump(passport).encode(),
        "digest/event-contract.json": json.dumps(project(graph, version)).encode(),
    }
    if schema is not None:
        files[passport["database"]["schema"]] = schema
    return wheel(dist, version, files, {f"{dist}-{version}.dist-info/METADATA": metadata.encode()})


@pytest.mark.parametrize("schema", [None, b"schema: 1\ntables: {}"])
def test_references_need_a_real_schema_in_the_reviewed_wheel(schema):
    passport = OWNER | {"database": {"schema": "digest/tables.yaml"}}
    with open_wheel(_wheel(passport, "stock_tools", schema=schema)) as archive, pytest.raises(ValueError, match="schema"):
        review_wheel(archive, "digest/maxitor-plugin.yaml")


def test_catalog_uses_the_same_wheel_metadata_even_when_the_owner_is_read_last(tmp_path):
    releases = []
    for passport, dist in ((CONSUMER, "daily_views"), (OWNER, "stock_tools")):
        version = passport["version"]
        raw = _wheel(passport, dist, extra="Requires-Dist: Stock.Tools>=2.2\n" if passport == CONSUMER else "")
        path = tmp_path / f"{dist}.whl"
        path.write_bytes(raw)
        releases.append({"id": passport["id"], "version": version, "sha256": sha256(raw).hexdigest(), "wheel": path.name})
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"releases": releases}))
    with pytest.raises(ValueError, match=r"org\.example\.inventory must be installed separately"):
        read_catalogs([catalog])


def test_references_leave_format_5_and_6_event_rules_intact():
    def schema(number):
        return json.loads((SCHEMAS / f"plugin-passport-{number}.schema.json").read_bytes())

    for number in (5, 6):
        assert schema(number)["properties"]["events"] == schema(7)["properties"]["events"]
        for key, rule in schema(number)["$defs"].items():
            if key.startswith("event"):
                assert schema(7)["$defs"][key] == rule
    subscription = CONSUMER | {
        "dependencies": [OPTIONAL, EXTENSION],
        "events": {"receives": [events.RULE | {"from": OPTIONAL["id"]}]},
    }
    assert passport_problems(subscription) == []
    assert "direct dependency" in passport_problems(subscription | {"events": {"receives": [events.RULE]}})[0]
    assert events.check(**(events.OPTIONAL | {"passport": 7})) is None
