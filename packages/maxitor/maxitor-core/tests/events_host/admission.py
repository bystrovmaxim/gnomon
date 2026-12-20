"""Compare installed tools, pinned targets, the activated API and physical SQL contracts."""

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import yaml
from maxitor.core.plugins.ddl import build_statements, version_grants
from maxitor_plugin_sdk.events.catalog import read_json
from maxitor_plugin_sdk.plugin_schema import read_plugin_schema, with_receipts

from . import installation
from .controls import HERE, PACKAGES
from .optional_build import FIXTURES, NOTES, OBSERVER, VERSIONS, WRITER


def cli(root):
    tool = root / "host/bin/maxitor"
    (extension,) = (root / "wheels").glob("maxitor_extension_events-*.whl")
    (core,) = (root / "bundle").glob("maxitor-*.whl")
    (old,) = (root / "baseline").glob("maxitor-*.whl")

    def run(args, code):
        result = subprocess.run([tool, *args], cwd=installation.ROOT, text=True, capture_output=True)
        assert result.returncode == code, (args[0], code, result.returncode, (result.stdout + result.stderr)[-350:])

    count = 0
    current = (root / "core-version").read_text().strip()
    # Exercise discovery and explicit targeting separately. The archived core cannot load this extension.
    for explicit, version, code in ((None, current, 0), (core, current, 0), (old, "4.22.0", 1)):
        target = ["--core", version] + (["--core-wheel", explicit] if explicit else [])
        run(["extension", "check", extension, *target], code)
        count += 1
        for project in ("template", "event-log"):
            args = [
                "plugin",
                "check",
                PACKAGES / ("maxitor-plugin-" + project),
                *target,
                "--event-catalog",
                root / "catalog.json",
            ]
            run([*args, "--extension", "events=1.4.0"], code)
            count += 1
            if not explicit:
                run(args, 1)
                run([*args, "--extension", "events=0.1.0"], 1)
                count += 2
    return count


def _history_indexes(schema, entries, snapshot):
    for item in schema.tables:
        history = item.name + "_versions"
        if item.mechanics:
            assert history + "_from" not in entries
            continue
        opening = entries[history + "_from"]
        suffix = "(organization_id, valid_from_at)"
        assert opening["amname"] == "btree" and opening["table_name"] == history and opening["note"]
        assert opening["definition"].endswith(suffix)
        assert not opening["indisunique"] and not opening["partial"]
        assert entries[history + "_open"]["partial"]
        # A second, differently named index on the same pair would double the subscriber's write cost.
        assert sum(r["definition"].endswith(suffix) for r in snapshot if r["table_name"] == history) == 1


async def indexes(root, state):
    from plugin_database import packaged_schema, prepare_plugin
    from plugin_issuer import NOTES, Issuer
    from tests.test_event_preview import test_enabled_release_controls_the_preview_and_coverage

    from .controls import Actor
    from .scenario import fresh

    async with fresh(root, state, "indexes") as (db, conn, _):
        await test_enabled_release_controls_the_preview_and_coverage(db)
        # The archived Notes wheel must run against its original SDK, before receipt tables existed.
        (legacy,) = (root / "baseline").glob("maxitor_plugin_template-*.whl")
        for artifact in (legacy, next((root / "baseline").glob("maxitor_plugin_sdk-*.whl"))):
            with ZipFile(artifact) as archive:
                archive.extractall(root / "legacy")
        old_schema = read_plugin_schema(root / "legacy/maxitor_notes/schema.yaml")
        dsn = await asyncio.to_thread(prepare_plugin, db["postgres"].rsplit("/", 1)[0], old_schema, receipts=False)
        issuer = Issuer()
        previous = Actor(root, "legacy.py", dsn=dsn, headers=issuer.reader(NOTES), jwks=issuer.tokens.jwks())
        baseline = await asyncio.to_thread(previous.wait)
        assert baseline["sdk"] == "1.11.0"
        await conn.execute("CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public")
        report = {"baseline": baseline}
        for version, folder, module in (
            ("notes_018", "legacy", "notes"),
            ("notes_022", "plugins", "notes"),
            ("event_log_130", "plugins", "event_log"),
        ):
            schema = packaged_schema(root / folder / ("maxitor_" + module) / "schema.yaml")
            if folder != "legacy":
                schema = with_receipts(schema)
            ddl = build_statements(schema)
            await conn.execute(
                f"CREATE ROLE plg_{version}; CREATE SCHEMA {version} AUTHORIZATION maxitor_installer; "
                f"SET ROLE maxitor_installer; SET search_path={version},public"
            )
            await conn.execute(";\n".join(ddl))
            await conn.execute("RESET ROLE; SET search_path=app,ext_events")
            await conn.execute(
                f"GRANT USAGE ON SCHEMA {version} TO plg_{version}; "
                + ";".join(version_grants(schema, version, "plg_" + version))
            )
            query = """SELECT t.relname AS table_name,i.relname,am.amname,pg_get_indexdef(i.oid) AS definition,
                   obj_description(i.oid,'pg_class') AS note,x.indisunique, x.indpred IS NOT NULL AS partial,
                   pg_get_userbyid(t.relowner) AS owner
                   FROM pg_index x JOIN pg_class i ON x.indexrelid=i.oid JOIN pg_class t ON t.oid=x.indrelid
                   JOIN pg_am am ON am.oid=i.relam JOIN pg_namespace n ON n.oid=t.relnamespace
                   WHERE n.nspname=$1 ORDER BY 2"""
            snapshot = await conn.fetch(query, version)
            entries = {r["relname"]: r for r in snapshot}
            assert snapshot and {r["owner"] for r in snapshot} == {"maxitor_installer"}
            _history_indexes(schema, entries, snapshot)
            if module == "event_log":
                assert entries["event_log_entries_i1"]["definition"].endswith("(organization_id, queue_position)")
            assert await conn.fetch(query, version) == snapshot
            report[version] = sorted(k for k in entries if k.endswith("_versions_from"))
        assert not await conn.fetchval("SELECT has_schema_privilege('plg_notes_022','event_log_130','USAGE')")
        assert not await conn.fetchval("SELECT has_schema_privilege('plg_event_log_130','notes_022','USAGE')")
        return report


def upgrade(root, state):
    child = {**state, "id": state["id"] + "-upgrade"}
    image = installation.docker("inspect", "-f", "{{.Image}}", installation.verify(state, "app"))
    try:
        installation.provision(root, child, image, upgrade=True)
        installation.agent(child, "start", background=True)
        for _ in range(90):
            if installation.agent(child, "status") == "ready":
                return json.loads(installation.agent(child, "admission"))
            time.sleep(0.25)
        raise TimeoutError("Upgraded core failed to activate")
    finally:
        installation.cleanup(child)


def check(root, state):
    with ZipFile(next((root / "bundle").glob("maxitor-*.whl"))) as wheel:
        raw = wheel.read("maxitor/core/maxitor-core.yaml")
        assert raw == (HERE.parent.parent / "maxitor/core/maxitor-core.yaml").read_bytes()
        expected = {**yaml.safe_load(raw), "version": (root / "core-version").read_text().strip()}
    actual = json.loads(installation.agent(state, "admission"))
    assert actual == upgrade(root, state)
    assert expected == actual.pop("passport")
    return dict(cli=cli(root), passport=expected["passport"], indexes=asyncio.run(indexes(root, state)), **actual)


def fixture_file(root, relative, expected=None):
    """Read only regular files inside this stand, before interpreting catalog or wheel bytes."""
    relative = Path(relative)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Invalid stand path")
    path = root
    # Inspect every component because the final file can be regular even when its parent is a link.
    for part in relative.parts:
        path /= part
        if path.is_symlink() or not path.exists() or path.stat().st_uid != os.getuid():
            raise ValueError("Foreign stand artifact")
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("Expected a regular stand artifact")
    if expected is not None and hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Stand artifact digest changed")
    return path


def write_release_manifest(root, releases):
    """Pin the exact wheel bytes at preparation time, before running any plugin process."""
    state = installation.owned(root)
    if releases.keys() != VERSIONS.keys():
        raise ValueError("Missing optional stand release")
    entries = {}
    for variant, artifact in releases.items():
        relative = Path("optional", variant, artifact.name)
        path = fixture_file(root, relative)
        if path.resolve() != artifact.resolve() or path.suffix != ".whl":
            raise ValueError("Unexpected stand release")
        entries[variant] = dict(wheel=str(relative), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    with (root / "optional/manifest.json").open("x") as stream:
        os.fchmod(stream.fileno(), 0o600)
        json.dump({"stand": state["id"], "releases": entries}, stream, sort_keys=True)


def _approved_file(root, pin):
    if not isinstance(pin, dict) or not isinstance(pin.get("sha256"), str):
        raise ValueError("Missing stand release digest")
    return fixture_file(root, pin["wheel"], pin["sha256"])


def _check_extraction(root, directory, wheel):
    unpacked = root / directory / "unpacked"
    with ZipFile(wheel) as archive:
        expected = set(archive.namelist())
        # An additional module can shadow the reviewed import even if every wheel member still matches.
        for path in unpacked.rglob("*"):
            if path.is_symlink() or (path.is_file() and path.relative_to(unpacked).as_posix() not in expected):
                raise ValueError("Unpacked stand release contains unreviewed files")
        for member in expected:
            path = fixture_file(root, directory / "unpacked" / member)
            if path.read_bytes() != archive.read(member):
                raise ValueError("Unpacked stand release changed")


def optional_releases(root):
    """Verify each release and its extracted process before executing the optional group."""
    from maxitor.core.plugins.wheel import read_wheel

    state = installation.owned(root)
    data = read_json(fixture_file(root, "optional/manifest.json").read_bytes())
    if data.get("stand") != state["id"] or data.get("releases", {}).keys() != VERSIONS.keys():
        raise ValueError("Foreign stand release manifest")
    result = {}
    for variant, pin in data["releases"].items():
        directory = Path("optional", variant)
        wheel = _approved_file(root, pin)
        if wheel.parent != root / directory or list(wheel.parent.glob("*.whl")) != [wheel]:
            raise ValueError("Ambiguous stand release")
        contents = read_wheel(wheel.read_bytes(), expected_sha256=pin["sha256"])
        producer = WRITER if variant in ("writer", "writer_additive") else OBSERVER
        if (contents.passport["id"], contents.dist_version) != (producer, VERSIONS[variant]):
            raise ValueError("Unexpected stand release identity")
        _check_extraction(root, directory, wheel)
        result[variant] = {
            "id": producer,
            "version": contents.dist_version,
            "sha256": pin["sha256"],
            "wheel": pin["wheel"],
        }
    return result


def _ordinary_catalog(root):
    catalog = fixture_file(root, "catalog.json")
    for entry in read_json(catalog.read_bytes())["releases"]:
        _approved_file(root, entry)
        if entry["id"] in (OBSERVER, WRITER):
            raise ValueError("Private fixture in general catalog")
    return catalog


def _mixed_project(root):
    mixed = root / "optional/mixed/project"
    fixture_file(root, mixed.relative_to(root) / "pyproject.toml")
    if any(item.is_symlink() for item in mixed.rglob("*")):
        raise ValueError("Unexpected link in mixed project")
    # The CLI reads a source project while the installer reads a wheel. Bind both to the same declarations.
    for member in ("maxitor-plugin.yaml", "event-contract.json"):
        source = Path("optional/mixed/project/src/optional_observer") / member
        reviewed = Path("optional/mixed/unpacked/optional_observer") / member
        if fixture_file(root, source).read_bytes() != fixture_file(root, reviewed).read_bytes():
            raise ValueError("Mixed CLI input differs from the reviewed release")
    return mixed


def _writer_catalog(root, releases, here):
    # Keep the required writer isolated so the ordinary catalog can still exercise the missing-source refusal.
    writers = []
    for name in ("writer", "writer_additive"):
        pin = releases[name]
        wheel = _approved_file(root, pin)
        shutil.copyfile(wheel, here / wheel.name)
        writers.append({**pin, "wheel": wheel.name})
    sources = here / "writers.json"
    sources.write_text(json.dumps({"releases": writers}))
    return sources


def optional_cli(root):
    """Run the installed CLI with empty, ordinary and isolated writer catalogs. Report no raw diagnostics."""
    releases = optional_releases(root)
    tool = fixture_file(root, "host/bin/maxitor")
    current = fixture_file(root, "core-version").read_text().strip()
    catalog = _ordinary_catalog(root)
    (extension,) = (root / "wheels").glob("maxitor_extension_events-*.whl")
    version = extension.name.split("-")[1]
    (sdk,) = root.glob("host/lib/python*/site-packages/maxitor_plugin_sdk-*.dist-info/METADATA")
    installed = fixture_file(root, sdk.relative_to(root)).read_text().splitlines()
    (sdk_wheel,) = (root / "bundle").glob("maxitor_plugin_sdk-*.whl")
    sdk_version = sdk_wheel.name.split("-")[1]
    assert sdk_version == "2.4.0" and f"Version: {sdk_version}" in installed

    def verify(project, catalogs, code):
        args = [tool, "plugin", "check", project, "--core", current, "--extension", "events=" + version]
        for source in catalogs:
            args.extend(["--event-catalog", source])
        result = subprocess.run(
            args,
            cwd=installation.ROOT,
            capture_output=True,
            text=True,
            env={"PATH": os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1"},
        )
        assert result.returncode == code, ("plugin check", code, result.returncode)
        return result.stdout

    observer = FIXTURES / "optional_observer"
    pending = verify(observer, (), 0)
    compared = verify(observer, (catalog,), 0)
    assert pending.count("· pending") == compared.count("· compatible") == 2
    assert pending.count(NOTES) == compared.count(NOTES) == 2
    mixed = _mixed_project(root)
    with TemporaryDirectory() as temporary:
        here = Path(temporary)
        sources = _writer_catalog(root, releases, here)
        assert WRITER in verify(mixed, (), 1)
        assert WRITER in verify(mixed, (catalog,), 1)
        assert verify(mixed, (catalog, sources), 0).count("· compatible") == 2

        # Receiver evidence is a local contract. A missing provider must never mask a broken route.
        broken = here / "invalid"
        shutil.copytree(observer, broken, ignore=shutil.ignore_patterns("__pycache__"))
        evidence = broken / "src/optional_observer/event-contract.json"
        contract = json.loads(evidence.read_bytes())
        contract["receivers"]["/events/item-added"]["route"] += "/wrong"
        evidence.write_text(json.dumps(contract))
        for catalogs in ((), (catalog,)):
            assert "wrong receiver route" in verify(broken, catalogs, 1)
    return {
        "sdk": sdk_version,
        "standalone": {"pending": 2, "compatible": 2},
        "mixed": {"required": WRITER, "missing_refused": True},
        "invalid_route_refusals": 2,
        "releases": releases,
    }
