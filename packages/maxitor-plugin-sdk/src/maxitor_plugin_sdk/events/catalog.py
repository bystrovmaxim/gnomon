"""Validate bounded graph evidence against the exact wheel and its public declarations."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from email.parser import BytesHeaderParser
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Any
from zipfile import ZipFile

from maxitor_plugin_sdk.checks import PASSPORT_FORMATS, passport_problems
from maxitor_plugin_sdk.events.evidence import MEMBER, validate_contract
from maxitor_plugin_sdk.events.journal_policy import journal_entry
from maxitor_plugin_sdk.events.projection import canonical
from maxitor_plugin_sdk.extensions.files import MAX_YAML_BYTES, distribution, read_yaml
from maxitor_plugin_sdk.plugin_requirements import applicable_packages
from maxitor_plugin_sdk.plugin_schema import parse_plugin_schema, with_receipts, with_references

type Document = dict[str, Any]
MAX_CONTRACT_BYTES = 2 * 1024 * 1024
PLUGIN = "maxitor-plugin.yaml"


def _unique(pairs: list[tuple[str, Any]]) -> Document:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def read_json(raw: bytes) -> Document:
    """Reject ambiguous JSON before resolving identities or selectors."""
    if len(raw) > MAX_CONTRACT_BYTES:
        raise ValueError(f"{MEMBER} exceeds the size limit")
    try:
        data = json.loads(raw.decode(), object_pairs_hook=_unique)
        canonical(data)
    except (ValueError, RecursionError, UnicodeError):
        raise ValueError(f"{MEMBER}: invalid or duplicate JSON") from None
    if not isinstance(data, dict):
        raise ValueError(f"{MEMBER}: expected an object")
    return data


def verify_digest(raw: bytes, expected: str) -> None:
    if sha256(raw).hexdigest() != expected:
        raise ValueError("wheel digest does not match the reviewed release")


def member(archive: ZipFile, path: str, limit: int, *, optional: bool = False) -> bytes | None:
    """Reject extra copies even under a different package or path spelling."""
    name = PurePosixPath(path).name.casefold()
    found = [i for i in archive.infolist() if PurePosixPath(i.filename).name.casefold() == name]
    if optional and not found:
        return None
    if len(found) != 1 or found[0].filename != path:
        raise ValueError(f"expected exactly one {path}")
    if found[0].file_size > limit:
        raise ValueError(f"{path} exceeds the size limit")
    return archive.read(found[0])


def check_sdk(requirements: Sequence[str], passport: Mapping[str, Any]) -> None:
    """Validate the declared SDK and package boundaries for callers checking event metadata."""
    applicable_packages(requirements, passport)


@dataclass(frozen=True)
class PluginWheel:
    """Keep the reviewed distribution and its applicable requirements together for offline catalog checks."""

    dist: str
    version: str
    passport: Document
    contract: Document | None
    packages: frozenset[str]


def plugin_evidence(archive: ZipFile, passport_path: str) -> tuple[str, str, Document, Document | None]:
    reviewed = review_wheel(archive, passport_path)
    return reviewed.dist, reviewed.version, reviewed.passport, reviewed.contract


def _reference_storage(archive: ZipFile, passport: Document) -> None:
    """Require the declared transactional store before accepting a participant's wheel."""
    path = passport["database"]["schema"]
    try:
        raw = member(archive, path, MAX_YAML_BYTES)
        schema = parse_plugin_schema((raw or b"").decode("utf-8"))
        schema = with_references(schema, passport.get("references"))
        events = passport.get("events", {})
        if events.get("receives") or events.get("journal"):
            with_receipts(schema)
    except ValueError as error:
        raise ValueError(f"{passport['id']} {passport['version']} database.schema {path}: {error}") from None


def review_wheel(archive: ZipFile, passport_path: str) -> PluginWheel:
    dist, version, folder = distribution(archive)
    raw = member(archive, passport_path, MAX_YAML_BYTES)
    passport: Document = read_yaml(raw or b"", PLUGIN)
    owner = PurePosixPath(passport_path).parent
    projection = member(archive, str(owner / MEMBER), MAX_CONTRACT_BYTES, optional=True)
    if passport.get("passport") in (5, 6, 7) or projection is not None:
        problems = passport_problems(passport)
        if problems:
            raise ValueError(f"{dist} {version} {PLUGIN}: {problems[0]}")
    packages: frozenset[str] = frozenset()
    if passport.get("passport") in PASSPORT_FORMATS:
        headers = BytesHeaderParser().parsebytes(archive.read(f"{folder}/METADATA"))
        packages = applicable_packages(headers.get_all("Requires-Dist", []), passport)
        if passport["passport"] == 7 and "references" in passport:
            _reference_storage(archive, passport)
    contract = None
    if projection is not None:
        contract = read_json(projection)
        if "journal" in passport.get("events", {}):
            journal_entry(member(archive, f"{folder}/entry_points.txt", MAX_YAML_BYTES) or b"", str(owner))
        if passport["version"] != version or passport["backend"]["app"].partition(":")[0].partition(".")[0] != str(
            owner
        ):
            raise ValueError(f"{dist} {version}: wrong passport version or owner")
        validate_contract(
            contract, passport["id"], version, passport.get("events", {}).get("sends", ()), passport=passport, dist=dist
        )
    elif passport.get("passport") in PASSPORT_FORMATS and passport.get("sdk") != 1:
        raise ValueError(f"{dist} {version}: missing {MEMBER}")
    return PluginWheel(dist, version, passport, contract, packages)


def verify_loaded(reviewed: Document | None, actual: Document | None, runtime_sdk: int, declared_sdk: int) -> None:
    """Compare the isolated process's registrations and types before serving its first request."""
    if runtime_sdk != declared_sdk:
        raise ValueError("isolated SDK major differs from the reviewed passport")
    if reviewed is None and runtime_sdk == 1:
        return
    if reviewed is None or actual is None:
        raise ValueError("missing live event contract")
    for field in ("producer", "version", "capture", "catalog", "events", "receivers", "graph_version"):
        if reviewed[field] != actual.get(field):
            raise ValueError(f"loaded {field} differs from the reviewed event contract")
