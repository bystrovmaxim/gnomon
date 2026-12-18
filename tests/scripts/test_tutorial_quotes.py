# tests/scripts/test_tutorial_quotes.py
"""
The plugin tutorial cannot drift from the template: every code block marked ``<!-- quote: <path> -->`` is, line for
line, a run of that file's lines, and every chapter the index links to exists and links back to its neighbours.
"""

from __future__ import annotations

import json
import re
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
    core = CorePassport.of(dict(yaml.safe_load(core_file.read_text()), version="4.25.0"))
    for doc, expected in ((required, ["dependency"]), (source, [])):
        schema.validate(doc)
        assert passport_problems(doc) == []
        consumer = PluginPassport.of(doc)
        issues = decide(core, [consumer])
        assert [r.kind for r in issues] == expected
        assert decide(core, [consumer, provider], extensions=[Release("events", "1.4.0")]) == []
        assert consumer.dependencies[0].matches(provider)
    assert required["dependencies"][0]["source"] == {"pip": "maxitor-plugin-template"}
    optional = PluginPassport.of(source)
    edge, = optional.dependencies
    assert not edge.matches(replace(provider, id="org.unrelated.notes"))
    assert not edge.matches(replace(provider, name="different"))
    assert not edge.matches(replace(provider, version="1.0.0"))
    older = replace(core, reads={**core.reads, "plugin-passport": [3, 4, 5]})
    assert [r.kind for r in decide(older, [optional])] == ["format"]


def test_optional_subscription_example_is_rejected_for_the_documented_reason() -> None:
    document = yaml.safe_load((CONSUMER / "maxitor-plugin.yaml").read_text())
    document["dependencies"].append({"extension": "events", "version": ">=1.4,<2"})
    document.update(example("refused-subscription"))
    message = "optional dependency io.github.bystrovmaxim.notes cannot supply a subscription"
    assert any(message in reason for reason in passport_problems(document))
    assert message in DEPENDENCY_CHAPTER.read_text()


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
