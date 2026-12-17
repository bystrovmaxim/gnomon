"""Build the Event Log event contract in the author's environment and ship it with the Python module."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class EventContractHook(BuildHookInterface):
    """Both a direct wheel and a source archive contain evidence from this release's actual machine."""

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if version == "editable":
            return
        root = Path(self.root)
        member = "maxitor_event_log/event-contract.json"
        workspace = root.parent.parent
        if (workspace / "graph-builder.toml").is_file():
            command = ["uv", "run", "--frozen", "--extra", "dev", "--inexact"]
        elif (root / "src" / member).is_file():
            # A wheel built from the source archive already includes the projection.
            return
        else:
            workspace = root
            command = ["uv", "run", "--no-sources"]
        self._temporary = tempfile.TemporaryDirectory()
        output = Path(self._temporary.name) / "event-contract.json"
        with output.open("wb") as stream:
            subprocess.run(
                [*command, "python", "-m", "maxitor_event_log.build_graph", "--event-contract", self.metadata.version],
                cwd=workspace,
                stdout=stream,
                check=True,
            )
        prefix = "src/" if self.target_name == "sdist" else ""
        build_data["force_include"][str(output)] = prefix + member
