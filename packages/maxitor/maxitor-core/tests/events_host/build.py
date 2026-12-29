"""Pin the two real releases and prepare the same installation the operator reviews."""

import asyncio
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tomllib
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


def _removal_wheel(folder, project, module):
    """Build a compatible successor or a read-only external release in an isolated source tree."""
    checkout = ROOT / "packages" / project
    with TemporaryDirectory() as work:
        source = Path(work)
        for file in ("pyproject.toml", "hatch_build.py", "README.md"):
            if (checkout / file).exists():
                shutil.copyfile(checkout / file, source / file)
        for name in ("src", "web"):
            shutil.copytree(
                checkout / name, source / name,
                ignore=shutil.ignore_patterns("node_modules", ".next", "__pycache__", "event-contract.json"),
            )
        metadata = source / "pyproject.toml"
        release = tomllib.loads(metadata.read_text())["project"]["version"]
        package = source / "src" / module
        if module == "maxitor_notes":
            stem, number = release.rsplit(".", 1)
            successor = f"{stem}.{int(number) + 1}"
            metadata.write_text(metadata.read_text().replace(f'version = "{release}"', f'version = "{successor}"'))
            passport = package / "maxitor-plugin.yaml"
            passport.write_text(passport.read_text().replace(f"version: {release}", f"version: {successor}"))
            release = successor
        else:
            assert module == "maxitor_dashboard"
            assert "database" not in yaml.safe_load((package / "maxitor-plugin.yaml").read_bytes())
            # The dashboard has no business writes. Only this privately reviewed wheel attests to that fact.
            with metadata.open("a") as stream:
                stream.write('\n[project.entry-points."maxitor.installation_writes"]\n')
                stream.write('dashboard = "maxitor_plugin_sdk.check_installation_write_action:CheckInstallationWriteAction"\n')
        (package / "event-contract.json").write_bytes(subprocess.check_output(
            [sys.executable, "-m", module + ".build_graph", "--event-contract", release], cwd=source,
            env={**os.environ, "PYTHONPATH": str(source / "src"), "PYTHONDONTWRITEBYTECODE": "1"},
        ))
        wheel(source, folder)
    (path,) = folder.glob("*.whl")
    with ZipFile(path) as archive:
        archive.extractall(folder / "unpacked")
    return path


def removal_releases(root):
    """Bind the removal group separately, preserving every ordinary catalog and fixture manifest."""
    from maxitor.core.plugins.wheel import read_wheel

    from .admission import fixture_file
    from .installation import owned

    directory = root / "removal"
    marker = directory / "manifest.json"
    stand = owned(root)["id"]
    if not marker.exists():
        directory.mkdir(mode=0o700, exist_ok=True)
        (notes,) = (root / "wheels").glob("maxitor_plugin_template-*.whl")
        (journal,) = (root / "wheels").glob("maxitor_plugin_event_log-*.whl")
        (observer,) = (root / "optional/standalone").glob("*.whl")
        paths = {
            "notes": notes, "event_log": journal, "optional_observer": observer,
            "notes_next": _removal_wheel(directory / "next", "maxitor-plugin-template", "maxitor_notes"),
            "dashboard": _removal_wheel(directory / "dashboard", "maxitor-plugin-dashboard", "maxitor_dashboard"),
            "reference_projects_extra": reference_build._build(directory / "projects", "projects", "extra"),
        }
        for kind in reference_build.PACKAGES:
            (paths["reference_" + kind],) = (root / "references" / kind).glob("*.whl")
        releases = {
            name: entry(root, path, read_wheel(path.read_bytes()).passport["id"]) for name, path in paths.items()
        }
        reference_build._write(marker, json.dumps(dict(stand=stand, releases=releases)))
    declared = reference_build._manifest(root, "removal/manifest.json")
    if declared["stand"] != stand:
        raise ValueError("Foreign removal fixture")
    result = {}
    for key, item in declared["releases"].items():
        path = fixture_file(root, item["wheel"], item["sha256"])
        package = read_wheel(path.read_bytes(), expected_sha256=item["sha256"])
        expected = "notes" if key == "notes_next" else key
        assert (package.passport["name"], package.passport["id"], package.passport["version"]) == (
            expected, item["id"], item["version"],
        )
        result[key] = path
    return result


def identical_notes_sources(root, first, second):
    """Share the Notes import only when every module matches both reviewed releases byte for byte."""
    deployed = root / "plugins"
    files = {
        path.relative_to(deployed).as_posix(): path.read_bytes()
        for path in (deployed / "maxitor_notes").rglob("*.py")
        if not path.is_symlink() and path.resolve().is_relative_to(deployed.resolve())
    }
    assert files and first != second
    for path in (first, second):
        with ZipFile(path) as wheel:
            modules = {name: wheel.read(name) for name in wheel.namelist() if name.endswith(".py")}
            assert files == modules
    return len(files)


async def removal_image(root, wheel_path):
    """Build the frontend once per reviewed release. Never retag an operator's image."""
    fingerprint = digest(wheel_path)
    with (root / "removal" / (fingerprint + ".lock")).open("a") as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                await asyncio.sleep(0.5)
        return await _removal_image(root, wheel_path, fingerprint)


async def _removal_image(root, wheel_path, fingerprint):
    from unittest.mock import patch

    from maxitor.core.plugins.frontend_builder import FrontendBuilderController
    from maxitor.core.plugins.schema_name import schema_name_of
    from maxitor.core.plugins.wheel import extract_sources, read_wheel

    from .installation import owned

    contents = read_wheel(wheel_path.read_bytes(), expected_sha256=fingerprint)
    passport = contents.passport
    schema = schema_name_of(passport["name"], passport["version"])
    owner = owned(root)["id"]
    namespace = "maxitor-removal-" + owner
    image = namespace + ":" + fingerprint
    label = LABEL + "=" + owner
    if docker("image", "ls", "--filter", "label=" + label, "--format", "{{.ID}}", image):
        return image
    builder = FrontendBuilderController(root / "removal/builds" / fingerprint)
    source = builder.work / schema / "wheel-source"
    extract_sources(wheel_path.read_bytes(), passport["frontend"]["source"], source)
    create = builder._docker_build
    install = builder._run

    async def labelled(tag, folder, *extra):
        await create(tag, folder, *extra, "--label", label)

    async def reuse_downloads(work, cache, *, network, command):
        if network:
            # Reuse only this stand's successful downloads. npm still checks each release's own lock and integrity.
            for source in (root / "removal/builds").glob("*/*/npm-cache/_cacache"):
                if source.parent == cache or not (source.parent.parent / "source/.next/standalone/server.js").is_file():
                    continue
                shutil.copytree(source, cache / "_cacache", dirs_exist_ok=True)
                command = [*command, "--prefer-offline"]
                break
        await install(work, cache, network=network, command=command)

    with (
        patch.object(FrontendBuilderController, "builder_image", new=property(lambda _: namespace + ":builder")),
        patch.object(builder, "frontend_image", return_value=image),
        patch.object(builder, "_docker_build", labelled),
        patch.object(builder, "_run", reuse_downloads),
    ):
        assert await builder.build(schema, fingerprint, source) == image
    assert docker("image", "inspect", "-f", '{{index .Config.Labels "' + LABEL + '"}}', image) == owner
    return image
