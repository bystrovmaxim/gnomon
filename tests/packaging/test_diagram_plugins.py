"""Exercise the two ordinary marketplace packages, independently of the viewer and of each other."""

import hashlib
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path
from zipfile import ZipFile

import pytest
from maxitor.core.plugins.wheel import read_wheel
from maxitor_plugin_sdk.checks import check_plugin

ROOT = Path(__file__).resolve().parents[2]
RELEASE = ROOT / "packages/gnomon-graph-viewer"
SHARED = ROOT / "tests/shared_diagrams"
ACTIONS = {"list_diagram_milestones", "read_diagram", "read_detail", "follow_contract", "read_follow_anchor"}


def test_both_staged_pages_match_the_example():
    subprocess.run([sys.executable, SHARED / "stage_examples.py"], check=True)
    subprocess.run([sys.executable, ROOT / "scripts/make_npm_list.py", "--check"], check=True)


def _build(source, output, target):
    subprocess.run(["uv", "build", "-q", "--" + target, "-o", output, source],
                   cwd=ROOT, check=True, env={k: v for k, v in os.environ.items() if not k.startswith("MAXITOR_")})
    (artifact,) = output.glob("*.whl" if target == "wheel" else "*.tar.gz")
    return artifact


@pytest.mark.parametrize("name", ["a", "b"])
def test_independent_distributions(name, tmp_path):
    project = f"maxitor-plugin-diagram-{name}"
    package = ROOT / "packages" / project
    other = "b" if name == "a" else "a"
    module = "maxitor_diagram_" + name
    assert check_plugin(package) == []
    pin = package / "web/renderer.lock.json"
    release = json.loads((RELEASE / "release.json").read_bytes())
    files = dict(release["files"])
    runtime = json.loads((RELEASE / "package.json").read_bytes())["dependencies"]
    assert runtime.pop("@maxitor/tokens") == "file:../maxitor-tokens"
    assert any(key.endswith(".worker.ts") for key in files)
    archive = _build(package, tmp_path / "archive", "sdist")
    with tarfile.open(archive) as stream:
        stream.extractall(tmp_path / "source", filter="data")
    (source,) = (tmp_path / "source").iterdir()
    artifacts = [_build(base, tmp_path / tag, "wheel") for base, tag in [(package, "direct"), (source, "rebuilt")]]
    for index, artifact in enumerate(artifacts):
        contents = read_wheel(artifact.read_bytes())
        assert contents.dist_name == project
        assert contents.actions == ACTIONS
        assert contents.passport["name"] == "diagram_" + name
        assert "database" not in contents.passport and "events" not in contents.passport
        installed = tmp_path / f"wheel-{index}"
        with ZipFile(artifact) as wheel:
            wheel.extractall(installed)
        root = installed / module
        assert not (installed / ("maxitor_diagram_" + other)).exists()
        web = root / "web"
        viewer = web / "vendor" / RELEASE.name
        assert (web / pin.name).read_bytes() == pin.read_bytes()
        assert (viewer / "release.json").read_bytes() == (RELEASE / "release.json").read_bytes()
        assert {p.relative_to(viewer).as_posix() for p in viewer.rglob("*") if p.is_file()} == set(files) | {"release.json"}
        for path, digest in files.items():
            assert hashlib.sha256((viewer / path).read_bytes()).hexdigest() == digest
        for path in ["manifest.json", "diagrams.json.gz"]:
            assert (root / "resources" / path).read_bytes() == (SHARED / "resources" / path).read_bytes()
            assert not list(web.rglob(path))
        lock = json.loads((web / "package-lock.json").read_bytes())["packages"][""]
        assert lock["dependencies"]["@maxitor/tokens"] == "file:../../maxitor-tokens"
        assert runtime.items() <= lock["dependencies"].items()
        assert (root / "event-contract.json").is_file()
        assert "maxitor_diagram_" + other not in (root / "event-contract.json").read_text()
