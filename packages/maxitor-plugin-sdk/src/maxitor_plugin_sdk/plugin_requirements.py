"""Shared passport and Python dependency checks for source projects and reviewed wheels."""

import tomllib
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from packaging.requirements import Requirement
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name

PASSPORT_FILE = "maxitor-plugin.yaml"
REFERENCE_SDK = ">=2.4,<3"


def dependency_problems(document: Mapping[str, Any], number: int) -> list[str]:
    """Check the identity and range of each edge after validating the format-specific shape."""
    problems = []
    seen = set()
    optional_names = set()
    for edge in document.get("dependencies", []):
        kind = "id" if "id" in edge else "extension"
        key = kind, edge[kind]
        if key in seen:
            problems.append(f"dependencies: duplicate {kind} {edge[kind]}")
        seen.add(key)
        if number in (6, 7) and kind == "id":
            if edge["id"] == document["id"] or edge.get("name") == document["name"]:
                problems.append(f"dependencies: {document['id']} cannot depend on itself")
            if edge.get("optional"):
                if edge["name"] in optional_names:
                    problems.append(f"dependencies: duplicate name {edge['name']}")
                optional_names.add(edge["name"])
        try:
            interval = SpecifierSet(edge["version"])
            if number >= 5 and interval.is_unsatisfiable():
                problems.append(f"dependencies: empty version range for {edge[kind]}")
        except InvalidSpecifier:
            problems.append(f"dependencies: invalid version range for {edge[kind]}")
    if number in (6, 7):
        problems.extend(_writer_problems(document))
    if number == 7 and "references" in document:
        references = document["references"]
        # JSON Schema treats 1.0 as an integer. The wire version requires an integer token.
        if not isinstance(references["version"], int):
            problems.append("references/version: expected the integer 1")
        problems.extend(
            f"references/uses/{index}/owner: {use['owner']} for {use['target']} must be a direct dependency"
            for index, use in enumerate(references.get("uses", ()))
            if use["owner"] == document["id"] or ("id", use["owner"]) not in seen
        )
    return problems


def _writer_problems(document: Mapping[str, Any]) -> list[str]:
    """A declared receiver can name the core or an explicit direct edge of either kind."""
    edges = {edge["id"] for edge in document.get("dependencies", ()) if "id" in edge}
    problems = []
    for rule in document.get("events", {}).get("receives", ()):
        writer = rule["from"]
        if writer == "core":
            continue
        if writer not in edges:
            problems.append(f"events: {writer} must be the core or a direct dependency")
    return problems


def check_separate_plugins(packages: frozenset[str], distributions: Iterable[tuple[str, str]]) -> None:
    """Only wheel metadata or an explicit pip locator identifies a Python distribution."""
    for identity, distribution in distributions:
        if canonicalize_name(distribution) in packages:
            raise ValueError(f"plugin dependency {identity} must be installed separately")


def applicable_packages(requirements: Sequence[str], passport: Mapping[str, Any]) -> frozenset[str]:
    """Intersect applicable requirements with the declared SDK major and keep plugins separate."""
    major = passport.get("sdk")
    packages = set()
    supported = (
        SpecifierSet(f">={major},<{major + 1}")
        if isinstance(major, int) and not isinstance(major, bool)
        else SpecifierSet()
    )
    specs = SpecifierSet()
    try:
        for raw in requirements:
            requirement = Requirement(raw)
            if requirement.marker and not requirement.marker.evaluate():
                continue
            name = canonicalize_name(requirement.name)
            packages.add(name)
            if name == "maxitor-plugin-sdk":
                specs &= requirement.specifier
    except (TypeError, ValueError):
        raise ValueError("invalid SDK requirement in package metadata") from None
    if "maxitor-plugin-sdk" not in packages or (specs & supported).is_unsatisfiable():
        raise ValueError(f"package SDK requirement does not admit SDK {major}")
    if "references" in passport and (
        not (specs & "<2.4").is_unsatisfiable() or not (specs & ">=3").is_unsatisfiable()
    ):
        raise ValueError(f"references require a package SDK range within maxitor-plugin-sdk{REFERENCE_SDK}")
    # Legacy wheel readers perform the full schema check after reading the package metadata.
    declared = (
        (edge["id"], edge["source"]["pip"])
        for edge in passport.get("dependencies", ())
        if isinstance(edge, Mapping)
        and "id" in edge
        and isinstance(edge.get("source"), Mapping)
        and isinstance(edge["source"].get("pip"), str)
    )
    names = frozenset(packages)
    check_separate_plugins(names, declared)
    return names


def project_problems(
    root: Path, passport: Mapping[str, Any], plugin_distributions: Iterable[tuple[str, str]]
) -> list[str]:
    """Check the source metadata before any package can be acquired."""
    problems = []
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    if project["version"] != passport["version"]:
        problems.append(
            f"{PASSPORT_FILE}: version {passport['version']} differs from pyproject.toml's {project['version']}"
        )
    if passport["passport"] in (6, 7):
        try:
            packages = applicable_packages(project.get("dependencies", []), passport)
            check_separate_plugins(packages, plugin_distributions)
        except ValueError as error:
            problems.append(f"pyproject.toml: {error}")
    return problems
