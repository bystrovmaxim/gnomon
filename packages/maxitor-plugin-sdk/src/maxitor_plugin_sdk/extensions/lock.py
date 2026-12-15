# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/extensions/lock.py
"""Public selection document shared by setup, startup and plugin admission."""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from packaging.utils import parse_wheel_filename
from packaging.version import Version


@lru_cache
def _validator(name: str) -> Draft202012Validator:
    path = Path(__file__).parents[1] / "schemas" / f"{name}-1.schema.json"
    return Draft202012Validator(json.loads(path.read_bytes()))


def validate(data: dict[str, Any], name: str) -> None:
    """Report field names only. Validation errors may otherwise include private inputs."""
    error = next(_validator(name).iter_errors(data), None)
    if error:
        field = error.path[0] if error.path else "document"
        raise ValueError(f"{name}: invalid {field} ({error.validator})")


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    data = dict(pairs)
    if len(pairs) != len(data):
        raise ValueError("duplicate field")
    return data


def document(raw: bytes, name: str) -> dict[str, Any]:
    """Require UTF-8, exactly one spelling of each key and an integer format."""
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("format"), int)
            or isinstance(data.get("format"), bool)
        ):
            raise ValueError
    except (ValueError, RecursionError):
        raise ValueError(f"invalid {name} JSON or format") from None
    validate(data, name)
    return data


@dataclass(frozen=True)
class Entry:
    """Public wheel identity and the operator's approved connections and rights."""

    id: str
    package: str
    version: str
    wheel: str
    sha256: str
    sockets: dict[str, tuple[str, ...]]

    def public(self) -> dict[str, object]:
        """An empty connection is written as an object, matching the passport syntax."""
        return {**vars(self), "sockets": {key: sorted(value) or {} for key, value in self.sockets.items()}}


@dataclass(frozen=True)
class Lock:
    """The generation and fingerprints identify one release even across same-version core rebuilds."""

    generation: str
    core_version: str
    core_manifest_sha256: str
    core_wheel_sha256: str
    extensions: tuple[Entry, ...]

    def encode(self) -> bytes:
        """Never include the profile, private references or a runtime path."""
        entries = [entry.public() for entry in sorted(self.extensions, key=lambda item: item.id)]
        data = {"format": 1, **vars(self), "extensions": entries}
        raw = (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()
        read_lock(raw)
        return raw


def read_lock(raw: bytes) -> Lock:
    """Reject ambiguous selections, unsafe wheel names and noncanonical order."""
    data = document(raw, "extensions-lock")
    entries = []
    packages: set[str] = {"maxitor"}
    previous = ""
    for item in data["extensions"]:
        name, version, _, _ = parse_wheel_filename(item["wheel"])
        if name != item["package"] or version != Version(item["version"]):
            raise ValueError("extensions.lock: wheel identity mismatch")
        if item["id"] <= previous or name in packages:
            raise ValueError("extensions.lock: duplicate or unordered selection")
        previous = item["id"]
        packages.add(name)
        item["sockets"] = {key: tuple(rights) for key, rights in item["sockets"].items()}
        entries.append(Entry(**item))
    return Lock(
        data["generation"],
        data["core_version"],
        data["core_manifest_sha256"],
        data["core_wheel_sha256"],
        tuple(entries),
    )
