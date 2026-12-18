"""Prepare the local events profile and offer ordinary wheels through the marketplace installer."""

import argparse
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from packaging.utils import parse_wheel_filename

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(sys.executable).parent
PLUGINS = ("maxitor-plugin-event-log", "maxitor-plugin-template", "maxitor-plugin-dashboard")

# The local operator grants these exact operations, independently of what a new wheel might request.
GRANTS = {
    "events-accept": ["accept", "inspect", "skip", "report"],
    "core-reads": ["version-events", "enabled-plugins"],
    "worker": ["deliver"],
}
SETTINGS = {
    "MAXITOR_EVENTS_MAX_BATCH": "100",
    "MAXITOR_EVENTS_MAX_PER_SECOND": "100",
    "MAXITOR_EVENTS_KEEP_DELIVERED_DAYS": "7",
    "MAXITOR_EVENTS_QUEUE_ALERT_DEPTH": "10",
    "MAXITOR_EVENTS_QUEUE_ALERT_SECONDS": "30",
    "MAXITOR_EVENTS_ATTEMPT_ALERT_COUNT": "3",
    "MAXITOR_EVENTS_PENDING_ALERT_BYTES": "1048576",
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin(path: Path) -> dict[str, str]:
    name, version, _, _ = parse_wheel_filename(path.name)
    return dict(package=str(name), version=str(version), wheel=path.name, sha256=digest(path))


def build(project: str, output: Path) -> Path:
    env = {k: v for k, v in os.environ.items() if not k.startswith("MAXITOR_")}
    subprocess.run(["uv", "build", "--wheel", "-q", "-o", output, ROOT / "packages" / project], check=True, env=env)
    (wheel,) = output.glob(project.replace("-", "_") + "-*.whl")
    return wheel


def dependencies(folder: Path, bundle: Path) -> None:
    """Download only locked wheels compatible with the local serving interpreter."""
    requirements = folder / "requirements.txt"
    with requirements.open("w") as output:
        subprocess.run(
            ["uv", "export", "--frozen", "--package", "maxitor", "--extra", "core", "--no-dev", "--no-emit-local"],
            cwd=ROOT,
            check=True,
            stdout=output,
        )
    python = folder / "download/bin/python"
    subprocess.run([sys.executable, "-I", "-m", "venv", python.parents[1]], check=True)
    subprocess.run(
        [
            python,
            "-I",
            "-m",
            "pip",
            "download",
            "-q",
            "--disable-pip-version-check",
            "--require-hashes",
            "--only-binary=:all:",
            "--no-deps",
            "-d",
            bundle,
            "-r",
            requirements,
        ],
        check=True,
    )
    for path in (ROOT / ".core-stand/find-links").glob("*.whl"):
        shutil.copyfile(path, bundle / path.name)


def profile(folder: Path) -> Path:
    bundle = folder / "bundle"
    core = build("maxitor", bundle)
    dependencies(folder, bundle)
    manifest = bundle / "manifest.json"
    pins = [pin(path) for path in sorted(bundle.glob("*.whl")) if path != core]
    manifest.write_text(json.dumps(dict(format=1, core=pin(core), dependencies=pins), indent=2))
    package = build("maxitor-extension-events", folder / "wheels")
    entry = pin(package)
    document = {
        "core": {"manifest": "bundle/manifest.json", "sha256": digest(manifest)},
        "extensions": [
            {**entry, "id": "events", "wheel": "wheels/" + package.name, "sockets": GRANTS, "settings": SETTINGS}
        ],
    }
    path = folder / "events.yaml"
    path.write_text(yaml.safe_dump(document))
    return path


def prepare(folder: Path) -> None:
    """Use regular setup and keep the deployment at the same path through future restarts."""
    private = folder / "private"
    private.mkdir(parents=True, exist_ok=True, mode=0o700)
    for role in ("installer", "runner", "worker", "web"):
        key = private / (role + ".key")
        if not key.exists():
            with key.open("x") as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(secrets.token_urlsafe(40))
    env = dict(os.environ, MAXITOR_EXTENSIONS_DIR=str(folder / "deployment/current"))
    with TemporaryDirectory(dir=folder) as work:
        path = profile(Path(work))
        subprocess.run([BIN / "maxitor", "setup", "--profile", path], check=True, env=env)


def missing_plugins(versions: list[str]) -> list[str]:
    """Compare complete public package names and versions, independently of unrelated marketplace rows."""
    known = {line.partition("?")[0] for line in versions}
    missing = []
    for project in PLUGINS:
        with (ROOT / "packages" / project / "pyproject.toml").open("rb") as stream:
            version = tomllib.load(stream)["project"]["version"]
        if f"pkg:generic/{project}@{version}" not in known:
            missing.append(project)
    return missing


DIAGRAMS = ("maxitor-plugin-diagram-a", "maxitor-plugin-diagram-b")


def diagram_offers(rows: list[str], work: Path) -> list[Path]:
    """Preflight both wheels before changing the local catalog. Drafts belong to the running installer."""
    offers = []
    for project in DIAGRAMS:
        wheel = build(project, work)
        release = pin(wheel)
        with (ROOT / "packages" / project / "pyproject.toml").open("rb") as stream:
            version = tomllib.load(stream)["project"]["version"]
        if (release["package"], release["version"]) != (project, version):
            raise ValueError(f"Unexpected wheel for {project} {version}")
        key = f"pkg:generic/{project}@{version}"
        existing = [line.split("|") for line in rows if line.partition("|")[0].partition("?")[0] == key]
        for _, checksum, state in existing:
            if checksum != release["sha256"]:
                raise ValueError(f"{project} {version} already has SHA-256 {checksum}, "
                                 f"received {release['sha256']}. Raise the plugin version.")
            if state not in ("active", "draft"):
                raise ValueError(f"{project} {version} is {state}. Check the local installer.")
        if not existing:
            offers.append(wheel)
    return offers


def publish(container: str) -> None:
    """The installer checks each submitted wheel. Only an organization administrator can install one."""
    versions = subprocess.check_output(
        [
            "docker",
            "exec",
            container,
            "psql",
            "-X",
            "-U",
            "maxitor_installer",
            "-d",
            "maxitor",
            "-At",
            "-c",
            "SELECT v.purl, v.sha256, v.state FROM plugins.plugin_version v JOIN plugins.plugin p ON p.id = v.plugin_id "
            "WHERE p.owner_organization_id IS NULL",
        ],
        text=True,
    )
    rows = versions.splitlines()
    enabled = [row.split("|")[0] for row in rows if row.endswith(("|active", "|draft"))]
    with TemporaryDirectory() as work:
        offers = diagram_offers(rows, Path(work))
        for project in missing_plugins(enabled):
            offers.append(build(project, Path(work)))
        for wheel in offers:
            subprocess.run([BIN / "maxitor-plugin-installer", "add-wheel", wheel], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("prepare").add_argument("folder", type=Path)
    commands.add_parser("publish").add_argument("container")
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.folder.resolve())
    else:
        publish(args.container)
