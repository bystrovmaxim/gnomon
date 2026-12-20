"""Keep the plugin reference in step with the panel, the Python SDK and the tutorial."""

from __future__ import annotations

import ast
import asyncio
import json
import re
import tomllib
from pathlib import Path
from typing import get_args, get_type_hints
from urllib.parse import unquote

import httpx
import pytest
import yaml
from maxitor.core.actions.event_status_action import StatusResult
from maxitor.core.plugins.actions.preview_plugin_change_action import PreviewParams, PreviewResult
from maxitor.core.plugins.actions.skip_delivery_action import SkipDeliveryParams
from maxitor_plugin_sdk.availability import Availability, AvailabilityError, GatewayClient
from maxitor_plugin_sdk.compat import CorePassport, PluginPassport, build_refusals
from maxitor_plugin_sdk.events.subscription_review import SubscriptionReview
from pydantic import TypeAdapter

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "packages/maxitor-panel"
SDK = ROOT / "packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk"
PAGES = ROOT / "docs/plugins"
REFERENCE = PAGES / "core-api.md"


def panel_names(source: str) -> set[str]:
    """Read declarations and re-exports, including public aliases such as resolveBound."""
    names = set(re.findall(r"^export (?:async )?(?:type|interface|class|function|const) (\w+)", source, re.M))
    for group in re.findall(r"^export (?:type )?\{([^}]+)\}", source, re.M):
        names.update(item.split()[-1] for item in group.split(",") if item.strip())
    return names


def test_panel_reference_covers_exports_and_messages() -> None:
    exports = json.loads((PANEL / "package.json").read_text(encoding="utf-8"))["exports"]
    reference = REFERENCE.read_text(encoding="utf-8")
    documented = set(re.findall(r"\b\w+\b", reference))
    for target in exports.values():
        if target.endswith(".ts"):
            missing = panel_names((PANEL / target).read_text(encoding="utf-8")) - documented
            assert not missing, (target, sorted(missing))
    protocol = (PANEL / exports["./protocol"]).read_text(encoding="utf-8")
    messages = set(re.findall(r'type: "(panel\.\w+)"', protocol))
    assert messages and messages <= set(re.findall(r"\bpanel\.\w+", reference))


def test_sdk_reference_covers_modules_and_entry_points() -> None:
    reference = REFERENCE.read_text(encoding="utf-8")
    documented = set(re.findall(r"\b\w+\b", reference))
    for module in SDK.glob("[a-z]*.py"):
        body = ast.parse(module.read_text(encoding="utf-8")).body
        names = {
            node.name
            for node in body
            if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) and not node.name.startswith("_")
        }
        missing = (names | {module.stem}) - documented
        assert not missing, (module.name, sorted(missing))


def test_plugin_routes_match_the_reference() -> None:
    reference = REFERENCE.read_text(encoding="utf-8")
    core = (ROOT / "packages/maxitor/maxitor-core/maxitor/core/server.py").read_text(encoding="utf-8")
    routes = re.findall(r'\("(get|post)", "(/api/v1/(?:(?:gateway|plugins/references)/[^"]+|presence/plugin-write|jwks|core/passport))"', core)
    assert routes
    for method, path in routes:
        assert f"`{method.upper()} {path}`" in reference, path
    template = (ROOT / "packages/maxitor-plugin-template/src/maxitor_notes/app.py").read_text(encoding="utf-8")
    callbacks = set(re.findall(r'adapter\.get\(f"\{prefix\}/(follow-[\w-]+)"', template))
    assert {"follow-contract", "follow-anchor"} <= callbacks
    for name in callbacks:
        assert f"`GET /p/{{owner}}/api/{{organization}}/{name}`" in reference, name


def test_reference_and_boundaries_are_reachable() -> None:
    index = (PAGES / "tutorial/index.md").read_text(encoding="utf-8")
    visit = (PAGES / "tutorial/12-presence-and-following.md").read_text(encoding="utf-8")
    checks = (PAGES / "tutorial/13-tests.md").read_text(encoding="utf-8")
    assert "useNotify()" in visit and "](../core-api.md#notifications)" in visit
    assert "`useNotify`" in checks
    for page in (REFERENCE, PAGES / "responsibilities.md"):
        assert f"](../{page.name})" in index
        for link in re.findall(r"\]\(([^) #]+)(?:#[^)]+)?\)", page.read_text(encoding="utf-8")):
            if "://" not in link:
                assert (page.parent / unquote(link)).exists(), (page, link)


def test_event_routes_and_private_reads_are_distinct() -> None:
    reference = REFERENCE.read_text()
    source = (ROOT / "packages/maxitor/maxitor-core/maxitor/core/server.py").read_text()
    routes = re.findall(r'\("(get|post)", "(/api/v1/[^"]*events/[^"]+)"', source)
    routes.extend(re.findall(r'adapter\.(post)\(\s*"(/api/v1/events/[^"]+)"', source))
    assert len(routes) >= 9
    for method, path in routes:
        assert f"`{method.upper()} {path}`" in reference
    for operation in ("enabled-plugins", "version-events"):
        assert f"`{operation}`" in reference
        assert not re.search(rf"/api/v1/[^\s`]*{operation}", reference)
    for page in ("plugins", "journal", "operations"):
        assert f"](../extensions/events/{page}.md" in reference


def test_documented_passport_formats_and_sdk_majors_match_admission() -> None:
    package = ROOT / "packages/maxitor"
    version = tomllib.loads((package / "pyproject.toml").read_text())["project"]["version"]
    document = yaml.safe_load((package / "maxitor-core/maxitor/core/maxitor-core.yaml").read_text())
    core = CorePassport.of(dict(document, version=version))
    formats = re.findall(
        r"^\| (?:\[(\d+)\]\([^)]+\)|(\d+)) \| (\d+(?: or \d+)*) \| (\d+(?: or \d+)*) \|",
        (PAGES / "compatibility.md").read_text(), re.M,
    )
    assert [int(link or plain) for link, plain, _, _ in formats] == list(core.reads["plugin-passport"])
    for link, plain, majors, navigation in formats:
        declaration = {"plugin-passport": int(link or plain)}
        assert majors == " or ".join(
            str(major) for major in core.plugin_sdk_majors
            if not build_refusals(core, PluginPassport("io.test.plugin", "1.0.0", f"=={version}", major, declaration))
        )
        assert navigation == " or ".join(map(str, core.reads["navigation"]))


def test_optional_subscription_author_verdicts() -> None:
    compatibility = (PAGES / "compatibility.md").read_text()
    section = compatibility.split("## Optional event subscriptions\n", 1)[1].split("\n## ", 1)[0]
    assert "review_subscriptions" in section and "events.receives" in section
    for verdict in get_args(get_type_hints(SubscriptionReview)["status"]):
        assert f"`{verdict}`" in section
    for page in (REFERENCE, PAGES / "compatibility.md", PAGES / "concept.md", PAGES / "responsibilities.md"):
        assert not re.search(
            r"optional provider (?:cannot supply a subscription|is invalid)|subscriptions still require a mandatory",
            page.read_text(),
            re.I,
        )


def test_documented_event_review_matches_the_queue_and_skip_contract() -> None:
    section = REFERENCE.read_text().split("### Review and recover an event subscription\n", 1)[1].split("\n## ", 1)[0]
    request, review, status, decision = re.findall(r"```json\n(.*?)\n```", section, re.S)
    proposed = PreviewParams.model_validate_json(request)
    excerpt = json.loads(review)
    for name, value in excerpt.items():
        field = PreviewResult.model_fields.get(name)
        assert field is not None, name
        TypeAdapter(field.annotation).validate_json(json.dumps(value), strict=True)
    assert proposed.operation == "disable" and excerpt["refusal"] == "pending_events" and excerpt["review"] == ""
    (effect,) = excerpt["event_effects"]
    assert proposed.passport_id == effect["writer"] and effect["affected"] == excerpt["pending_events"] == 3
    (before,) = effect["before"]
    (after,) = effect["after"]
    assert before["optional"] and before["status"] == "active" and before["matches"] == list(before["starts"])
    assert after["status"] == "inactive" and not after["starts"]
    current = StatusResult.model_validate_json(status)
    assert current.model_dump(mode="json", exclude_unset=True) == json.loads(status)
    (head,) = current.queues
    (saved,) = current.resolutions
    assert saved.organization == head.organization and saved.subscriber == effect["subscriber"] == head.subscriber
    assert head.writer != proposed.passport_id and head.depth == effect["affected"] + 1 and effect["in_flight"] == 0
    assert head.can_skip and head.attempts > 0 and not head.in_flight
    skip = SkipDeliveryParams.model_validate_json(decision)
    assert (skip.code, skip.subscriber, skip.position, skip.event_id) == (
        proposed.code,
        head.subscriber,
        head.position,
        head.event_id,
    )
    for boundary in ("organization administrator", "writable tab", "following_read_only", "stale_delivery", "fact_id"):
        assert boundary in section


def test_documented_discovery_uses_the_original_bearer_and_returns_typed_flags(monkeypatch) -> None:
    section = REFERENCE.read_text().split("### Discover a connection\n", 1)[-1].split("\n### ", 1)[0]
    examples = re.findall(r"```json\n(.*?)\n```", section, re.S)
    assert len(examples) == 2
    request, response = map(json.loads, examples)
    assert request == {"organization": "atlas", "provider_id": "io.github.bystrovmaxim.notes"}
    assert response == {"available": True, "attachments": {"item-dashboard": True}}
    monkeypatch.setenv("MAXITOR_GATEWAY_URL", "https://gateway.invalid")
    status = 200

    def respond(call: httpx.Request) -> httpx.Response:
        assert call.method == "POST" and str(call.url) == "https://gateway.invalid/api/v1/gateway/availability"
        assert json.loads(call.content) == request
        assert call.headers["authorization"] == "Bearer original" and "cookie" not in call.headers
        return httpx.Response(status, json=response)

    client = GatewayClient("atlas", "original", transport=httpx.MockTransport(respond))
    assert asyncio.run(client.availability(request["provider_id"])) == Availability(True, {"item-dashboard": True})
    for status in (401, 403, 404, 408, 429, 502):
        with pytest.raises(AvailabilityError) as error:
            asyncio.run(client.availability(request["provider_id"]))
        assert error.value.status == status and error.value.retryable == (status in {408, 429, 502})
        assert f"`{status}`" in section


def test_gateway_and_panel_instructions_keep_the_authorization_boundary() -> None:
    reference = REFERENCE.read_text()
    proxy = (ROOT / "packages/maxitor/maxitor-core/web/proxy.ts").read_text()
    decisions = re.search(r"const DECISIONS = new Set\(\[(.*?)\]\)", proxy, re.S)
    assert decisions
    private = set(re.findall(r'"/api/v1/gateway/([\w-]+)"', decisions[1]))
    assert private == {"pass", "exchange", "member-page", "panel-open"}
    for route in private:
        assert any("Private" in line and f"`POST /api/v1/gateway/{route}`" in line for line in reference.splitlines())
    assert "`GET /p/notes/api/atlas/lists/list_items`" in reference
    assert "`POST /api/v1/gateway/delegation/check`" in reference
    assert "usePageUnavailable()" in reference and "panel.pageUnavailable" in reference
    assert "unavailable({ item_id: item })" in reference
    assert "](responsibilities.md#connecting-two-plugins)" in reference
    assert "## Connecting two plugins" in (PAGES / "responsibilities.md").read_text()
    sdk = (SDK.parents[1] / "README.md").read_text()
    assert "](../../docs/plugins/core-api.md#discover-a-connection)" in sdk
    assert "GatewayClient" in sdk and "AvailabilityError" in sdk and "error.retryable" in sdk
