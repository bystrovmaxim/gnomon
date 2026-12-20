"""Read the reviewed declarations and compare direct peers without importing a plugin."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Literal

from maxitor_plugin_sdk.checks import passport_problems
from maxitor_plugin_sdk.references.reference_declarations import ReferenceDeclarations
from maxitor_plugin_sdk.references.reference_use import ReferenceUse

if TYPE_CHECKING:
    from maxitor_plugin_sdk.compat import PluginPassport


def reference_declarations(document: Mapping[str, Any]) -> ReferenceDeclarations:
    """Freeze a raw passport or the passport with file metadata returned by read_plugin."""
    if "references" not in document:
        return ReferenceDeclarations()
    passport = {key: value for key, value in document.items() if key not in ("formats", "attachment_owners")}
    problems = passport_problems(passport)
    if problems:
        raise ValueError(problems[0])
    section = passport["references"]
    return ReferenceDeclarations(
        section["version"],
        tuple(section.get("targets", ())),
        tuple(ReferenceUse(**use) for use in section.get("uses", ())),
    )


def target_compatible(consumer: ReferenceDeclarations, use: ReferenceUse, owner: ReferenceDeclarations) -> bool:
    """Compare the two declared capabilities on an already identified connection."""
    return (
        consumer.version == owner.version == 1
        and use in consumer.uses
        and use.target in owner.targets
    )


def reference_status(
    consumer: PluginPassport, use: ReferenceUse, owner: PluginPassport | None
) -> Literal["undeclared", "missing", "incompatible", "compatible"]:
    """Check one use against a reviewed owner release. Compatibility grants no user access."""
    if use not in consumer.references.uses or use.owner == consumer.id:
        return "undeclared"
    edges = [edge for edge in consumer.dependencies if edge.id == use.owner]
    if len(edges) != 1:
        return "undeclared"
    if owner is None:
        return "missing"
    if not edges[0].matches(owner) or not target_compatible(consumer.references, use, owner.references):
        return "incompatible"
    return "compatible"
