"""Source validation of the different identities in a format 6 plugin release."""

import json
from hashlib import sha256
from pathlib import Path

import pytest
import yaml
from maxitor_plugin_sdk.checks import passport_problems, read_plugin
from maxitor_plugin_sdk.events.inventory import read_catalogs
from maxitor_plugin_sdk.events.projection import project as event_contract

from tests.extension_wheels import wheel

OPTIONAL = {"id": "org.example.inventory", "name": "catalog", "version": ">=2.1,<3", "optional": True}
REQUIRED = {"id": "org.example.identity", "version": ">=1", "source": {"pip": "team-accounts"}}
EXTENSION = {"extension": "events", "version": ">=1,<2"}
PASSPORT = {
    "passport": 6,
    "id": "org.example.digest",
    "name": "summary",
    "title": "Summary",
    "description": "Summary of the day.",
    "version": "1.0.0",
    "sdk": 2,
    "requires": {"maxitor": ">=4.25,<5"},
    "backend": {"app": "digest.app:build"},
    "frontend": {"source": "digest/web", "navigation": "digest/navigation.yaml"},
}


def project(root: Path, edges: list, packages: list[str]):
    package = root / "src/digest"
    package.mkdir(parents=True)
    (package / "maxitor-plugin.yaml").write_text(yaml.safe_dump(PASSPORT | {"dependencies": edges}))
    (package / "navigation.yaml").write_text("navigation: 4\nnodes: [{id: today, attach: root, title: Today, page: /}]")
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "daily-views"\nversion = "1.0.0"\ndependencies = {json.dumps(packages)}\n'
    )
    return read_plugin(root)


@pytest.mark.parametrize(
    "edges",
    [
        [],
        [OPTIONAL],
        [OPTIONAL | {"source": {"pip": "stock-tools", "index": "https://example.invalid"}}],
        [OPTIONAL | {"id": "net.team.directory", "name": "address_book"}],
        [OPTIONAL, REQUIRED, EXTENSION],
        [REQUIRED | {"optional": False}],
    ],
)
def test_format6_source_is_independent_of_the_provider(tmp_path, edges):
    passport, problems = project(tmp_path, edges, ["maxitor-plugin-sdk>=2.2,<3", "httpx", "catalog"])
    assert problems == []
    assert passport["dependencies"] == edges
    assert passport["formats"] == {"plugin-passport": 6, "navigation": 4}


@pytest.mark.parametrize(
    "edges",
    [
        [OPTIONAL | {"id": PASSPORT["id"]}],
        [OPTIONAL | {"name": PASSPORT["name"]}],
        [REQUIRED | {"id": PASSPORT["id"]}],
        [OPTIONAL, OPTIONAL | {"id": "net.other.inventory"}],
        [OPTIONAL, OPTIONAL | {"name": "other"}],
        [OPTIONAL, REQUIRED | {"id": OPTIONAL["id"]}],
        [OPTIONAL | {"source": {"pip": "missing", "index": "http://insecure.invalid"}}],
        [OPTIONAL | {"unexpected": 1}],
        [REQUIRED | {"name": "catalog"}],
        [{"id": REQUIRED["id"], "version": ">=1", "optional": False}],
        [{"id": REQUIRED["id"], "version": ">=1"}],
        [{"id": REQUIRED["id"], "version": ">=1", "optional": True}],
        *[[EXTENSION | {"optional": flag}] for flag in (True, False)],
        *[[OPTIONAL | {"optional": flag}] for flag in (0, 1, None, "true", False)],
        *[[OPTIONAL | {"name": name}] for name in ("core", "pg_test", "a", "Bad", "bad-name", "end\n")],
        *[[OPTIONAL | {"version": spec}] for spec in ("", "~=1", ">=4,<2", "==1,!=1", ">=2\n")],
    ],
)
def test_format6_bad_declarations_identify_the_dependency(edges):
    problems = passport_problems(PASSPORT | {"dependencies": edges})
    assert problems and "dependencies" in problems[0]


@pytest.mark.parametrize("number", [3, 4, 5])
def test_earlier_passports_keep_their_own_rules(number):
    assert passport_problems(PASSPORT | {"passport": number, "dependencies": [OPTIONAL]})
    assert passport_problems(PASSPORT | {"passport": number, "dependencies": [REQUIRED | {"optional": False}]})


@pytest.mark.parametrize("requirements", [[], ["maxitor-plugin-sdk<2"], ["maxitor-plugin-sdk", "Stock.Tools[all]>=1"]])
def test_format6_source_checks_python_requirements_without_events(tmp_path, requirements):
    edge = OPTIONAL | {"source": {"pip": "stock_tools"}}
    _, problems = project(tmp_path, [edge], requirements)
    assert problems and ("separately" if len(requirements) == 2 else "SDK") in problems[0]


def test_format6_subscription_names_a_direct_plugin_even_without_a_locator():
    rule = {"from": OPTIONAL["id"], "receiver": "/events/order", "events": "any", "levels": "any", "channels": "any"}
    subscription = PASSPORT | {"dependencies": [OPTIONAL, EXTENSION], "events": {"receives": [rule]}}
    assert passport_problems(subscription) == []
    assert passport_problems(subscription | {"dependencies": [OPTIONAL]})
    for wrong in ("org.example.indirect", PASSPORT["id"], OPTIONAL["name"]):
        assert passport_problems(subscription | {"events": {"receives": [rule | {"from": wrong}]}})
    assert passport_problems(subscription | {"dependencies": [OPTIONAL, REQUIRED | {"id": OPTIONAL["id"]}, EXTENSION]})
    for key in ("events", "levels", "channels"):
        for value in ([], "all", ["bad value"]):
            assert passport_problems(subscription | {"events": {"receives": [rule | {key: value}]}})
        assert passport_problems(subscription | {"events": {"receives": [{k: v for k, v in rule.items() if k != key}]}})
    for number in (3, 4, 5):
        assert passport_problems(subscription | {"passport": number})
    assert "direct dependency" in passport_problems(subscription | {"dependencies": [EXTENSION]})[0]
    assert not passport_problems(subscription | {"dependencies": [REQUIRED | {"id": OPTIONAL["id"]}, EXTENSION]})


@pytest.mark.parametrize("reverse", [True, False])
def test_format6_catalog_checks_known_wheel_requirements_in_either_order(tmp_path, reverse):
    provider = PASSPORT | {"id": OPTIONAL["id"], "name": OPTIONAL["name"], "version": "2.2.0"}
    consumer = PASSPORT | {"dependencies": [OPTIONAL]}
    releases = []
    for passport, dist in [(provider, "stock_tools"), (consumer, "daily_views")]:
        version = passport["version"]
        graph = {
            "schema_version": "2.1",
            "event_source": {"writer": passport["id"], "capture": False},
            "edges": [],
            "nodes": [],
        }
        metadata = f"Name: {dist}\nVersion: {version}\nRequires-Dist: maxitor-plugin-sdk>=2.2,<3\n"
        if passport == consumer:
            metadata += "Requires-Dist: Stock.Tools>=2.2\n"
        raw = wheel(
            dist,
            version,
            {
                "digest/maxitor-plugin.yaml": yaml.safe_dump(passport).encode(),
                "digest/event-contract.json": json.dumps(event_contract(graph, version)).encode(),
            },
            {f"{dist}-{version}.dist-info/METADATA": metadata.encode()},
        )
        path = tmp_path / f"{dist}.whl"
        path.write_bytes(raw)
        releases.append(
            {"id": passport["id"], "version": version, "sha256": sha256(raw).hexdigest(), "wheel": path.name}
        )
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"releases": releases[::-1] if reverse else releases}))
    with pytest.raises(ValueError, match=r"org\.example\.inventory must be installed separately"):
        read_catalogs([catalog])
