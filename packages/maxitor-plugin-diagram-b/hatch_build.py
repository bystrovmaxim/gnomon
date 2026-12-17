"""Include the pinned drawing, private reads and the SDK projection in both distributions."""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class DiagramHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if version == "editable":
            return
        root = Path(self.root)
        module = "maxitor_diagram_b"
        checkout = root.parent.parent
        prefix = "src/" if self.target_name == "sdist" else ""
        web = "web" if prefix else module + "/web"
        viewer = checkout / "packages/gnomon-graph-viewer"
        pin = root / "web/renderer.lock.json"
        resources = checkout / "tests/shared_diagrams/resources"
        if not (checkout / "graph-builder.toml").is_file():
            # The source archive carries these exact inputs, including the SDK projection.
            viewer = root / "web/vendor/gnomon-graph-viewer"
            resources = root / "src" / module / "resources"
            if not (resources.parent / "event-contract.json").is_file():
                raise ValueError("Missing diagram event contract")
        else:
            subprocess.run(["node", viewer / "scripts/release.mjs", "--check", pin], check=True, capture_output=True)
            self._temporary = tempfile.TemporaryDirectory()
            output = Path(self._temporary.name) / "event-contract.json"
            with output.open("wb") as stream:
                subprocess.run(["uv", "run", "--frozen", "--extra", "dev", "--inexact", "python", "-m",
                                module + ".build_graph", "--event-contract", self.metadata.version],
                               cwd=checkout, check=True, stdout=stream)
            build_data["force_include"][str(output)] = prefix + module + "/event-contract.json"
        manifest = json.loads((viewer / "release.json").read_bytes())
        files = manifest.pop("files")
        if manifest != json.loads(pin.read_bytes()) or hashlib.sha256(json.dumps(files, separators=(",", ":"),
                ensure_ascii=False).encode()).hexdigest() != manifest["sha256"]:
            raise ValueError("Drawing identity differs from plugin pin")
        for path, digest in files:
            if hashlib.sha256((viewer / path).read_bytes()).hexdigest() != digest:
                raise ValueError("Unapproved drawing source")
        if hashlib.sha256((resources / "diagrams.json.gz").read_bytes()).hexdigest() != json.loads(
                (resources / "manifest.json").read_bytes())["sha256"]:
            raise ValueError("Unapproved snapshot")
        include = build_data["force_include"]
        for path, _ in [*files, ["release.json", None]]:
            include[str(viewer / path)] = f"{web}/vendor/gnomon-graph-viewer/{path}"
        include[str(resources)] = prefix + module + "/resources"
