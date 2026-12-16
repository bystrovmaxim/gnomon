"""Compare installed tools, pinned targets, the activated API and physical SQL contracts."""

import asyncio
import json
import subprocess
import time
from zipfile import ZipFile

import yaml
from maxitor.core.plugins.ddl import build_statements
from maxitor_plugin_sdk.plugin_schema import read_plugin_schema, with_receipts

from . import installation
from .controls import HERE, PACKAGES
from .scenario import fresh


def cli(root):
    tool = root / "host/bin/maxitor"
    (extension,) = (root / "wheels").glob("maxitor_extension_events-*.whl")
    (core,) = (root / "bundle").glob("maxitor-*.whl")
    (old,) = (root / "baseline").glob("maxitor-*.whl")

    def run(args, code):
        result = subprocess.run([tool, *args], cwd=installation.ROOT, text=True, capture_output=True)
        assert result.returncode == code, (args[0], code, result.returncode, (result.stdout + result.stderr)[-350:])

    count = 0
    for explicit, version, code in ((None, "4.23.0", 0), (core, "4.23.0", 0), (old, "4.22.0", 1)):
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
            run([*args, "--extension", "events=1.3.0"], code)
            count += 1
            if not explicit:
                run(args, 1)
                run([*args, "--extension", "events=0.1.0"], 1)
                count += 2
    return count


async def indexes(root, state):
    from plugin_database import prepare_plugin
    from plugin_issuer import NOTES, Issuer
    from tests.test_event_preview import test_enabled_release_controls_the_preview_and_coverage

    from .controls import Actor

    async with fresh(root, state, "indexes") as (db, conn, _):
        await test_enabled_release_controls_the_preview_and_coverage(db)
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
            ("notes_019", "plugins", "notes"),
            ("event_log_100", "plugins", "event_log"),
        ):
            schema = read_plugin_schema(root / folder / ("maxitor_" + module) / "schema.yaml")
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
                f"GRANT SELECT,INSERT,UPDATE ON ALL TABLES IN SCHEMA {version} TO plg_{version}"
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
            for item in schema.tables:
                history = item.name + "_versions"
                if item.mechanics:
                    assert history + "_from" not in entries
                    continue
                opening = entries[history + "_from"]
                assert opening["amname"] == "btree" and opening["table_name"] == history and opening["note"]
                assert opening["definition"].endswith("(organization_id, valid_from_at)")
                assert not opening["indisunique"] and not opening["partial"]
                assert entries[history + "_open"]["partial"]
                assert (
                    len(
                        [
                            r
                            for r in snapshot
                            if r["table_name"] == history
                            and r["definition"].endswith("(organization_id, valid_from_at)")
                        ]
                    )
                    == 1
                )
            if module == "event_log":
                assert entries["event_log_entries_i1"]["definition"].endswith("(organization_id, queue_position)")
            assert await conn.fetch(query, version) == snapshot
            report[version] = sorted(k for k in entries if k.endswith("_versions_from"))
        assert not await conn.fetchval("SELECT has_schema_privilege('plg_notes_019','event_log_100','USAGE')")
        assert not await conn.fetchval("SELECT has_schema_privilege('plg_event_log_100','notes_019','USAGE')")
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
