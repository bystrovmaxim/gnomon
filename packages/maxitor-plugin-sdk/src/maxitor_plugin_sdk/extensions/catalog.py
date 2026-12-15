# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/extensions/catalog.py
"""Decide socket access for one reviewed release or for an entire deployment."""

from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping
from types import MappingProxyType
from typing import Any, Literal, cast

from jsonschema import Draft202012Validator

from maxitor_plugin_sdk.compat import within
from maxitor_plugin_sdk.core_target import CATALOG, CoreTarget
from maxitor_plugin_sdk.extensions.files import read_yaml
from maxitor_plugin_sdk.extensions.passport import DOCUMENT, Passport
from maxitor_plugin_sdk.extensions.socket_contract import SocketContract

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


type Approvals = Mapping[str, Mapping[str, Collection[str]]]
type Grants = Mapping[str, Mapping[str, frozenset[str]]]


def read_catalog(target: CoreTarget) -> Mapping[str, SocketContract]:
    """Validate every contract, including those this particular extension never requests."""
    if target.catalog is None:
        raise ValueError(f"maxitor {target.passport.version} has no {CATALOG}")
    data = read_yaml(target.catalog, CATALOG)
    error = next(_VALIDATOR.iter_errors(data), None)
    if error:
        raise ValueError(f"invalid {CATALOG} for maxitor {target.passport.version} ({error.validator})")
    sockets = cast(dict[str, dict[str, Any]], data["sockets"])
    return MappingProxyType(
        {
            name: SocketContract(
                item["purpose"], frozenset(item["consumers"]), item["capacity"], frozenset(item["rights"])
            )
            for name, item in sockets.items()
        }
    )


def _check_requests(passport: Passport, version: str, sockets: Mapping[str, SocketContract]) -> None:
    if not within(version, passport.core):
        raise ValueError(f"{passport.id} requires maxitor {passport.core}, found {version}")
    for name, rights in sorted(passport.sockets.items()):
        if name not in sockets:
            raise ValueError(f"{passport.id} requires socket {name}, missing from maxitor {version}")
        contract = sockets[name]
        if passport.id not in contract.consumers:
            raise ValueError(f"{passport.id} is not a permitted consumer of {name} on maxitor {version}")
        for right in sorted(rights):
            if right not in contract.rights:
                raise ValueError(f"{passport.id} requires {name}.{right}, unavailable on maxitor {version}")


def check_requests(passport: Passport, target: CoreTarget) -> None:
    """Author review checks eligibility without assuming any operator approvals."""
    _check_requests(passport, target.passport.version, read_catalog(target))


def _approved(identity: str, name: str, requested: tuple[str, ...], approvals: Approvals, source: Literal["profile", "lock"] | None) -> frozenset[str]:
    """A present but empty approval grants only the connection. Never grant an unused right."""
    allowed = approvals.get(identity, {}).get(name)
    if allowed is None:
        raise ValueError(f"permission_denied: {identity} requires connection to {name}, missing approval")
    if isinstance(allowed, str) or (isinstance(allowed, Mapping) and allowed):
        raise ValueError(f"invalid approval for {identity} on {name}")
    missing = sorted(set(requested).difference(allowed))
    if missing:
        detail = f"missing from {source}" if source else "missing approval"
        raise ValueError(f"permission_denied: {identity} requires {name}.{missing[0]}, {detail}")
    return frozenset(requested)


def decide_grants(target: CoreTarget, passports: Iterable[Passport], approvals: Approvals, *, source: Literal["profile", "lock"] | None = None) -> Grants:
    """Validate the complete set before returning any grant. Order never chooses a winner."""
    sockets = read_catalog(target)
    ordered = sorted(passports, key=lambda item: item.id)
    counts = Counter(item.id for item in ordered)
    for identity, count in counts.items():
        if count > 1:
            raise ValueError(f"duplicate extension identity: {identity}")

    claims: dict[str, list[str]] = defaultdict(list)
    grants: dict[str, Mapping[str, frozenset[str]]] = {}
    for item in ordered:
        _check_requests(item, target.passport.version, sockets)
        own = {}
        for name, rights in sorted(item.sockets.items()):
            own[name] = _approved(item.id, name, rights, approvals, source)
            claims[name].append(item.id)
        grants[item.id] = MappingProxyType(own)
    for name, identities in sorted(claims.items()):
        capacity = sockets[name].capacity
        if len(identities) > capacity:
            raise ValueError(f"capacity_exceeded: {name} permits {capacity}, requested by {', '.join(identities)}")
    return MappingProxyType(grants)
