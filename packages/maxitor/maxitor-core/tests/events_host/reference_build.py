"""Build private, independent reference packages outside the normal plugin catalog."""

import hashlib
import importlib
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import yaml

if __package__:
    from . import optional_build
else:
    import optional_build

FIXTURES = optional_build.FIXTURES
PACKAGES = ("tasks", "projects", "calendar")
VERSION = "1.0.0"


def _export(name):
    """Read each service's own action graph in a fresh interpreter, without starting the worker."""
    from maxitor_plugin_sdk.events.export import export_graph, load_service
    from maxitor_plugin_sdk.events.projection import canonical, project

    load_service(name)
    module = importlib.import_module(name + ".app")
    adapter = module.create_app("postgresql://localhost/unused", "https://example.invalid/jwks").state.action_adapter
    graph = export_graph(
        adapter.machine.graph_coordinator, writer=module.PASSPORT["id"], events={}, adapter=adapter, prefix=module.PREFIX
    )
    sys.stdout.buffer.write(canonical(project(graph, module.PASSPORT["version"])))


def _project(destination, kind, suffix):
    """Assemble the shared source at build time. The resulting packages never import each other."""
    name = "reference_" + kind
    template = FIXTURES / name
    project = destination / "project"
    source = project / "src" / name
    shutil.copytree(template / "src" / name, source, ignore=shutil.ignore_patterns("__pycache__", "event-contract.json"))
    shutil.copyfile(template / "pyproject.toml", project / "pyproject.toml")
    if kind != "tasks":
        shared = FIXTURES / "reference_tasks/src/reference_tasks"
        for path in (*shared.glob("*.py"), shared / "schema.yaml"):
            if path.name != "__init__.py":
                shutil.copyfile(path, source / path.name)
    optional_build._web(project, name, VERSION)
    panel = project / "web/app/[org]/items"
    panel.mkdir()
    (panel.parent / "page.tsx").rename(panel / "page.tsx")
    for path in (FIXTURES / "reference_panel").iterdir():
        if path.suffix in {".ts", ".tsx", ".css"}:
            shutil.copyfile(path, panel / path.name)
    marks = (FIXTURES.parents[2] / "web/components/marks.tsx").read_text()
    (panel / "marks.tsx").write_text(marks.split("/** Each way in", 1)[0])
    if suffix:
        for file in project.rglob("*"):
            if file.is_file():
                content = file.read_text()
                for package in PACKAGES:
                    for separator in ("_", "-"):
                        base = "reference" + separator + package
                        content = content.replace(base, base + separator + suffix)
                file.write_text(content)
        source = source.rename(source.with_name(name + "_" + suffix))
    return project, source


def _wheel(destination, project):
    subprocess.run(["uv", "build", "--wheel", "-q", "-o", destination, project], cwd=project, check=True)
    (path,) = destination.glob("*.whl")
    return path


def _build(destination, kind, suffix=""):
    from maxitor_plugin_sdk.events.catalog import review_wheel

    project, source = _project(destination, kind, suffix)
    env = {**os.environ, "PYTHONPATH": str(project / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("MAXITOR_EVENTS_DEPLOYMENT", None)
    contract = subprocess.check_output(
        [sys.executable, Path(__file__).resolve(), "--export", source.name], cwd=project, env=env
    )
    (source / "event-contract.json").write_bytes(contract)
    path = _wheel(destination, project)
    with ZipFile(path) as wheel:
        reviewed = review_wheel(wheel, f"{source.name}/maxitor-plugin.yaml")
        if reviewed.passport["name"] != source.name or "events" in reviewed.passport:
            raise ValueError("Unexpected reference release")
        wheel.extractall(destination / "unpacked")
    return path


def consumers(directory, suffix=""):
    return {kind: _build(directory / kind, kind, suffix) for kind in PACKAGES}


def _entry(root, path, identity):
    from .admission import fixture_file

    relative = path.relative_to(root)
    fixture_file(root, relative)
    with ZipFile(path) as archive:
        (file,) = [member for member in archive.namelist() if member.endswith("/maxitor-plugin.yaml")]
        passport = yaml.safe_load(archive.read(file))
    if passport["id"] != identity or path.suffix != ".whl":
        raise ValueError("Unexpected private reference package")
    return dict(id=identity, version=passport["version"], wheel=str(relative), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def _write(path, content):
    with path.open("x") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(content + "\n")


def build(root):
    """Pin one reviewed Notes wheel and all three consumers to this exact stand."""
    from .installation import owned

    stand = owned(root)["id"]
    directory = root / "references"
    directory.mkdir(mode=0o700)
    (notes,) = (root / "wheels").glob("maxitor_plugin_template-*.whl")
    owner = _entry(root, notes, optional_build.NOTES)
    offers = json.loads((root / "catalog.json").read_bytes())["releases"]
    if owner not in offers:
        raise ValueError("The reviewed Notes wheel differs from the catalog")
    releases = {kind: _entry(root, path, "io.test.reference-" + kind) for kind, path in consumers(directory).items()}
    _write(directory / "manifest.json", json.dumps(dict(stand=stand, notes=owner, releases=releases)))
    _write(directory / "notes-wheel-path", str(notes.absolute()))


def _unpacked(root, wheel):
    """Reject changed, additional and substituted files before importing any plugin."""
    from .admission import _check_extraction

    _check_extraction(root, wheel.parent.relative_to(root), wheel)
    return wheel.parent / "unpacked"


def _manifest(root, file):
    from .admission import fixture_file
    from .installation import owned

    path = fixture_file(root, file)
    manifest = json.loads(path.read_bytes())
    if path.stat().st_mode & 0o077 or manifest.get("stand") != owned(root)["id"]:
        raise ValueError("Missing or foreign reference release manifest")
    return manifest


def bind(root):
    """Only verified wheels belonging to this installation may contribute an import path."""
    from .admission import fixture_file

    data = _manifest(root, "references/manifest.json")
    notes = data["notes"]
    owner = fixture_file(root, notes["wheel"], notes["sha256"])
    pinned = fixture_file(root, "references/notes-wheel-path")
    if (
        pinned.read_text().strip() != str(owner.absolute())
        or owner.parent != root / "wheels"
        or owner.name != f"maxitor_plugin_template-{notes['version']}-py3-none-any.whl"
        or _entry(root, owner, optional_build.NOTES) != notes
        or set(data["releases"]) != set(PACKAGES)
    ):
        raise ValueError("Unexpected reference manifest")
    paths = []
    for kind, entry in data["releases"].items():
        path = fixture_file(root, entry["wheel"], entry["sha256"])
        if path.parent != root / "references" / kind or _entry(root, path, "io.test.reference-" + kind) != entry:
            raise ValueError("Unexpected reference consumer")
        paths.append(str(_unpacked(root, path)))
    sys.dont_write_bytecode = True
    sys.path[:0] = paths


def variants(root, count):
    """One cost cohort per stand, reused across the two physical storage layouts."""
    from .admission import fixture_file
    from .installation import owned

    if count not in (1, 32):
        raise ValueError("Expected 1 or 32 cost consumers")
    stand = owned(root)["id"]
    directory = root / "references" / f"cost-{count}"
    file = directory / "manifest.json"
    names = [f"reference_tasks_{i:02}" for i in range(1, count + 1)]

    def build_one(name):
        wheel = _build(directory / name, "tasks", name.rsplit("_", 1)[1])
        return name, _entry(root, wheel, "io.test." + name.replace("_", "-"))

    if not directory.exists():
        directory.mkdir(mode=0o700)
        with ThreadPoolExecutor(max_workers=3) as pool:
            entries = dict(pool.map(build_one, names))
        _write(file, json.dumps(dict(stand=stand, releases=entries)))
    entries = _manifest(root, file.relative_to(root))["releases"]
    if set(entries) != set(names):
        raise ValueError("Incomplete private reference cost cohort")
    result = {}
    for name, entry in entries.items():
        wheel = fixture_file(root, entry["wheel"], entry["sha256"])
        if wheel.parent != directory / name or _entry(root, wheel, "io.test." + name.replace("_", "-")) != entry:
            raise ValueError("Unexpected cost consumer")
        _unpacked(root, wheel)
        result[name] = wheel
    return result


def _candidate(project, folder, change):
    """Build the next release before a review. Only the named input differs in each counterexample."""
    target = folder / "project"
    shutil.copytree(project, target, ignore=shutil.ignore_patterns("__pycache__", "node_modules", ".next"))
    (manifest,) = (target / "src").glob("*/maxitor-plugin.yaml")
    data = yaml.safe_load(manifest.read_bytes())
    version = "1.0.1"
    data["version"] = version
    contract = manifest.with_name("event-contract.json")
    projection = json.loads(contract.read_bytes())
    projection["version"] = version
    contract.write_text(json.dumps(projection, separators=(",", ":"), sort_keys=True))
    metadata = target / "pyproject.toml"
    requirements = metadata.read_text().replace(f'version = "{VERSION}"', f'version = "{version}"')
    if change == "malformed":
        data["references"]["version"] = 2
    elif change == "indirect":
        del data["dependencies"]
    elif change == "unknown_target":
        data["references"]["uses"][0]["target"] = "missing_target"
    elif change == "old_sdk":
        requirements = requirements.replace("sdk>=2.4", "sdk>=2.3")
    elif change == "incompatible_release":
        data["dependencies"][0]["version"] = ">=1,<2"
    manifest.write_text(yaml.safe_dump(data, sort_keys=False))
    metadata.write_text(requirements)
    return target, _wheel(folder, target)


def _author(root, project, evidence, extension):
    command = [root / "host/bin/maxitor", "plugin", "check", project, "--core", (root / "core-version").read_text().strip()]
    command.extend(["--extension", f"events={extension}"])
    for owner in evidence:
        command.extend(["--reference-owner", owner])
    result = subprocess.run(command, capture_output=True, text=True)
    message = result.stdout + result.stderr
    assert result.returncode in (0, 1), message[-400:]
    return result.returncode == 0, message


def _check_release(core, wheel, previous, notes, events):
    from maxitor.core.plugins.actions.check_version_action import VersionRejectedError, inspect
    from maxitor.core.plugins.wheel import WheelRefusedError, read_wheel
    from maxitor_plugin_sdk.compat import Change, PluginPassport, decide_change
    from maxitor_plugin_sdk.references import reference_status

    try:
        contents = read_wheel(wheel.read_bytes())
        candidate = PluginPassport.of(inspect(contents)[0])
    except (VersionRejectedError, WheelRefusedError) as error:
        # Both installation and handover reject a malformed release before compatibility is assessed.
        return False, False, str(error)
    install = decide_change(core, [notes], Change("install", candidate), extensions=[events])
    upgrade = decide_change(core, [notes, previous], Change("upgrade", candidate), extensions=[events])
    return not install, not upgrade, reference_status(candidate, candidate.references.uses[0], notes)


def review(root):
    """Compare the installed author tool, wheel admission and reviewed replacement with identical evidence."""
    from maxitor.core.plugins.wheel import read_wheel
    from maxitor_plugin_sdk.compat import ExtensionRelease, PluginPassport
    from maxitor_plugin_sdk.core_target import select_core

    data = _manifest(root, "references/manifest.json")
    version = (root / "core-version").read_text().strip()
    (bundle,) = (root / "bundle").glob("maxitor-*.whl")
    core = select_core(version, bundle).passport
    extension = yaml.safe_load((root / "events.yaml").read_bytes())["extensions"][0]
    events = ExtensionRelease("events", extension["version"])
    owner = root / data["notes"]["wheel"]
    notes = PluginPassport.of(read_wheel(owner.read_bytes(), expected_sha256=data["notes"]["sha256"]).passport)
    accepted, text = _author(root, FIXTURES / "reference_tasks", [], events.version)
    assert accepted and "unchecked (no owner evidence)" in text
    report = {"no_evidence": "unchecked"}
    with TemporaryDirectory(dir=root / "references") as work:
        for kind in ("tasks", "projects"):
            original = data["releases"][kind]
            path = root / original["wheel"]
            previous = PluginPassport.of(read_wheel(path.read_bytes(), expected_sha256=original["sha256"]).passport)
            cases = ("valid", "unknown_target", "incompatible_release")
            if kind == "tasks":
                cases += ("malformed", "indirect", "old_sdk")
            for case in cases:
                key = kind + "_" + case
                project, wheel = _candidate(path.parent / "project", Path(work) / key, case)
                author, text = _author(root, project, [owner], events.version)
                install, upgrade, status = _check_release(core, wheel, previous, notes, events)
                valid = case == "valid"
                inactive = kind == "tasks" and case in ("unknown_target", "incompatible_release")
                assert author == install == upgrade == (valid or inactive), (key, author, install, upgrade, status, text[-300:])
                if valid or inactive:
                    expected = "compatible" if valid else "incompatible"
                    assert status == expected and f": {expected}" in text, (key, status, text[-300:])
                    if inactive:
                        assert "optional use inactive" in text
                elif case in ("unknown_target", "incompatible_release"):
                    assert status == "incompatible" and "dependency:" in text, (key, status, text[-300:])
                else:
                    expected = {"old_sdk": "SDK", "indirect": "direct dependency", "malformed": "references"}[case]
                    assert expected in text and expected in status, (key, status, text[-300:])
                report[key] = "compatible" if valid else "inactive" if inactive else "refused"
    return report


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--export":
        raise SystemExit("expected --export PACKAGE")
    _export(sys.argv[2])
