"""Exercise the protected reference walkthrough with the same wheels and selectors that authors receive."""

import ast
import json
import os
import re
import runpy
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path
from string import Template
from zipfile import ZipFile

import yaml
from maxitor.core.migrate import MIGRATIONS
from maxitor.core.plugins.actions.repair_reference_operation_action import (
    RepairReferenceOperationParams,
    RepairReferenceOperationResult,
)
from maxitor_plugin_sdk import references
from maxitor_plugin_sdk.events.catalog import review_wheel

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "packages/maxitor/maxitor-core"
HOST = CORE / "tests/events_host"
TASKS = HOST / "fixtures/reference_tasks/src/reference_tasks"
NOTES = ROOT / "packages/maxitor-plugin-template/src/maxitor_notes"
PLUGINS = ROOT / "docs/plugins"
GUIDE = PLUGINS / "protected-references.md"
QUICKSTART = ROOT / "specs/095-protected-plugin-references/quickstart.md"


def examples(language):
    guide = GUIDE.read_text().split("## Verify the integration", 1)[0]
    return re.findall(rf"```{language}\n(.*?)\n```", guide, re.S)


def test_passports_match_the_four_reviewed_wheels(plugin_author_wheels, tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(HOST))
    builder = runpy.run_path(str(HOST / "reference_build.py"))
    paths = builder["consumers"](tmp_path)
    (paths["notes"],) = (plugin_author_wheels / "provider").glob("*.whl")
    passports = {text.splitlines()[0].removeprefix("# ").lower(): yaml.safe_load(text) for text in examples("yaml")}
    assert set(passports) == set(paths) == {"notes", "tasks", "projects", "calendar"}
    fields = ("passport", "id", "name", "sdk", "requires", "dependencies", "references")
    for kind, path in paths.items():
        with ZipFile(path) as archive:
            (member,) = [name for name in archive.namelist() if name.endswith("/maxitor-plugin.yaml")]
            passport = review_wheel(archive, member).passport
        assert passports[kind] == {key: passport[key] for key in fields}, kind


def test_documented_sdk_calls_against_the_packaged_sdk(plugin_author_wheels):
    check, resource, wrapper, owner, guard, consumer, attach = examples("python")
    for snippet in resource, wrapper:
        filename, _, body = snippet.partition("\n")
        assert body in (TASKS / filename.removeprefix("# ")).read_text()
    for example, path in (
        (owner, NOTES / "app.py"),
        (guard, NOTES / "actions/write_note_revision_action.py"),
        (consumer, TASKS / "app.py"),
    ):
        statements = {ast.dump(node) for node in ast.walk(ast.parse(path.read_text()))}
        for statement in ast.parse(example).body:
            assert ast.dump(statement) in statements, (path, ast.unparse(statement))
    documented = re.findall(r"`POST /references/(\w+)` \| `(\w+)`", GUIDE.read_text())
    assert len(documented) == 5
    assert documented == re.findall(r'\("(\w+)", ref\.(\w+Action)\)', (TASKS / "app.py").read_text())
    assert all(hasattr(references, action) for _, action in documented)

    seed = """
from uuid import uuid4
task = {"source": {"type": "task", "key": "42", "lifetime": str(uuid4())},
        "slots": [{"relation": use.relation, "owner": use.owner,
                   "slot": {"id": str(uuid4()), "key": "brief", "version": 0}}]}
target = {"type": "note", "key": str(uuid4()), "lifetime": str(uuid4())}
"""
    verify = """
assert body["source"] == task["source"] and body["target"] == target
assert body["slot"] == task["slots"][0]["slot"] and body["relation"] == use.relation
assert body["owner"] == owner.id and AttachReferenceParams.model_validate(body) == request
"""
    subprocess.run(
        [sys.executable, "-c", "\n".join([check, seed, attach, verify])], cwd=ROOT, check=True,
        env={**os.environ, "PYTHONPATH": str(plugin_author_wheels / "tools")},
    )
    (example,) = examples("json")
    result = references.AttachReferenceResult.model_validate_json(example)
    assert result.outcome == "saved" and result.generation and result.slot_version == 1


def test_documented_cli_uses_the_installed_wheels(plugin_author_wheels):
    kit = plugin_author_wheels
    (wheel,) = (kit / "provider").glob("*.whl")
    version = tomllib.loads((ROOT / "packages/maxitor/pyproject.toml").read_text())["project"]["version"]
    (example,) = examples("bash")
    commands = [line for line in example.replace("\\\n", "").splitlines() if " plugin check " in line]
    for line, expected in zip(commands, ("unchecked (no owner evidence)", "compatible"), strict=True):
        assert line in QUICKSTART.read_text().replace("\\\n", "")
        args = shlex.split(Template(line).substitute(
            RUN_DIR=str(kit), FIXTURE=str(HOST / "fixtures/reference_tasks"), CORE_VERSION=version, NOTES_WHEEL=str(wheel),
        ))
        assert args[0] == str(kit / "host/bin/maxitor")
        result = subprocess.run(
            [kit / "tools/bin/maxitor", *args[1:]], cwd=kit, check=True, capture_output=True, text=True,
            env={**os.environ, "PYTHONPATH": str(kit / "tools")},
        )
        assert re.search(rf"\b{re.escape(expected)}(?:\s|$)", result.stdout), result.stdout


def test_reviewed_repair_has_scoped_authority_and_a_receipt():
    section = (PLUGINS / "core-api.md").read_text().split("### Inspect and repair a reservation\n")[1].split("\n##", 1)[0]
    request, answer = re.findall(r"```json\n(.*?)\n```", section, re.S)
    params = RepairReferenceOperationParams.model_validate_json(request)
    result = RepairReferenceOperationResult.model_validate_json(answer)
    assert params.observed == "reserved" and result.outcome == "repaired"
    assert result.audit.operator and result.audit.reason == params.reason and params.reason.strip()
    assert result.model_dump(mode="json", exclude_unset=True) == json.loads(answer)
    for boundary in ("MAXITOR_REFERENCE_OPERATORS", "cancelled", "unknown", "missing", "live", "reference_review_stale", "writable tab"):
        assert boundary in section
    for page in "index.md", "17-depending-on-another-plugin.md":
        assert "](../protected-references.md" in (PLUGINS / "tutorial" / page).read_text()


def check_tests(line, paths):
    args = shlex.split(Template(line).substitute(paths))
    selectors = []
    if "-k" in args:
        assert args[-2] == "-k"
        selectors = args[-1].split(" or ")
        args = args[:-2]
    for argument in args[6 if args[0] == "uv" else 3:]:
        name, _, group = argument.partition("::")
        text = (ROOT / name).read_text()
        if name.endswith(".ts"):
            assert "node:test" in text and re.search(r"\btest\(", text)
        else:
            tree = ast.parse(text)
            tests = [node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith("test_")]
            assert tests, name
            if group:
                assert any(isinstance(item, ast.ClassDef) and item.name == group for item in tree.body), argument
            if name.endswith("/test_migration.py"):
                tests.extend(file.name for file in MIGRATIONS.glob("*/*.sql"))
            for term in selectors:
                assert any(term in test for test in tests), (name, term)
        yield name


def test_quickstart_selects_existing_tests_and_stand_groups():
    guide = QUICKSTART.read_text()
    paths = dict(re.findall(r"^export (\w+)=(packages/[\w/-]+)$", guide, re.M))
    selected = set()
    for line in guide.splitlines():
        if line.startswith(("uv run --frozen --extra dev pytest ", "node --experimental-strip-types --test ")):
            selected.update(check_tests(line, paths))
    assert "tests/scripts/test_reference_guides.py" in selected
    for variable in "CORE", "NOTES", "SDK":
        for pattern in "tests/test_reference*.py", "web/tests/reference-*.test.ts":
            for file in (ROOT / paths[variable]).glob(pattern):
                assert str(file.relative_to(ROOT)) in selected, file
    for script in re.findall(r'^node (\S+\.mjs)', guide, re.M):
        assert (ROOT / script).is_file()
    assert 'python "$CORE/tests/reference_registry_postgres.py"' in guide
    assert "asyncio.run(main())" in (CORE / "tests/reference_registry_postgres.py").read_text()
    assert 'export HOST="$CORE/tests/events_host/stand.py"' in guide
    assert re.findall(r'python "\$HOST" (\w+) ', guide) == ["prepare", "run", "start", "check", "stop"]
    (group,) = re.findall(r'python "\$HOST" check --root "\$RUN_DIR" --group (\w+)', guide)
    help_text = subprocess.check_output([sys.executable, HOST / "stand.py", "check", "--help"], text=True)
    assert group == "references" and group in help_text and "def check(" in (HOST / f"{group}.py").read_text()
    assert "bash scripts/core-stand.sh events" in guide and (ROOT / "scripts/core-stand.sh").is_file()
    assert "node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --references" in guide
    assert 'process.argv.includes("--references")' in (CORE / "web/scripts/check-core.mjs").read_text()
    assert "export async function checkReferences(" in (CORE / "web/scripts/check-references.mjs").read_text()
