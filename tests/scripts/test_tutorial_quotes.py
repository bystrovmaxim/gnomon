# tests/scripts/test_tutorial_quotes.py
"""
The plugin tutorial cannot drift from the template: every code block marked ``<!-- quote: <path> -->`` is, line for
line, a run of that file's lines, and every chapter the index links to exists and links back to its neighbours.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import runpy
import shlex
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator
from maxitor_plugin_sdk.checks import navigation_problems, passport_problems
from maxitor_plugin_sdk.compat import CorePassport, PluginPassport, decide
from maxitor_plugin_sdk.extensions.release import Release

REPO_ROOT = Path(__file__).resolve().parents[2]
TUTORIAL = REPO_ROOT / "docs" / "plugins" / "tutorial"
QUOTE = re.compile(r"<!-- quote: (?P<path>[^ ]+) -->\n```[a-z]*\n(?P<body>.*?)\n```", re.S)
CHAPTERS = sorted(path for path in TUTORIAL.glob("*.md") if not path.name.endswith(".ru_draft.md"))


def quotes() -> list[tuple[str, str, str]]:
    """Every quoted block: the chapter, the file it quotes, its text."""
    return [
        (chapter.name, match["path"], match["body"])
        for chapter in CHAPTERS
        for match in QUOTE.finditer(chapter.read_text(encoding="utf-8"))
    ]


def is_run_of(body: str, text: str) -> bool:
    """Whether ``body``'s lines stand one after another in ``text``."""
    wanted, lines = body.splitlines(), text.splitlines()
    return any(lines[i : i + len(wanted)] == wanted for i in range(len(lines) - len(wanted) + 1))


@pytest.mark.parametrize(("chapter", "path", "body"), quotes(), ids=lambda value: str(value)[:40])
def test_every_quote_is_the_files_own_text(chapter: str, path: str, body: str) -> None:
    source = REPO_ROOT / path
    assert source.is_file(), f"{chapter} quotes {path}, which does not exist"
    assert is_run_of(body, source.read_text(encoding="utf-8")), f"{chapter}: a quote of {path} no longer matches the file"


def test_a_changed_or_moved_line_is_caught() -> None:
    text = "first\nsecond\nthird\n"
    assert is_run_of("second\nthird", text)
    assert not is_run_of("second\nthird!", text)
    assert not is_run_of("first\nthird", text)


def test_every_chapter_the_index_links_to_exists() -> None:
    index = (TUTORIAL / "index.md").read_text(encoding="utf-8")
    linked = re.findall(r"\]\(([0-9]{2}-[a-z-]+\.md)\)", index)
    for name in linked:
        assert (TUTORIAL / name).is_file(), name
    assert {path.name for path in CHAPTERS} - {"index.md"} == set(linked)


def test_dependency_chapter_shows_real_sender_receiver_and_receipt() -> None:
    chapter = "17-depending-on-another-plugin.md"
    assert f"]({chapter})" in (TUTORIAL / "13-tests.md").read_text()
    parts = {Path(path).name for name, path, _ in quotes() if name == chapter}
    assert {"maxitor-plugin.yaml", "invitation_accepted_action.py", "test_invitation_receiver.py"} <= parts
    text = (TUTORIAL / chapter).read_text()
    assert "POST /api/v1/gateway/exchange" in text
    assert "GET /p/notes/api/atlas/lists/list_items" in text
    assert "ItemRenamedEvent" in text


DEPENDENCY_CHAPTER = TUTORIAL / "17-depending-on-another-plugin.md"
CONSUMER = REPO_ROOT / "packages/maxitor-plugin-dashboard/src/maxitor_dashboard"
PROVIDER = REPO_ROOT / "packages/maxitor-plugin-template/src/maxitor_notes"
SCHEMAS = REPO_ROOT / "packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/schemas"


def example(name: str) -> dict:
    match = re.search(rf"<!-- example: {name} -->\n```yaml\n(.*?)\n```", DEPENDENCY_CHAPTER.read_text(), re.S)
    assert match, name
    return yaml.safe_load(match[1])


def test_required_optional_and_api_only_examples_use_the_distributed_contracts() -> None:
    fragments = [
        yaml.safe_load(body) for chapter, path, body in quotes()
        if chapter == DEPENDENCY_CHAPTER.name and "maxitor_dashboard/" in path and path.endswith(".yaml")
    ]
    source = yaml.safe_load((CONSUMER / "maxitor-plugin.yaml").read_text())
    navigation = yaml.safe_load((CONSUMER / "navigation.yaml").read_text())
    assert {"dependencies": source["dependencies"]} in fragments
    standalone, attached = navigation["nodes"]
    api_only = {"navigation": 4, "nodes": [standalone]}
    assert api_only in fragments and [attached] in fragments
    assert not navigation_problems(api_only, source) and not navigation_problems(navigation, source)
    assert navigation_problems(navigation, {**source, "dependencies": []})

    required = {**source, **example("required")}
    provider = PluginPassport.of(yaml.safe_load((PROVIDER / "maxitor-plugin.yaml").read_text()))
    schema = Draft202012Validator(json.loads((SCHEMAS / "plugin-passport-6.schema.json").read_text()))
    core_file = REPO_ROOT / "packages/maxitor/maxitor-core/maxitor/core/maxitor-core.yaml"
    core = CorePassport.of(dict(yaml.safe_load(core_file.read_text()), version="4.26.0"))
    for doc, expected in ((required, ["dependency"]), (source, [])):
        schema.validate(doc)
        assert not passport_problems(doc)
        consumer = PluginPassport.of(doc)
        issues = decide(core, [consumer])
        assert [r.kind for r in issues] == expected
        assert decide(core, [consumer, provider], extensions=[Release("events", "1.5.0")]) == []
        assert consumer.dependencies[0].matches(provider)
    assert required["dependencies"][0]["source"] == {"pip": "maxitor-plugin-template"}
    optional = PluginPassport.of(source)
    edge, = optional.dependencies
    assert not edge.matches(replace(provider, id="org.unrelated.notes"))
    assert not edge.matches(replace(provider, name="different"))
    assert not edge.matches(replace(provider, version="1.0.0"))
    older = replace(core, reads={**core.reads, "plugin-passport": [3, 4, 5]})
    assert [r.kind for r in decide(older, [optional])] == ["format"]


def test_optional_declaration_is_direct_and_grouping_changes_the_unit_of_review():
    text = DEPENDENCY_CHAPTER.read_text()
    assert "cannot supply a subscription" not in text
    assert "[0, 1, 0, 1]" in text and "replay_copies" in text
    assert "optional" in (TUTORIAL / "index.md").read_text().split("| 17 |")[1].splitlines()[0]
    path = "packages/maxitor/maxitor-core/tests/events_host/fixtures/optional_observer/src/optional_observer/maxitor-plugin.yaml"
    (fragment,) = [yaml.safe_load(body) for chapter, name, body in quotes() if chapter == DEPENDENCY_CHAPTER.name and name == path]
    document = yaml.safe_load((REPO_ROOT / path).read_text())
    assert fragment["dependencies"] == document["dependencies"]
    first, second = fragment["events"]["receives"]
    grouped = example("grouped")["receives"]
    assert grouped == [dict(first, events=first["events"] + second["events"], receiver="/events/items")]
    assert not passport_problems(document)
    document["events"]["receives"][0].update(example("refused-subscription"))
    message = "events: io.example.missing must be the core or a direct dependency"
    assert message in passport_problems(document) and message in text


@pytest.fixture(scope="module", name="author_projects")
def build_author_projects(tmp_path_factory):
    """Install the real CLI and SDK from wheels, with the test interpreter supplying their dependencies."""
    work = tmp_path_factory.mktemp("chapter17")
    for package in ("maxitor", "maxitor-plugin-sdk", "maxitor-plugin-template"):
        target = work / ("provider" if package == "maxitor-plugin-template" else "kit")
        subprocess.run(["uv", "build", "--wheel", "--out-dir", target, REPO_ROOT / "packages" / package], check=True)
    subprocess.run(
        ["uv", "pip", "install", "--python", sys.executable, "--target", work / "tools",
         "--no-index", "--no-deps", *(work / "kit").glob("*.whl")],
        check=True,
    )
    (notes,) = (work / "provider").glob("*.whl")
    entry = {
        "id": "io.github.bystrovmaxim.notes", "version": notes.name.split("-")[1],
        "wheel": str(notes.relative_to(work)), "sha256": hashlib.sha256(notes.read_bytes()).hexdigest(),
    }
    (work / "catalog.json").write_text(json.dumps({"releases": [entry]}))
    builder = runpy.run_path(str(REPO_ROOT / "packages/maxitor/maxitor-core/tests/events_host/optional_build.py"))
    releases = builder["build"](work, ["standalone", "mixed", "writer", "separate", "grouped"])
    builder["writer_catalog"](releases)
    shutil.copytree(work / "optional/standalone/project", work / "invalid")
    passport = work / "invalid/src/optional_observer/maxitor-plugin.yaml"
    doc = yaml.safe_load(passport.read_text())
    doc["events"]["receives"][0].update(example("refused-subscription"))
    passport.write_text(yaml.safe_dump(doc))
    return work


@pytest.mark.parametrize(("case", "status", "expected"), [
    ("pending", 0, ["· pending", "· pending"]),
    ("connected", 0, ["· compatible", "· compatible"]),
    ("mixed-missing", 1, ["io.test.optional-writer is not installed"]),
    ("mixed", 0, ["· compatible", "· compatible"]),
    ("separate", 0, ["· compatible", "· incompatible"]),
    ("grouped", 0, ["· incompatible"]),
    ("invalid", 1, ["io.example.missing must be the core or a direct dependency"]),
])
def test_documented_subscription_commands_against_wheels(author_projects, case, status, expected):
    commands = dict(re.findall(r"<!-- check: ([a-z-]+) -->\n```bash\n(maxitor plugin check [^\n]+)\n```", DEPENDENCY_CHAPTER.read_text()))
    args = shlex.split(commands[case])
    result = subprocess.run(
        [author_projects / "tools/bin/maxitor", *args[1:]], cwd=author_projects,
        env={**os.environ, "PYTHONPATH": str(author_projects / "tools")}, text=True, capture_output=True, check=False,
    )
    assert result.returncode == status, result.stdout + result.stderr
    if status:
        assert expected[0] in result.stdout
    else:
        assert re.findall(r"· [a-z]+", result.stdout) == expected


def test_api_only_read():
    import asyncio
    from unittest.mock import patch

    import httpx
    from maxitor_dashboard.provider_gateway import ItemUnavailableError, ProviderGatewayController
    from pydantic import SecretStr

    def respond(request):
        if request.url.path == "/api/v1/gateway/availability":
            return httpx.Response(200, json={"available": True, "attachments": {}})
        assert request.url.path == "/p/notes/api/atlas/lists/list_items"
        if request.headers["authorization"] == "Bearer allowed":
            return httpx.Response(200, json={"entries": [{"key": "7", "title": "Cedar"}], "next": None})
        return httpx.Response(404)

    url = "https://gateway.invalid"
    provider = ProviderGatewayController(url, transport=httpx.MockTransport(respond))
    with patch.dict("os.environ", MAXITOR_GATEWAY_URL=url):
        for actor in ("allowed", "denied"):
            credential = SecretStr(actor)
            access = asyncio.run(provider.availability("atlas", credential))
            assert access.available and access.attachments == {}
            try:
                page = asyncio.run(provider.items("atlas", credential, after=None, at=None))
                assert actor == "allowed" and page.entries[0].title == "Cedar"
            except ItemUnavailableError as error:
                assert actor == "denied" and error.status == 404
