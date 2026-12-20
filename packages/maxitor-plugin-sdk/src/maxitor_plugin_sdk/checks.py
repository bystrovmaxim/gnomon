# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/checks.py
"""
What Maxitor checks in one plugin before installing it, as far as the plugin's own files show it: each file
against its schema, and the rules across fields a schema cannot express.

Whether a plugin fits a core and the other plugins is ``compat``'s; a check that needs Maxitor itself — the tree
of Maxitor's own nodes, the database catalog — stays with the installer.

Run from a plugin's folder::

    python -m maxitor_plugin_sdk.checks .
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterable, Iterator, Mapping
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from maxitor_plugin_sdk.extensions.files import read_yaml
from maxitor_plugin_sdk.frontend import frontend_problems
from maxitor_plugin_sdk.history import HISTORY_FOLDER
from maxitor_plugin_sdk.plugin_requirements import PASSPORT_FILE, dependency_problems, project_problems
from maxitor_plugin_sdk.plugin_schema import PluginSchemaError, read_plugin_schema, with_references
from maxitor_plugin_sdk.roles import NODE_ROLES

SCHEMAS = Path(__file__).parent / "schemas"
PASSPORT_FORMATS = (3, 4, 5, 6, 7)
# A plugin's YAML is read before anything is installed; a larger file is refused unread.
MAX_YAML_BYTES = 64 * 1024
PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]*)\}")
# Navigation format 1 declared a page's controls; format 2 leaves them to the page (spec 078, FR-016).
NAVIGATION_FORMAT_1 = "navigation format 1 is not read; write format 4, without controls, history or room"
# Navigation format 2 carried a page's history and a room's shared parameters; format 3 is the tree only (spec 082).
NAVIGATION_FORMAT_2 = "navigation format 2 is not read; write format 4 with tree nodes only"
# Format 4 gives a node the way it opens (spec 085); a format this code does not know is refused by name.
NAVIGATION_FORMAT_UNKNOWN = "navigation format {version} is not read; write format 4, the tree with the way each node opens"
#: The navigation formats the core reads: format 3's nodes all expand, format 4's say how they open.
NAVIGATION_FORMATS = (3, 4)
#: What a node of format 3 may no longer declare: the page gives it, or nothing does.
RETIRED_NODE_GUIDANCE = {
    "controls": "declare controls on the page",
    "history": "declare history on the page",
    "room": "remove room from navigation.yaml; the organization header handles following",
}
# Passport format 2 carried a built site; format 3 carries the frontend's sources, and the core builds them (spec 080).
PASSPORT_FORMAT_2 = "passport format 2 is not read; write format 3, the frontend as sources (frontend.source)"
FRONTEND_BUILD = "frontend.build is not a field of format 3; name the frontend's sources in frontend.source"
#: Where a plugin's frontend lives in its own folder; the wheel carries it where the passport's frontend.source says.
WEB_FOLDER = "web"
#: The files a frontend's sources must hold for the core to build them strictly by the lock.
FRONTEND_FILES = ("package.json", "package-lock.json")


def check_plugin(root: Path) -> list[str]:
    """Return every problem found in the plugin whose ``pyproject.toml`` lies in ``root``; empty when there is none."""
    return read_plugin(root)[1]


def read_plugin(
    root: Path, *, plugin_distributions: Iterable[tuple[str, str]] = ()
) -> tuple[dict[str, Any] | None, list[str]]:
    """
    The plugin's passport and every problem of its files.

    The passport is answered when it keeps its schema, so a caller can still name the plugin; the problems list
    every file's.
    """
    problems: list[str] = []
    package = _package_folder(root, problems)
    if package is None:
        return None, problems
    passport = _read(package / PASSPORT_FILE, "plugin-passport", problems)
    if passport is None:
        return None, problems
    problems.extend(project_problems(root, passport, plugin_distributions))
    problems.extend(_source_problems(root))
    problems.extend(frontend_problems(root))
    problems.extend(passport_role_problems(passport))
    navigation = _read(package.parent / passport["frontend"]["navigation"], "navigation", problems)
    if navigation is not None:
        problems.extend(navigation_problems(navigation, passport))
        problems.extend(source_problems(navigation, action_names(package)))
    schema_file = passport.get("database", {}).get("schema")
    if schema_file is not None:
        problems.extend(_schema_problems(package.parent / schema_file, passport.get("references")))
    keys_file = passport.get("database", {}).get("foreign_keys")
    if keys_file is not None:
        keys = _read(package.parent / keys_file, "foreign-keys-1", problems)
        if keys is not None:
            problems.extend(foreign_key_problems(keys, own_schema=passport["name"]))
    result = {**passport, "formats": _formats(passport, navigation, keys_file, schema_file)}
    if passport["passport"] in (6, 7) and navigation is not None and not problems:
        result["attachment_owners"] = sorted(_foreign_owners(navigation, passport["name"]))
    return result, problems


def retired_node(navigation: Mapping[str, Any]) -> str | None:
    """
    Why a file of format 3 or 4 is refused for a node that still declares what a page gives — its history, its
    controls — or the retired room field; the node is named. ``None`` when no node does.
    """
    nodes = navigation.get("nodes")
    for node, _scope in _walk(nodes if isinstance(nodes, list) else []):
        for key, guidance in RETIRED_NODE_GUIDANCE.items():
            if isinstance(node, Mapping) and key in node:
                return f"{node.get('id')!r} declares {key}; {guidance}"
    return None


def _schema_problems(path: Path, references: Mapping[str, Any] | None) -> list[str]:
    """Every fault of the plugin's schema.yaml: Maxitor builds its tables only from a file that keeps every rule."""
    if not path.is_file():
        return [f"{path.name}: the file the passport's database.schema names is missing"]
    try:
        with_references(read_plugin_schema(path), references)
    except PluginSchemaError as error:
        return [f"{path.name}: {problem}" for problem in error.problems]
    return []


def _formats(
    passport: Mapping[str, Any], navigation: Mapping[str, Any] | None, keys_file: object, schema_file: object
) -> dict[str, int]:
    """
    The format of each of the plugin's files Maxitor reads.

    The passport, navigation.yaml and schema.yaml name their format; foreign-keys.yaml names none and is read by the
    one schema there is, format 1.
    """
    formats = {"plugin-passport": int(passport["passport"])}
    if schema_file is not None:
        formats["plugin-schema"] = 1
    if navigation is not None:
        formats["navigation"] = int(navigation["navigation"])
    if keys_file is not None:
        formats["foreign-keys"] = 1
    return formats


def find_cycle(dependencies: Mapping[str, Iterable[str]]) -> list[str] | None:
    """
    Return one dependency cycle as a closed path ``[a, b, a]``, or ``None`` when the graph has none.

    ``dependencies`` maps a plugin id to the ids it depends on; an id that is only depended on needs no entry.
    """
    edges = {plugin: sorted(set(needed)) for plugin, needed in dependencies.items()}
    state: dict[str, str] = {}
    path: list[str] = []

    def visit(plugin: str) -> list[str] | None:
        state[plugin] = "open"
        path.append(plugin)
        for needed in edges.get(plugin, []):
            if state.get(needed) == "open":
                return [*path[path.index(needed) :], needed]
            if needed not in state:
                cycle = visit(needed)
                if cycle is not None:
                    return cycle
        path.pop()
        state[plugin] = "done"
        return None

    for plugin in sorted(edges):
        if plugin not in state:
            cycle = visit(plugin)
            if cycle is not None:
                return cycle
    return None


def passport_role_problems(passport: Mapping[str, Any]) -> list[str]:
    """A plugin declares no roles: it works with the core's roles member, administrator and service as they are."""
    if "roles" in passport:
        return ["passport: a plugin declares no roles of its own; its actions check the core's member, administrator or service"]
    return []


def node_role_problems(navigation: Mapping[str, Any]) -> list[str]:
    """A node asks only for the core's member or administrator: a plugin has no roles of its own."""
    return [
        f"navigation: {node['id']!r} asks for the role {role!r}; a node asks for member or administrator"
        for node, _scope in _walk(navigation["nodes"])
        for role in node.get("roles", [])
        if role not in NODE_ROLES
    ]


def opens_problems(navigation: Mapping[str, Any]) -> list[str]:
    """
    Every node of format 4 says how it opens, and only a node with children does: ``opens`` has no default, and a
    node without children has nothing to open. Each refusal names the node.
    """
    # Format 3 has no field to say it: every node of it expands, so nothing of it is asked (spec 085).
    if navigation.get("navigation") != 4:
        return []
    problems: list[str] = []
    for node, _scope in _walk(navigation["nodes"]):
        children = node.get("children") or []
        if children and "opens" not in node:
            problems.append(
                f"navigation: {node['id']!r} has children and no opens; write opens: expand or enter"
            )
        if not children and "opens" in node:
            problems.append(
                f"navigation: {node['id']!r} has no children and says opens; write it only on a node with children"
            )
    return problems


def navigation_problems(navigation: Mapping[str, Any], passport: Mapping[str, Any] | None = None) -> list[str]:
    """Rules of ``navigation.yaml`` across nodes, which a schema cannot express."""
    problems: list[str] = []
    seen_ids: set[str] = set()
    seen_pages: dict[str, str] = {}
    problems.extend(node_role_problems(navigation))
    problems.extend(opens_problems(navigation))
    for node, scope in _walk(navigation["nodes"]):
        node_id = node["id"]
        if node_id in seen_ids:
            problems.append(f"navigation: the id {node_id!r} is used twice")
        seen_ids.add(node_id)
        each = node.get("each")
        if each is not None and scope is not None and each["key"] in scope:
            problems.append(
                f"navigation: {node_id!r} defines {each['key']!r}, which a list node above it already defines"
            )
        # A list node's own page belongs to one instance, so it already sees the key that instance adds.
        page_scope = scope if each is None or scope is None else scope | {each["key"]}
        page = node.get("page")
        if page is not None:
            # Parameter names do not matter for telling two addresses apart: /items/{a} and /items/{b} are one address.
            shape = PLACEHOLDER.sub("{}", page)
            if shape in seen_pages:
                problems.append(f"navigation: {node_id!r} and {seen_pages[shape]!r} open the same page {page!r}")
            seen_pages[shape] = node_id
            if page_scope is not None:
                for name in PLACEHOLDER.findall(page):
                    if name not in page_scope:
                        problems.append(
                            f"navigation: {node_id!r} uses {{{name}}}, which neither it nor a list node above it defines"
                        )
    if not problems and passport is not None and passport.get("passport") in (6, 7):
        problems.extend(_attachment_problems(navigation, passport))
    return problems


def _foreign_owners(navigation: Mapping[str, Any], owner: str) -> set[str]:
    return {node["attach"].partition(":")[0] for node in navigation["nodes"]} - {owner, "core", "root"}


def _attachment_problems(navigation: Mapping[str, Any], passport: Mapping[str, Any]) -> list[str]:
    """Follow both nested and separately attached local children, even below a missing provider."""
    owner = passport["name"]
    edges = [edge for edge in passport.get("dependencies", ()) if "id" in edge]
    optional = {edge["name"] for edge in edges if edge.get("optional")}
    nodes = {node["id"]: node for node, _ in _walk(navigation["nodes"])}
    parents = {child["id"]: key for key, node in nodes.items() for child in node.get("children", ())}
    foreign = _foreign_owners(navigation, owner) - optional
    for node in navigation["nodes"]:
        prefix, _, parent = node["attach"].partition(":")
        if prefix == owner:
            if parent not in nodes:
                return [f"navigation: {node['id']!r} refers to missing local parent {parent!r}"]
            parents[node["id"]] = parent
        elif prefix == "root" and parent:
            return [f"navigation: invalid parent {node['attach']!r}"]
    # A required edge has no short name until a release is selected. Never infer it from its ID.
    if len(foreign) > sum(not edge.get("optional") for edge in edges):
        return [f"navigation: undeclared dependency in {', '.join(sorted(foreign))}"]
    return _local_scope_problems(nodes, parents)


def _local_scope_problems(nodes: Mapping[str, Mapping[str, Any]], parents: Mapping[str, str]) -> list[str]:
    """Foreign scopes can supply missing keys but cannot repair local duplicates or cycles."""
    order = TopologicalSorter({key: [parents[key]] if key in parents else [] for key in sorted(nodes)})
    try:
        ordered = list(order.static_order())
    except CycleError as error:
        return [f"navigation: local cycle {' → '.join(error.args[1])}"]
    scopes: dict[str, tuple[frozenset[str], bool]] = {}
    for key in ordered:
        node = nodes[key]
        if key in parents:
            keys, external = scopes[parents[key]]
        else:
            keys, external = frozenset(), node["attach"] != "root"
        if "each" in node:
            field = node["each"]["key"]
            if field in keys:
                return [f"navigation: {key!r} repeats local list key {field!r}"]
            keys = keys | {field}
        if not external:
            for field in PLACEHOLDER.findall(node.get("page", "")):
                if field not in keys:
                    return [f"navigation: {key!r} uses undefined key {field!r}"]
        scopes[key] = keys, external
    return []


def named_actions(navigation: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Every reading action the navigation names, with the node that names it: the sources of its list nodes."""
    return [(node["id"], node["each"]["source"]) for node, _scope in _walk(navigation["nodes"]) if node.get("each") is not None]


def source_problems(navigation: Mapping[str, Any], actions: Iterable[str]) -> list[str]:
    """
    Every list node of the navigation names an action of the plugin.

    ``actions`` are the names the plugin's folders ``actions/`` and ``history/`` hold, one action per file
    ``<name>_action.py``; Maxitor calls a source at ``/p/<plugin>/api/<organization>/lists/<name>``.
    """
    known = set(actions)
    return [
        f"navigation: {node_id!r} reads {source!r}, which is no action of the plugin (actions/{source}_action.py)"
        for node_id, source in named_actions(navigation)
        if source not in known
    ]


def action_names(package: Path) -> set[str]:
    """The actions a plugin's package holds: ``actions/<name>_action.py`` and ``history/<name>_action.py``."""
    return {
        path.name.removesuffix("_action.py")
        for folder in ("actions", HISTORY_FOLDER)
        for path in (package / folder).glob("*_action.py")
    }


def foreign_key_problems(keys: Mapping[str, Any], own_schema: str) -> list[str]:
    """Rules of ``foreign-keys.yaml`` across fields, which a schema cannot express."""
    problems: list[str] = []
    for number, key in enumerate(keys["foreign_keys"], start=1):
        if key["to"]["schema"] == own_schema:
            problems.append(f"foreign key {number}: a key inside the plugin's own schema belongs to its schema.yaml")
        if len(key["from"]["columns"]) != len(key["to"]["columns"]):
            problems.append(
                f"foreign key {number}: {len(key['from']['columns'])} columns refer to {len(key['to']['columns'])}"
            )
    return problems


def _walk(
    nodes: Iterable[Mapping[str, Any]], scope: frozenset[str] | None = None
) -> Iterator[tuple[Mapping[str, Any], frozenset[str] | None]]:
    """
    Every node with the parameters in scope at its place.

    A node attached to the root starts with an empty scope. A node attached to a node of Maxitor or of a
    dependency starts with a scope only the installer knows; its parameters are not checked here (``None``).
    """
    for node in nodes:
        start = scope
        if "attach" in node:
            start = frozenset() if node["attach"] == "root" else None
        yield node, start
        each = node.get("each")
        inner = start if each is None or start is None else start | {each["key"]}
        yield from _walk(node.get("children", []), inner)


def _package_folder(root: Path, problems: list[str]) -> Path | None:
    """The folder of the Python package holding the passport: ``src/<package>/maxitor-plugin.yaml``."""
    found = sorted(path.parent for path in (root / "src").glob(f"*/{PASSPORT_FILE}"))
    if len(found) != 1:
        problems.append(f"expected one src/<package>/{PASSPORT_FILE}, found {len(found)}")
        return None
    return found[0]


def _read(path: Path, schema: str, problems: list[str]) -> dict[str, Any] | None:
    """Read a YAML file safely and check it against its schema; ``None`` and the reasons in ``problems`` if it fails."""
    name = path.name
    if not path.is_file():
        problems.append(f"{name}: no such file")
        return None
    if path.stat().st_size > MAX_YAML_BYTES:
        problems.append(f"{name}: larger than {MAX_YAML_BYTES} bytes")
        return None
    try:
        if schema == "plugin-passport":
            document = read_yaml(path.read_bytes(), name)
        else:
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except ValueError as error:
        problems.append(str(error))
        return None
    except yaml.YAMLError as unreadable:
        problems.append(f"{name}: not YAML ({unreadable.__class__.__name__})")
        return None
    return _validate(name,schema,document,problems)


def _validate(name: str, schema: str, document: Any, problems: list[str]) -> dict[str, Any] | None:
    """Dispatch each parsed document by its own declared format."""
    if schema == "plugin-passport":
        issues = passport_problems(document)
        problems.extend(f"{name}: {issue}" for issue in issues)
        return None if issues or not isinstance(document, dict) else document
    refusal = _format_refusal(schema, document)
    if refusal:
        problems.append(f"{name}: {refusal}")
        return None
    if schema == "navigation":
        chosen = _navigation_schema(document)
        if chosen is None:
            problems.append(f"{name}: {NAVIGATION_FORMAT_UNKNOWN.format(version=_document_format(document))}")
            return None
        schema = chosen
    validator = Draft202012Validator(json.loads((SCHEMAS / f"{schema}.schema.json").read_text(encoding="utf-8")))
    errors = sorted(validator.iter_errors(document), key=lambda error: list(error.absolute_path))
    for error in errors:
        where = "/".join(str(part) for part in error.absolute_path) or "(top)"
        problems.append(f"{name}: {where}: {error.message}")
    return None if errors or not isinstance(document, dict) else document


def _navigation_schema(document: object) -> str | None:
    """The schema of the navigation format the document names, 3 or 4; ``None`` for a format not read."""
    version = document.get("navigation") if isinstance(document, Mapping) else None
    return f"navigation-{version}" if version in NAVIGATION_FORMATS else None


def _document_format(document: Mapping[str, Any]) -> object:
    """The format a file names, for a refusal that has to say it: ``navigation`` or ``passport``."""
    return document.get("navigation", document.get("passport"))


def _format_refusal(schema: str, document: object) -> str | None:
    """A file of a format no longer read, refused by name before its schema is applied; ``None`` otherwise."""
    if not isinstance(document, dict):
        return None
    if schema == "navigation" or schema.startswith("navigation-"):
        return _navigation_refusal(document)
    return None


def _navigation_refusal(document: Mapping[str, Any]) -> str | None:
    """Navigation of format 1 or 2, or a node still declaring what its page gives."""
    if document.get("navigation") == 1:
        return NAVIGATION_FORMAT_1
    if document.get("navigation") == 2:
        return NAVIGATION_FORMAT_2
    return retired_node(document)


def passport_problems(document: object) -> list[str]:
    """Validate a project and a wheel with the same closed schema and cross-edge checks."""
    if not isinstance(document, dict):
        return ["expected a plugin passport"]
    refusal = _passport_refusal(document)
    if refusal:
        return [refusal]
    number = document.get("passport")
    if isinstance(number, bool) or not isinstance(number, int) or number not in PASSPORT_FORMATS:
        return [f"passport format {number} is not read, expected 3, 4, 5, 6 or 7"]
    schema = json.loads((SCHEMAS / f"plugin-passport-{number}.schema.json").read_bytes())
    problems = []
    for error in Draft202012Validator(schema).iter_errors(document):
        where = "/".join(str(part) for part in error.absolute_path) or "(top)"
        problems.append(f"{where}: {error.message}")
    if problems or number == 3:
        return problems
    return dependency_problems(document, number)


def _passport_refusal(document: Mapping[str, Any]) -> str | None:
    """Retired formats and a built frontend have actionable diagnostics."""
    if document.get("passport") == 1:
        return "passport format 1 carries migrations, declare tables in schema.yaml"
    if document.get("passport") == 2:
        return PASSPORT_FORMAT_2
    frontend = document.get("frontend")
    return FRONTEND_BUILD if isinstance(frontend, Mapping) and "build" in frontend else None


def _source_problems(root: Path) -> list[str]:
    """The frontend's sources the core builds: its folder ``web/`` with the package and the lock it is built by."""
    web = root / WEB_FOLDER
    if not web.is_dir():
        return []
    return [
        f"{WEB_FOLDER}/{name}: missing; the core builds the frontend strictly by it"
        for name in FRONTEND_FILES
        if not (web / name).is_file()
    ]


def main(argv: list[str] | None = None) -> int:
    """Check the plugin in the folder given (the current one by default); print each problem; 0 when there is none."""
    arguments = sys.argv[1:] if argv is None else argv
    problems = check_plugin(Path(arguments[0] if arguments else "."))
    for problem in problems:
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
