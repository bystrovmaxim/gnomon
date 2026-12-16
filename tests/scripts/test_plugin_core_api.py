"""Keep the plugin reference in step with the panel, the Python SDK and the tutorial."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from urllib.parse import unquote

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
    routes = re.findall(r'\("(get|post)", "(/api/v1/(?:gateway/[^"]+|presence/plugin-write|jwks|core/passport))"', core)
    assert routes
    for method, path in routes:
        if path != "/api/v1/gateway/pass":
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
