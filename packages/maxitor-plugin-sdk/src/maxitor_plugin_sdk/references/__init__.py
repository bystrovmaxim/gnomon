"""Public contracts for protected references between independently installed plugins."""

from maxitor_plugin_sdk.plugin_requirements import REFERENCE_SDK
from maxitor_plugin_sdk.references.declarations import reference_declarations, reference_status, target_compatible
from maxitor_plugin_sdk.references.reference_declarations import ReferenceDeclarations
from maxitor_plugin_sdk.references.reference_use import ReferenceUse

__all__ = [
    "REFERENCE_SDK",
    "ReferenceDeclarations",
    "ReferenceUse",
    "reference_declarations",
    "reference_status",
    "target_compatible",
]
