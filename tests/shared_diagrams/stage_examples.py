"""Materialize the same reviewed Python and page sources in independent plugin projects."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGES = HERE.parents[1] / "packages"
VIEWER = PACKAGES / "gnomon-graph-viewer"
EXAMPLES = ("a", "b")


def stage(name: str, *, write: bool) -> None:
    package = PACKAGES / f"maxitor-plugin-diagram-{name}"
    backend = package / f"src/maxitor_diagram_{name}"
    web = package / "web"
    pin = web / "renderer.lock.json"
    subprocess.run(["node", VIEWER / "scripts/release.mjs", "--check", pin], check=True, capture_output=True)
    for file in sorted((HERE / "plugin").rglob("*")):
        if not file.is_file() or "__pycache__" in file.parts or file.name.startswith("."):
            continue
        path = file.relative_to(HERE / "plugin")
        dest = (package if path.parts[0] == "web" else backend) / path
        data = file.read_bytes().replace(b"__EXAMPLE__", name.encode()).replace(b"__TITLE__", name.upper().encode())
        if write:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        elif not dest.is_file() or dest.read_bytes() != data:
            raise ValueError(f"Refresh the staged source: {dest}")
    if write:
        vendor = web / "vendor" / VIEWER.name
        if vendor.exists():
            shutil.rmtree(vendor)
        for relative, _ in json.loads((VIEWER / "release.json").read_text())["files"] + [["release.json", None]]:
            target = vendor / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(VIEWER / relative, target)
        subprocess.run(["node", VIEWER / "scripts/release.mjs", "--check", pin, vendor], check=True)
        shutil.copytree(HERE / "resources", backend / "resources", dirs_exist_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for example in EXAMPLES:
        stage(example, write=args.write)
