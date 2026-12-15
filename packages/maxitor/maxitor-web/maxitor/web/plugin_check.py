# packages/maxitor/maxitor-web/maxitor/web/plugin_check.py
"""Check a plugin project against a specific installed or local core build without running either package."""

from __future__ import annotations

import argparse
import ast
import sys
from collections.abc import Sequence
from pathlib import Path

from jsonschema import Draft202012Validator
from maxitor_plugin_sdk.checks import read_plugin
from maxitor_plugin_sdk.compat import PluginPassport, decide
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.extensions.passport import DOCUMENT
from maxitor_plugin_sdk.extensions.release import Release as ExtensionRelease


def domain_problems(package: Path) -> list[str]:
    """
    Every domain class of the plugin that declares no ``events``.

    A domain is a class whose base is named ``BaseDomain``; its body must assign ``events``, an empty tuple
    included, so the plugin writes only typed events.
    """
    problems: list[str] = []
    for source in sorted(package.rglob("*.py")):
        try:
            tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        except SyntaxError as error:
            problems.append(f"{source.relative_to(package.parent)}: not Python ({error.msg})")
            continue
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ClassDef)
                and any(_named(base) == "BaseDomain" for base in node.bases)
                and not _declares_events(node)
            ):
                problems.append(f"{source.relative_to(package.parent)}: the domain {node.name} declares no events")
    return problems


def _named(base: ast.expr) -> str:
    """The name a base class is written with: ``BaseDomain`` or ``x.BaseDomain``."""
    if isinstance(base, ast.Name):
        return base.id
    if isinstance(base, ast.Attribute):
        return base.attr
    return ""


def _declares_events(cls: ast.ClassDef) -> bool:
    for statement in cls.body:
        targets = (
            statement.targets
            if isinstance(statement, ast.Assign)
            else [statement.target]
            if isinstance(statement, ast.AnnAssign)
            else []
        )
        if any(isinstance(t, ast.Name) and t.id == "events" for t in targets):
            return True
    return False


def _releases(items: Sequence[str]) -> list[ExtensionRelease]:
    """Simulate only the releases the author supplies on this invocation."""
    fields = DOCUMENT["properties"]
    keys = Draft202012Validator(fields["id"])
    versions = Draft202012Validator(fields["version"])
    found = {}
    for item in items:
        key, _, value = item.partition("=")
        if not keys.is_valid(key) or not versions.is_valid(value):
            raise LookupError("expected --extension id=x.y.z with a valid extension identifier")
        if key in found:
            raise LookupError(f"duplicate --extension {key}")
        found[key] = ExtensionRelease(key, value)
    return list(found.values())


def check(
    path: Path, core_version: str, *, core_wheel: Path | None = None, extensions: Sequence[str] = ()
) -> list[str]:
    """Read formats, SDK major and version from the same build, including older wheels without catalogs."""
    core = select_core(core_version, core_wheel).passport
    releases = _releases(extensions)
    passport, problems = read_plugin(path)
    for package in sorted(p.parent for p in (path / "src").glob("*/maxitor-plugin.yaml")):
        problems += domain_problems(package)
    if passport is not None:
        refusals = decide(core, [PluginPassport.of(passport)], extensions=releases)
        problems.extend(f"{refusal.kind}: {refusal.message}" for refusal in refusals)
    return problems


def main(argv: Sequence[str]) -> int:
    """Exit 2 for incorrect usage and 1 for an unreadable build or incompatible plugin."""
    parser = argparse.ArgumentParser(
        prog="maxitor plugin check", description="Check a plugin against a specific Maxitor build offline."
    )
    parser.add_argument("path", type=Path, help="the plugin folder containing pyproject.toml")
    parser.add_argument("--core", required=True, help="version of the target Maxitor distribution")
    parser.add_argument("--core-wheel", type=Path, help="local Maxitor wheel, required for a different version")
    parser.add_argument(
        "--extension",
        action="append",
        default=[],
        metavar="ID=VERSION",
        help="simulate an activated extension, once per identifier",
    )
    args = parser.parse_args(list(argv))
    try:
        problems = check(args.path, args.core, core_wheel=args.core_wheel, extensions=args.extension)
    except LookupError as error:
        print(f"maxitor plugin check: {error}", file=sys.stderr)
        return 2
    except ValueError as error:
        print(f"maxitor plugin check: {error}", file=sys.stderr)
        return 1
    for problem in problems:
        print(problem)
    if not problems:
        print(f"the plugin fits maxitor {args.core}")
    return 1 if problems else 0
