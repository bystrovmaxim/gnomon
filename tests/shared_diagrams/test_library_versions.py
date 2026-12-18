"""Reject observations which could pass by reading pins or by repeating the second graph."""

import json
import shutil
import subprocess

import pytest
from reference_source import PINS
from releases import LOCK, R1, R2, ROOT, VENDOR, check_comparison, check_release, prepare_r2, stage


@pytest.fixture
def report():
    def opened(pin, build):
        release = json.loads(pin.read_bytes())
        return {
            "build": build,
            "image": "sha256:" + build * 64,
            "pages": [
                {
                    "version": release["version"],
                    "digest": release["sha256"],
                    "graph": graph,
                    "eventsTable": index == 1,
                    "ports": ["accepted_user", "decided_by", "invited_by"],
                    "targets": ["maxitor.core.entities.UserCoreEntity" if pin == R2 else None] * 3,
                    "png": str(index) * 64,
                }
                for index, (_, graph, _) in enumerate(PINS)
            ],
        }

    return {
        "builds": ["a", "b", "a", "a"],
        "steps": [
            {"a": opened(R1, "1"), "b": opened(R1, "b")},
            {"a": opened(R2, "2"), "b": opened(R1, "b")},
            {"a": opened(R1, "3"), "b": opened(R1, "b")},
        ],
    }


def test_three_builds_of_a_one_of_b(report):
    check_comparison(report)


@pytest.mark.parametrize("step", [0, 1, 2])
@pytest.mark.parametrize("name", ["a", "b"])
@pytest.mark.parametrize("field", ["version", "digest", "graph", "ports", "targets", "png", "eventsTable"])
def test_every_loaded_page_matters(report, step, name, field):
    report["steps"][step][name]["pages"][1][field] = "unexpected"
    with pytest.raises(ValueError):
        check_comparison(report)


def test_b_rebuilt_even_with_identical_output(report):
    report["builds"].append("b")
    with pytest.raises(ValueError, match="build sequence"):
        check_comparison(report)


@pytest.mark.parametrize("field", ["image", "build"])
def test_b_output_replaced(report, field):
    report["steps"][2]["b"][field] = "c" * 64
    with pytest.raises(ValueError, match="B output"):
        check_comparison(report)


def test_wrong_step_order(report):
    report["steps"][1], report["steps"][2] = report["steps"][2], report["steps"][1]
    with pytest.raises(ValueError):
        check_comparison(report)


def test_missing_graph(report):
    report["steps"][0]["a"]["pages"].pop()
    with pytest.raises(ValueError):
        check_comparison(report)


def test_reproducible_frontend_ids_are_allowed_in_a(report):
    report["steps"][2]["a"]["build"] = report["steps"][0]["a"]["build"]
    check_comparison(report)


def test_missing_image_identity(report):
    for step in report["steps"]:
        step["b"]["image"] = ""
    with pytest.raises(ValueError, match="B output"):
        check_comparison(report)


def test_graphs_must_have_different_drawings(report):
    for step in report["steps"]:
        for example in step.values():
            example["pages"][1]["png"] = example["pages"][0]["png"]
    with pytest.raises(ValueError, match="same drawing"):
        check_comparison(report)


def test_only_the_renderer_changes_and_rolls_back_exactly(tmp_path, diagram_release):
    web = tmp_path / "web"
    original = ROOT / "packages/maxitor-plugin-diagram-a/web"
    for item in (LOCK, "package-lock.json", "package.json", "app/[org]/DiagramPage.tsx"):
        (web / item).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original / item, web / item)
    shutil.copytree(diagram_release, web / VENDOR)
    check_release(web, R1)
    before = {p.relative_to(web): p.read_bytes() for p in web.rglob("*") if p.is_file()}
    candidate = tmp_path / "r2"
    prepare_r2(diagram_release, candidate)
    stage(web, candidate, R2)
    assert (web / LOCK).read_bytes() == R2.read_bytes() != R1.read_bytes()
    assert json.loads(R2.read_bytes())["contract"] == json.loads(R1.read_bytes())["contract"]
    for path, content in before.items():
        if path.name != LOCK and not path.is_relative_to(VENDOR):
            assert (web / path).read_bytes() == content
    stage(web, diagram_release, R1)
    assert {p.relative_to(web): p.read_bytes() for p in web.rglob("*") if p.is_file()} == before
    (candidate / "src/erd/erdLayout.worker.ts").write_text("// changed after review\n")
    with pytest.raises(subprocess.CalledProcessError):
        stage(web, candidate, R2)
