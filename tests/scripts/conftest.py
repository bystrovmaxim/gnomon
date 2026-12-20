"""Share one kit of freshly built wheels between the plugin author walkthroughs."""

import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def plugin_author_wheels(tmp_path_factory) -> Path:
    """Install the real CLI and SDK from wheels, with the test interpreter supplying their dependencies."""
    packages = Path(__file__).resolve().parents[2] / "packages"
    work = tmp_path_factory.mktemp("plugin-author")
    for package in ("maxitor", "maxitor-plugin-sdk", "maxitor-plugin-template"):
        target = work / ("provider" if package == "maxitor-plugin-template" else "kit")
        subprocess.run(["uv", "build", "--wheel", "--out-dir", target, packages / package], check=True)
    subprocess.run(
        ["uv", "pip", "install", "--python", sys.executable, "--target", work / "tools",
         "--no-index", "--no-deps", *(work / "kit").glob("*.whl")],
        check=True,
    )
    return work
