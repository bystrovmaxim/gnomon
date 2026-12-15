"""Build disposable releases from a single checked-in example."""

import hashlib
import secrets
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

ROOT = (Path(__file__).parent / "../../../../..").resolve()
SOURCE = ROOT / "packages/maxitor-extension-probe"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wheel(project, destination):
    subprocess.run(["uv", "build", "--wheel", "-q", "-o", destination, project], cwd=ROOT, check=True)


def edit(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError(f"Expected one match in {path.name} for {old!r}")
    path.write_text(text.replace(old, new))


def _original(package):
    """The first reader knows only the version. It must work before the second SQL file exists."""
    (package / "migrations/0002_label.sql").unlink()
    for relative, marker in (
        ("datamodel/probe/observation.py", "label:"),
        ("actions/record_observation.py", "label="),
    ):
        path = package / relative
        path.write_text(
            "".join(line for line in path.read_text().splitlines(True) if not line.strip().startswith(marker))
        )
    storage = package / "storage/observation_storage.py"
    edit(storage, "core_version, label,", "core_version,")
    edit(storage, "observation.label, ", "")
    edit(storage, ", $5)", ")")


def build(root, *, approval=False):
    versions = ("1.0.0", "1.1.0") if approval else ("1.0.0", "1.1.0", "1.2.0", "2.0.0")
    for version in versions:
        with TemporaryDirectory() as folder:
            project = Path(folder)
            shutil.copy(SOURCE / "pyproject.toml", project)
            shutil.copytree(SOURCE / "src", project / "src", ignore=shutil.ignore_patterns("__pycache__"))
            package = project / "src/maxitor_probe"
            passport = package / "maxitor-extension.yaml"
            for path in (project / "pyproject.toml", passport):
                edit(path, '"1.1.0"', f'"{version}"')
            if version == "1.0.0":
                _original(package)
            elif approval:
                edit(passport, "[version]", "[version, sdk]")
                edit(
                    package / "__init__.py",
                    "    release = await socket.read_version()",
                    """    release = await socket.read_version()
    result = await socket.read_sdk()
    print(f"approved sdk={result.sdk}", flush=True)""",
                )
            wheel(project, root / "wheels")


def profiles(root, manifest, *, approval=False):
    private = root / "private"
    private.mkdir(mode=0o700)
    for name in ("initial", "updated"):
        key = private / name
        key.write_text(secrets.token_urlsafe(32))
        key.chmod(0o600)
    for path in sorted((root / "wheels").glob("maxitor_extension_probe-*.whl")):
        version = path.name.split("-")[1]
        label = "initial" if version == "1.0.0" else "updated"
        item = {
            "id": "probe",
            "package": "maxitor-extension-probe",
            "version": version,
            "wheel": str(path.relative_to(root)),
            "sha256": digest(path),
            "sockets": {"probe-read": ["version"]},
            "settings": {"MAXITOR_PROBE_LABEL": label, "MAXITOR_PROBE_KEY": {"file": f"private/{label}"}},
        }
        profile = {"core": {"manifest": "bundle/manifest.json", "sha256": manifest}, "extensions": [item]}
        (root / f"probe-{version[:-2]}.yaml").write_text(yaml.safe_dump(profile))
        if approval and version == "1.1.0":
            item["sockets"]["probe-read"].append("sdk")
            (root / "approved.yaml").write_text(yaml.safe_dump(profile))
