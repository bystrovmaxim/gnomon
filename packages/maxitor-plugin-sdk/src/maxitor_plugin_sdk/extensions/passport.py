# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/extensions/passport.py
"""The public extension passport and the cross-field rules a schema cannot express."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from jsonschema import Draft202012Validator
from packaging.specifiers import InvalidSpecifier, SpecifierSet

from maxitor_plugin_sdk.extensions.files import check_path, read_yaml

FILENAME = "maxitor-extension.yaml"
SCHEMA = Path(__file__).parents[1] / "schemas" / "extension-passport-1.schema.json"
DOCUMENT = json.loads(SCHEMA.read_bytes())
_VALIDATOR = Draft202012Validator(DOCUMENT)


@dataclass(frozen=True)
class Passport:
    """An empty tuple requests the connection. An absent key requests nothing."""

    id: str
    version: str
    core: str
    migrations: str
    settings: dict[str, bool]
    sockets: dict[str, tuple[str, ...]]


def read_passport(raw: bytes) -> Passport:
    """Validate before exposing names to the operator. Never interpolate rejected setting values."""
    data = cast(dict[str, Any], read_yaml(raw, FILENAME))
    error = next(_VALIDATOR.iter_errors(data), None)
    if error:
        missing = set(DOCUMENT["required"]) - data.keys()
        if missing:
            raise ValueError(f"{FILENAME}: missing {', '.join(sorted(missing))}")
        field = error.path[0] if error.path else "passport"
        raise ValueError(f"{FILENAME}: invalid {field} ({error.validator})")
    try:
        if not SpecifierSet(data["core"]):
            raise InvalidSpecifier
    except InvalidSpecifier:
        raise ValueError(f"{FILENAME}: invalid core range") from None
    migrations = data["database"]["migrations"]
    try:
        check_path(migrations)
    except ValueError:
        raise ValueError(f"{FILENAME}: unsafe migrations path") from None
    settings = {setting["name"]: setting["secret"] for setting in data["settings"]}
    if len(settings) != len(data["settings"]):
        raise ValueError(f"{FILENAME}: duplicate settings name")
    sockets = {name: tuple(rights) for name, rights in data["sockets"].items()}
    return Passport(data["id"], data["version"], data["core"], migrations.removesuffix("/"), settings, sockets)
