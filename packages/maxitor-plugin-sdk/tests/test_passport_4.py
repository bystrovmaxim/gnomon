# packages/maxitor-plugin-sdk/tests/test_passport_4.py
"""Project review dispatches on the declared format before parsing either kind of edge."""

import shutil
from pathlib import Path

import pytest
import yaml
from maxitor_plugin_sdk.checks import read_plugin

TEMPLATE = Path(__file__).resolve().parents[2] / "maxitor-plugin-template"
FILE = Path("src/maxitor_notes/maxitor-plugin.yaml")
PLUGIN = {"id": "io.github.acme.tags", "version": ">=1,<2", "source": {"pip": "acme-tags"}}
EXT = {"extension": "probe", "version": ">=1.0,<2"}


def project(tmp_path, edges, number=4):
    shutil.copytree(
        TEMPLATE / FILE.parent, tmp_path / FILE.parent, ignore=shutil.ignore_patterns("_web", "__pycache__")
    )
    shutil.copy(TEMPLATE / "pyproject.toml", tmp_path)
    path = tmp_path / FILE
    document = yaml.safe_load(path.read_text())
    document.pop("events")
    document.pop("references")
    document.update(passport=number, dependencies=edges)
    path.write_text(yaml.safe_dump(document))
    return read_plugin(tmp_path)


@pytest.mark.parametrize("edges", [[], [PLUGIN], [EXT], [EXT, PLUGIN]])
def test_project_accepts_disjoint_dependencies(tmp_path, edges):
    passport, problems = project(tmp_path, edges)
    assert problems == []
    assert passport["dependencies"] == edges and passport["formats"]["plugin-passport"] == 4


@pytest.mark.parametrize(
    "edges",
    [
        [EXT | {"source": PLUGIN["source"]}],
        [EXT | PLUGIN],
        [EXT | {"extra": 1}],
        [{"id": PLUGIN["id"], "version": ">=1"}],
        [EXT, EXT | {"version": ">=2"}],
        # Distinct source objects keep the YAML dumper from emitting an alias before duplicate-id validation.
        [PLUGIN, PLUGIN | {"version": "==2", "source": dict(PLUGIN["source"])}],
        [PLUGIN | {"extra": 1}],
        *[[EXT | {"extension": key}] for key in ("", "Bad", "a.b", "maxitor", "x" * 60, "a\n")],
        *[[EXT | {"version": spec}] for spec in ("", "newest", "~=1", ">=1,")],
    ],
)
def test_invalid_dependency(tmp_path, edges):
    _, problems = project(tmp_path, edges)
    assert problems and "dependencies" in problems[0]


@pytest.mark.parametrize("number", [1, 2])
def test_retired_format_is_named(tmp_path, number):
    _, problems = project(tmp_path, [], number)
    assert f"format {number}" in problems[0]


def test_legacy_rejects_extension(tmp_path):
    assert project(tmp_path, [EXT], 3)[1]
