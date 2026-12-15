# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/extensions/catalog.py
"""Review requested connections against the catalog shipped by the selected core."""

from typing import Any, cast

from jsonschema import Draft202012Validator

from maxitor_plugin_sdk.compat import within
from maxitor_plugin_sdk.core_target import CATALOG, CoreTarget
from maxitor_plugin_sdk.extensions.files import read_yaml
from maxitor_plugin_sdk.extensions.passport import DOCUMENT, Passport

_NAME = DOCUMENT["$defs"]["name"]
_CONTRACT = {
    "type": "object",
    "additionalProperties": False,
    "required": ["purpose", "consumers", "capacity", "rights"],
    "properties": {
        "purpose": {"type": "string", "pattern": r"\S"},
        "consumers": {
            "type": "array",
            "minItems": 1,
            "uniqueItems": True,
            "items": DOCUMENT["properties"]["id"],
        },
        "capacity": {"type": "integer", "minimum": 1},
        "rights": {"type": "array", "uniqueItems": True, "items": _NAME},
    },
}
_VALIDATOR = Draft202012Validator(
    {
        "type": "object",
        "additionalProperties": False,
        "required": ["format", "sockets"],
        "properties": {
            "format": {"type": "integer", "const": 1},
            "sockets": {"type": "object", "propertyNames": _NAME, "additionalProperties": _CONTRACT},
        },
    }
)


def read_catalog(target: CoreTarget) -> dict[str, dict[str, Any]]:
    """Validate every contract, including those this particular extension never requests."""
    if target.catalog is None:
        raise ValueError(f"maxitor {target.passport.version} has no {CATALOG}")
    data = read_yaml(target.catalog, CATALOG)
    error = next(_VALIDATOR.iter_errors(data), None)
    if error:
        raise ValueError(f"invalid {CATALOG} for maxitor {target.passport.version} ({error.validator})")
    return cast(dict[str, dict[str, Any]], data["sockets"])


def check_requests(passport: Passport, target: CoreTarget) -> None:
    """The core decides eligibility even when a connection asks for no additional rights."""
    version = target.passport.version
    sockets = read_catalog(target)
    if not within(version, passport.core):
        raise ValueError(f"{passport.id} requires maxitor {passport.core}, found {version}")
    for name, rights in passport.sockets.items():
        if name not in sockets:
            raise ValueError(f"{passport.id} requires socket {name}, missing from maxitor {version}")
        contract = sockets[name]
        if passport.id not in contract["consumers"]:
            raise ValueError(f"{passport.id} is not a permitted consumer of {name} on maxitor {version}")
        for right in rights:
            if right not in contract["rights"]:
                raise ValueError(f"{passport.id} requires {name}.{right}, unavailable on maxitor {version}")
