"""Protected reference declarations from a single immutable release."""

from dataclasses import dataclass

from maxitor_plugin_sdk.references.reference_use import ReferenceUse


@dataclass(frozen=True)
class ReferenceDeclarations:
    """The absent section has no contract version and grants no capabilities."""

    version: int | None = None
    targets: tuple[str, ...] = ()
    uses: tuple[ReferenceUse, ...] = ()
