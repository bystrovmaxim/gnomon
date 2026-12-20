"""
Navigation format 4 (spec 085, FR-015 – FR-017): the tree, and how each node opens. Formats 1 and 2 are refused by
name; a node with children and no `opens`, and a node without children that says it, are refused naming the node;
so is a node that declares what its page gives — its history, its controls — or a room.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator
from maxitor_plugin_sdk.checks import NAVIGATION_FORMAT_1, NAVIGATION_FORMAT_2, SCHEMAS, check_plugin

TEMPLATE = Path(__file__).resolve().parents[2] / "maxitor-plugin-template"
NAVIGATION = Path("src") / "maxitor_notes" / "navigation.yaml"


def _template() -> dict:
    return yaml.safe_load((TEMPLATE / NAVIGATION).read_text(encoding="utf-8"))


def _copy(tmp_path: Path, document: dict) -> Path:
    copy = tmp_path / "plugin"
    shutil.copytree(TEMPLATE, copy, ignore=shutil.ignore_patterns("node_modules", ".next", "__pycache__"))
    (copy / NAVIGATION).write_text(yaml.safe_dump(document), encoding="utf-8")
    return copy


def _item_draft(document: dict) -> dict:
    return document["nodes"][0]["children"][0]["children"][0]


def test_the_template_is_format_4_and_passes() -> None:
    validator = Draft202012Validator(json.loads((SCHEMAS / "navigation-4.schema.json").read_text(encoding="utf-8")))
    assert _template()["navigation"] == 4
    assert list(validator.iter_errors(_template())) == []
    assert _template()["nodes"][0]["opens"] == "enter"
    assert _template()["nodes"][0]["children"][0]["opens"] == "expand"


def test_a_node_with_children_and_no_opens_is_refused_naming_it(tmp_path: Path) -> None:
    document = _template()
    del document["nodes"][0]["children"][0]["opens"]
    assert check_plugin(_copy(tmp_path, document)) == [
        "navigation: 'item' has children and no opens; write opens: expand or enter"
    ]


def test_a_node_without_children_that_says_opens_is_refused_naming_it(tmp_path: Path) -> None:
    document = _template()
    _item_draft(document)["opens"] = "expand"
    assert check_plugin(_copy(tmp_path, document)) == [
        "navigation: 'item-draft' has no children and says opens; write it only on a node with children"
    ]


@pytest.mark.parametrize(("format_", "refusal"), [(1, NAVIGATION_FORMAT_1), (2, NAVIGATION_FORMAT_2)])
def test_older_formats_are_refused_by_name(tmp_path: Path, format_: int, refusal: str) -> None:
    document = _template()
    document["navigation"] = format_
    assert check_plugin(_copy(tmp_path, document)) == [f"navigation.yaml: {refusal}"]


@pytest.mark.parametrize(
    ("key", "value", "guidance"),
    [
        ("history", {"read": "list_item_notes"}, "declare history on the page"),
        ("room", {"shared": ["view"]}, "remove room from navigation.yaml; the organization header handles following"),
        ("controls", {"views": {}}, "declare controls on the page"),
    ],
)
def test_retired_node_field_names_the_node_and_its_replacement(tmp_path: Path, key: str, value: dict, guidance: str) -> None:
    document = _template()
    _item_draft(document)[key] = value
    assert check_plugin(_copy(tmp_path, document)) == [f"navigation.yaml: 'item-draft' declares {key}; {guidance}"]


def _attached() -> list[dict]:
    return [
        {"id": "home", "attach": "root", "title": "Home", "page": "/"},
        {"id": "detail", "attach": "catalog:item", "title": "Detail", "page": "/detail/{item_id}"},
        {"id": "other", "attach": "summary:detail", "title": "Other", "page": "/other/{item_id}"},
    ]


def _format6(tmp_path: Path, nodes: list[dict], version: int = 4) -> list[str]:
    root = _copy(tmp_path, {"navigation": version, "nodes": nodes})
    path = root / NAVIGATION.with_name("maxitor-plugin.yaml")
    passport = yaml.safe_load(path.read_bytes())
    passport.pop("events")
    passport.pop("references")
    edge = {"id": "org.team.inventory", "name": "catalog", "version": ">=1", "optional": True}
    passport.update(passport=6, name="summary", dependencies=[edge])
    path.write_text(yaml.safe_dump(passport))
    return check_plugin(root)


@pytest.mark.parametrize("version", [3, 4])
def test_format6_keeps_independent_root_and_defers_inherited_keys(tmp_path, version):
    assert _format6(tmp_path, _attached(), version) == []


@pytest.mark.parametrize("change,reason", [
    ({"attach": "inventory:item"}, "inventory"),
    ({"attach": "root:item"}, "root:item"),
    ({"attach": "summary:missing"}, "missing"),
    ({"attach": "summary:other"}, "cycle"),
    ({"attach": "summary:detail"}, "cycle"),
    ({"attach": "summary:home"}, "item_id"),
    ({"page": "/detail/../bad"}, "page"),
    ({"page": "/other/{other_id}"}, "same page"),
    ({"opens": "expand", "children": [{"id": "home", "title": "Hidden"}]}, "twice"),
])
def test_format6_unavailable_branch_still_has_to_be_valid(tmp_path, change, reason):
    nodes = _attached()
    nodes[1].update(change)
    assert any(reason in problem for problem in _format6(tmp_path, nodes))


def test_format6_hidden_descendant_cannot_reuse_a_local_list_key(tmp_path):
    item = {"source": "list_items", "key": "row_id"}
    nodes = _attached()
    nodes[1].update(opens="expand", children=[{"id": "rows", "each": item}])
    nodes[2] = {"id": "nested", "attach": "summary:rows", "each": dict(item)}
    assert any("row_id" in problem for problem in _format6(tmp_path, nodes))
