"""Fixtures shared by the packaging and diagram tests."""

import json
import shutil
from pathlib import Path

import pytest


@pytest.fixture
def diagram_release(tmp_path: Path) -> Path:
    """Stage only the reviewed files without depending on a local plugin build."""
    package = Path(__file__).resolve().parents[1] / "packages/gnomon-graph-viewer"
    result = tmp_path / package.name
    manifest = json.loads((package / "release.json").read_text())
    for path, _ in manifest["files"] + [["release.json", None]]:
        target = result / path
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(package / path, target)
    return result
