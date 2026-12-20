"""Pin the two real releases and prepare the same installation the operator reviews."""

import json
import shutil
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import yaml
from tests.extension_host import build_host
from tests.extension_host.build_probe import ROOT, digest, wheel
from tests.extension_host.stand import image

from . import optional_build, reference_build
from .admission import write_release_manifest
from .installation import LABEL, docker, name, verify

BASELINE = "a8c282dd674bdd177494a5b2ebc020c0e528fdf3"
PROJECTS = ("maxitor", "maxitor-plugin-sdk", "maxitor-plugin-template")
DEFAULTS = dict(
    MAX_BATCH=100,
    MAX_PER_SECOND=100,
    KEEP_DELIVERED_DAYS=7,
    QUEUE_ALERT_DEPTH=10,
    QUEUE_ALERT_SECONDS=30,
    ATTEMPT_ALERT_COUNT=3,
    PENDING_ALERT_BYTES=1048576,
)


def baseline(root):
    with TemporaryDirectory() as temporary:
        folder = Path(temporary)
        archive = folder / "baseline.tar"
        subprocess.run(
            [
                "git",
                "archive",
                "-o",
                archive,
                BASELINE,
                *["packages/" + p for p in (*PROJECTS, "maxitor-panel", "maxitor-tokens")],
            ],
            cwd=ROOT,
            check=True,
        )
        with tarfile.open(archive) as stream:
            stream.extractall(folder, filter="data")
        for project in PROJECTS:
            wheel(folder / "packages" / project, root / "baseline")


def entry(root, path, identity):
    return dict(
        id=identity, version=build_host.record(path)["version"], wheel=str(path.relative_to(root)), sha256=digest(path)
    )


def prepare(root, state):
    for project in build_host.LOCAL:
        wheel(ROOT / project, root / "local")
    bundle = root / "bundle"
    wheel(ROOT / "packages/maxitor", bundle)
    (core,) = bundle.glob("maxitor-*.whl")
    (root / "core-version").write_text(build_host.record(core)["version"] + "\n")
    wheels = root / "wheels"
    for project in ("maxitor-extension-events", "maxitor-plugin-template", "maxitor-plugin-event-log"):
        wheel(ROOT / "packages" / project, wheels)
    baseline(root)
    build_host.export(root)
    build_host.install(root, core)
    target = image(root, core)
    temporary = name(state, "pins")
    docker("create", "--label", LABEL + "=" + state["id"], "--name", temporary, target)
    try:
        docker("cp", verify(state, "pins") + ":/pins/.", bundle)
    finally:
        docker("rm", "-v", verify(state, "pins"))
    pin = build_host.manifest(bundle, core, sorted(w for w in bundle.glob("*.whl") if w != core))
    (extension,) = wheels.glob("maxitor_extension_events-*.whl")
    with ZipFile(extension) as archive:
        passport = yaml.safe_load(archive.read("maxitor_events/maxitor-extension.yaml"))
        archive.extractall(root / "package")
    shutil.copy(extension, root / "package")
    settings = {"MAXITOR_EVENTS_" + k: str(v) for k, v in DEFAULTS.items()}
    assert set(settings) == {s["name"] for s in passport["settings"]}
    selected = dict(
        **entry(root, extension, "events"),
        package="maxitor-extension-events",
        sockets=passport["sockets"],
        settings=settings,
    )
    for profile, extensions in (("events", [selected]), ("empty", [])):
        data = dict(core={"manifest": "bundle/manifest.json", "sha256": pin}, extensions=extensions)
        (root / (profile + ".yaml")).write_text(yaml.safe_dump(data))
    releases = [entry(root, core, "core")]
    for path in sorted(wheels.glob("maxitor_plugin_*.whl")):
        with ZipFile(path) as archive:
            (file,) = [member for member in archive.namelist() if member.endswith("/maxitor-plugin.yaml")]
            releases.append(entry(root, path, yaml.safe_load(archive.read(file))["id"]))
            archive.extractall(root / "plugins")
    (root / "catalog.json").write_text(json.dumps({"releases": releases}))
    write_release_manifest(root, optional_build.build(root))
    reference_build.build(root)
    return target
