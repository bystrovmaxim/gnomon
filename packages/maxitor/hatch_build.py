# packages/maxitor/hatch_build.py — the maxitor package carries the core's own @maxitor/* packages.
"""
The core builds every plugin's frontend with its own ``@maxitor/panel`` and ``@maxitor/tokens``. Their sources live
beside this package, in ``packages/maxitor-panel`` and ``packages/maxitor-tokens``; this hook copies them into
``maxitor/core/plugins/builder/lib/`` of the sdist and of a wheel built from the repository. A wheel built from the
sdist finds them already in place.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

#: Each package of the core's library and the files of it a build needs.
LIBRARY = {
    "maxitor-panel": ("package.json", "src"),
    "maxitor-tokens": ("package.json", "index.ts", "tokens.css", "status-disks.js", "status-disks.d.ts"),
}
#: Where the library lies inside the installed package.
TARGET = "maxitor/core/plugins/builder/lib"


class LibraryHook(BuildHookInterface):
    """Adds the library's files to the build when the repository holds them."""

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if version == "editable":
            # An editable install reads the library from the repository itself.
            return
        self._event_contract(build_data)
        packages = Path(self.root).parent
        if self.target_name == "sdist" and (packages / "gnomon-graph-viewer").is_dir():
            self._drawing_sources(packages, build_data["force_include"])
        # The sdist keeps the parts' own folders; the wheel maps maxitor-core/ to the package's root.
        prefix = "maxitor-core/" if self.target_name == "sdist" else ""
        for folder, names in LIBRARY.items():
            for name in names:
                source = packages / folder / name
                if source.exists():
                    build_data["force_include"][str(source)] = f"{prefix}{TARGET}/{folder}/{name}"

    def _drawing_sources(self, packages: Path, include: dict[str, str]) -> None:
        """Keep the viewer's local npm dependencies inside the source archive."""
        self._client_files = tempfile.TemporaryDirectory()
        drawing = "gnomon-graph-viewer"
        for folder, names in {
            drawing: (
                "package.json", "package-lock.json", "tsconfig.json", "version.toml", "src", "scripts", "release.json",
                "README.md", "docs", "tests", "CHANGELOG.md",
            ),
            "maxitor-tokens": LIBRARY["maxitor-tokens"],
        }.items():
            for name in names:
                source = packages / folder / name
                if folder == "maxitor-tokens":
                    # The plugin builder also includes the same file under its private library path.
                    source = Path(shutil.copyfile(source, Path(self._client_files.name) / f"tokens-{name}"))
                include[str(source)] = f"maxitor-web/{folder}/{name}"

        # The two siblings are next to client/ in the sdist. Keep their own sources and pins byte-identical.
        for name in ("package.json", "package-lock.json"):
            source = Path(self.root) / "maxitor-web" / "client" / name
            contents = source.read_text(encoding="utf-8")
            for package in (drawing, "maxitor-tokens"):
                contents = contents.replace(f"../../../{package}", f"../{package}")
            staged = Path(self._client_files.name) / name
            staged.write_text(contents, encoding="utf-8")
            include[str(staged)] = f"maxitor-web/client/{name}"

    def _event_contract(self, build_data: dict[str, Any]) -> None:
        """Generate once in the checkout. A wheel from the sdist already has the reviewed evidence."""
        root = Path(self.root)
        member = "maxitor/core/event-contract.json"
        if (root / "maxitor-core" / member).is_file() and not (root.parent.parent / "graph-builder.toml").exists():
            return
        self._temporary = tempfile.TemporaryDirectory()
        output = Path(self._temporary.name) / "event-contract.json"
        with output.open("wb") as stream:
            subprocess.run(
                ["uv", "run", "--frozen", "--extra", "dev", "--inexact", "python", "-m", "maxitor.web.build_graph",
                 "--event-contract", self.metadata.version],
                cwd=root.parent.parent, stdout=stream, check=True,
            )
        prefix = "maxitor-core/" if self.target_name == "sdist" else ""
        build_data["force_include"][str(output)] = prefix + member
