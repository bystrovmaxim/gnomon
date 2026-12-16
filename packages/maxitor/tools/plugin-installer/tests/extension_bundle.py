# packages/maxitor/tools/plugin-installer/tests/extension_bundle.py
"""Build a local, self-contained release from the SDK's inert test wheels."""

import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any

import yaml

_source = Path(__file__).resolve().parents[4] / "maxitor-plugin-sdk/tests/extension_wheels.py"
_spec = importlib.util.spec_from_file_location("extension_wheels", _source)
assert _spec and _spec.loader
wheels = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wheels)


def pin(folder: Path, name: str, version: str, raw: bytes) -> dict[str, str]:
    filename = f"{name.replace('-', '_')}-{version}-py3-none-any.whl"
    (folder / filename).write_bytes(raw)
    return dict(package=name, version=version, wheel=filename, sha256=hashlib.sha256(raw).hexdigest())


class Bundle:
    """Two core pins exercise extras, markers and a transitive requirement."""

    def __init__(self, path: Path, version: str = "1.0.0", rights: str = "version", *, passport: bytes = wheels.CORE_V2) -> None:
        self.path = path / "setup.yaml"
        self.folder = path / "bundle"
        self.folder.mkdir(exist_ok=True)
        catalog = wheels.CATALOG.replace(b"[version]", b"[version, sdk]")
        core = wheels.core(
            passport=passport,
            catalog=catalog,
            changes={
                "maxitor-4.22.0.dist-info/METADATA": (
                    b"Metadata-Version: 2.1\nName: maxitor\nVersion: 4.22.0\nProvides-Extra: core\n"
                    b"Requires-Dist: first[child]>=1; extra == 'core'\nRequires-Dist: ghost; python_version < '2'\n\n"
                )
            },
        )
        first = wheels.wheel(
            "first",
            "1.0",
            {"first.py": b"# first\n"},
            {
                "first-1.0.dist-info/METADATA": b"Metadata-Version: 2.1\nName: first\nVersion: 1.0\nProvides-Extra: child\nRequires-Dist: last==1; extra == 'child'\n\n"
            },
        )
        last = wheels.wheel(
            "last", "1.0", {"last.py": b"# last\n", "last-1.0.data/scripts/last-script": b"#!python\nprint(1)\n"}
        )
        self.manifest: dict[str, Any] = dict(
            format=1,
            core=pin(self.folder, "maxitor", "4.22.0", core),
            dependencies=[pin(self.folder, "first", "1.0", first), pin(self.folder, "last", "1.0", last)],
        )
        passport = wheels.PASSPORT.replace(b"1.0.0", version.encode()).replace(b"[version]", f"[{rights}]".encode())
        self.raw = wheels.extension(passport, version=version)
        self.entry: dict[str, Any] = dict(
            pin(path, "maxitor-extension-probe", version, self.raw),
            id="probe",
            sockets={"probe-read": ["version"]},
            settings={"MAXITOR_PROBE_LABEL": "$label", "MAXITOR_PROBE_KEY": {"env": "PROBE_KEY"}},
        )
        self.profile: dict[str, Any] = {"extensions": [self.entry]}
        self.save_manifest()

    def save_manifest(self, raw: bytes | None = None) -> None:
        raw = json.dumps(self.manifest).encode() if raw is None else raw
        (self.folder / "manifest.json").write_bytes(raw)
        self.profile["core"] = dict(manifest="bundle/manifest.json", sha256=hashlib.sha256(raw).hexdigest())

    def write(self) -> Path:
        self.path.write_text(yaml.safe_dump(self.profile), encoding="utf-8")
        return self.path
