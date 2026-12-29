"""Build isolated, private releases without modifying the source package or the public catalog."""

import hashlib
import importlib
import json
import os
import shutil
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile

import yaml

FIXTURES = Path(__file__).resolve().parent / "fixtures"
WEB = FIXTURES.parents[4] / "maxitor-plugin-dashboard/web"
OBSERVER = "io.test.optional-observer"
WRITER = "io.test.optional-writer"
NOTES = "io.github.bystrovmaxim.notes"
VERSIONS = {
    "standalone": "1.1.0",
    "repair": "1.1.1",
    "reordered": "1.1.2",
    "withdrawn": "1.2.0",
    "wildcard": "1.3.0",
    "mixed": "2.0.0",
    "optional": "2.0.1",
    "separate": "3.0.0",
    "grouped": "3.0.1",
    "overlap": "3.0.2",
    "writer": "1.0.0",
    "writer_additive": "1.1.0",
}


def _export(name):
    """Project only one package's own machine, in a fresh interpreter."""
    from maxitor_plugin_sdk.events.export import export_graph, load_service
    from maxitor_plugin_sdk.events.projection import canonical, project

    load_service(name)
    module = importlib.import_module(name + ".app")
    passport = module.PASSPORT
    adapter = module.create_app("postgresql://localhost/unused", "https://example.invalid/jwks").state.action_adapter
    graph = export_graph(
        adapter.machine.graph_coordinator,
        writer=passport["id"],
        events=passport["events"],
        adapter=adapter,
        prefix=module.PREFIX,
        capture=True,
    )
    sys.stdout.buffer.write(canonical(project(graph, passport["version"])))


def _subscription(writer, event, path):
    return {"from": writer, "events": [event], "channels": ["business"], "levels": ["info"], "receiver": path}


def _declare(doc, variant):
    doc["version"] = VERSIONS[variant]
    if doc["id"] == WRITER:
        if variant == "writer_additive":
            doc["events"]["sends"].append(dict(event="ItemRenamedEvent", channels=["business"], levels=["info"]))
        return
    rules = doc["events"]["receives"]
    core = _subscription("core", "InvitationAcceptedEvent", "/events/invitation-accepted")
    writer = dict(id=WRITER, name="optional_writer", version=">=1,<2", optional=True)
    if variant in ("mixed", "optional"):
        if variant == "mixed":
            writer = dict(id=WRITER, version=">=1,<2", source={"pip": "maxitor-test-optional-writer"})
        doc["dependencies"].append(writer)
        rules.extend([core, _subscription(WRITER, "ItemAddedEvent", "/events/writer-added")])
    elif variant in ("separate", "grouped", "overlap"):
        doc["dependencies"][-1] = writer
        for rule in rules:
            rule["from"] = WRITER
        if variant == "grouped":
            rules[:] = [dict(rules[0], events=["ItemAddedEvent", "ItemRenamedEvent"], receiver="/events/items")]
        elif variant == "overlap":
            rules[1] = dict(deepcopy(rules[0]), channels="any")
    elif variant == "reordered":
        rules.reverse()
    elif variant == "withdrawn":
        # Keep the SDK's mark and receipt tables while withdrawing both optional rules.
        rules[:] = [core]
    elif variant == "wildcard":
        for rule in rules:
            rule["receiver"] = "/events/items"
        rules.append(dict(deepcopy(rules[0]), events="any"))


def _web(project, name, version):
    """Use the existing panel build and lock. Only the private observer has a result page."""
    web = project / "web"
    page = web / "app/[org]/page.tsx"
    page.parent.mkdir(parents=True)
    for item in ("package.json", "package-lock.json", "app/layout.tsx", "next.config.ts", "tsconfig.json"):
        text = (WEB / item).read_text()
        if item.endswith(".json") and item.startswith("package"):
            data = json.loads(text)
            root = data["packages"][""] if item == "package-lock.json" else data
            for obj in (data, root):
                obj.update(name=f"maxitor-test-{name.replace('_', '-')}-web", version=version)
            text = json.dumps(data, indent=2) + "\n"
        (web / item).write_text(text.replace("/p/dashboard", "/p/" + name))
    source = FIXTURES / name / "page.tsx"
    if source.is_file():
        shutil.copyfile(source, page)
    else:
        page.write_text(
            'import { PanelPage } from "@maxitor/panel";\n'
            'export default function Page() { return <PanelPage title="Events">{null}</PanelPage>; }\n'
        )


def _build(destination, variant, customize):
    from maxitor_plugin_sdk.events.catalog import review_wheel

    name = "optional_writer" if variant in ("writer", "writer_additive") else "optional_observer"
    project = destination / "project"
    template = FIXTURES / name
    shutil.copytree(
        template / "src", project / "src", ignore=shutil.ignore_patterns("__pycache__", "event-contract.json")
    )
    original = VERSIONS["writer" if name == "optional_writer" else "standalone"]
    metadata = (template / "pyproject.toml").read_text().replace(
        f'version = "{original}"', f'version = "{VERSIONS[variant]}"'
    )
    (project / "pyproject.toml").write_text(metadata)
    _web(project, name, VERSIONS[variant])
    source = project / "src" / name
    passport = source / "maxitor-plugin.yaml"
    doc = yaml.safe_load(passport.read_bytes())
    _declare(doc, variant)
    passport.write_text(yaml.safe_dump(doc, sort_keys=False))
    if customize is not None:
        name = customize(project, variant, name)
        source = project / "src" / name
    env = {**os.environ, "PYTHONPATH": str(project / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("MAXITOR_EVENTS_DEPLOYMENT", None)
    contract = subprocess.check_output(
        [sys.executable, Path(__file__).resolve(), "--export", name], cwd=project, env=env
    )
    (source / "event-contract.json").write_bytes(contract)
    subprocess.run(["uv", "build", "--wheel", "-q", "-o", destination, project], cwd=project, check=True)
    (path,) = destination.glob("*.whl")
    with ZipFile(path) as wheel:
        review_wheel(wheel, f"{name}/maxitor-plugin.yaml")
        wheel.extractall(destination / "unpacked")
    return path


def build(root, variants=None, *, customize=None):
    """Return the reviewed wheels. Each has separate project and unpacked directories beside it."""
    result = {}
    for variant in VERSIONS if variants is None else variants:
        if variant not in VERSIONS:
            raise ValueError(f"unknown optional release {variant}")
        result[variant] = _build(Path(root).resolve() / "optional" / variant, variant, customize)
    return result


def writer_catalog(releases):
    """A separate catalog for the mandatory source in the mixed observer."""
    directory = releases["writer"].parent.parent
    catalog = directory / "writers.json"
    entries = []
    for variant in ("writer", "writer_additive"):
        if variant in releases:
            path = releases[variant]
            entries.append(
                dict(
                    id=WRITER,
                    version=VERSIONS[variant],
                    wheel=str(path.relative_to(directory)),
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                )
            )
    catalog.write_text(json.dumps({"releases": entries}))
    return catalog


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--export":
        raise SystemExit("expected --export PACKAGE")
    _export(sys.argv[2])
