"""Only the verified organization and the selected typed event cross this boundary."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from typing import Any
from uuid import UUID

from jsonschema import Draft202012Validator

from aoa.action_machine.logging import Channel, Level
from aoa.action_machine.model.base_event import BaseEvent
from maxitor_plugin_sdk.events.identity import identity
from maxitor_plugin_sdk.events.projection import Document

_scope: ContextVar[str | None] = ContextVar("verified_organization", default=None)
_ADDRESS = re.compile(r"[^\s<>(),;:@]+@[^\s<>(),;:@]+")
_PRIVATE = re.compile(r"(password|passphrase|secret|token|credential|authorization|cookie|key|code|body|session|params|state|context)$", re.I)
_CREDENTIAL = re.compile(r"(?i)\b(?:bearer\s+\S+|(?:password|token|secret|code)\s*[:=]\s*\S+|eyJ[\w-]+\.[\w-]+\.[\w-]+)")


@contextmanager
def organization_scope(verified_id: str) -> Iterator[None]:
    """Bind the UUID returned by the plugin's membership check for the duration of the action."""
    token = _scope.set(verified_id)
    try:
        yield
    finally:
        _scope.reset(token)


def _clean(value: Any, depth: int = 0) -> Any:
    if depth > 16:
        raise ValueError("event exceeds publication depth")
    if isinstance(value, dict):
        if any(_PRIVATE.search(key) or "@" in key for key in value):
            raise ValueError("private event field")
        return {key: _clean(item, depth + 1) for key, item in value.items()}
    if isinstance(value, list):
        return [_clean(item, depth + 1) for item in value]
    if isinstance(value, str):
        if _CREDENTIAL.search(value):
            raise ValueError("private event value")
        return _ADDRESS.sub("[email]", value) if "@" in value else value
    return value


@lru_cache(maxsize=512)
def _schema(model: type[BaseEvent]) -> Document:
    return model.model_json_schema(mode="serialization")


def _public(event: BaseEvent, payload: Document) -> Document:
    fields = event.model_dump(mode="json", warnings="error")
    return {"fields": public_fields(payload, fields)}


def public_fields(payload: Document, fields: Document) -> Document:
    """Apply the same publication policy at the writer and at the service boundary."""
    validator = Draft202012Validator(payload)
    if not validator.is_valid(fields):
        raise ValueError("invalid public event")
    safe: Document = _clean(fields)
    if not validator.is_valid(safe):
        raise ValueError("masked event violates the contract")
    return safe


def _organization(binding: str, producer: str, event: BaseEvent) -> str | None:
    if binding == "address" and producer != "core":
        value = _scope.get()
    elif binding == "organization_id" and producer == "core":
        value = getattr(event, binding, None)
    else:
        return None
    return str(UUID(str(value))) if value else None


def record(contract: Document, event: object) -> Document | None:
    """A catalog entry has one route, even when it is also an ordinary public offer."""
    if not isinstance(event, BaseEvent) or event.channels is None or event.level is None:
        return None
    channel, level = event.channels.mask, event.level.mask
    if channel not in tuple(Channel) or level not in tuple(Level):
        return None
    producer, name = contract["producer"], type(event).__name__
    descriptor = contract["catalog"].get(f"{producer}:{name}")
    if not descriptor or _schema(type(event)) != descriptor["payload"]:
        return None
    organization = _organization(descriptor["organization"], producer, event)
    if organization is None:
        return None
    pair = {"channel": channel.name, "level": level.name}
    # An offer controls ordinary subscriptions. The journal can also receive a plugin's unoffered fields.
    offered = pair in descriptor["pairs"]
    content = _public(event, descriptor["payload"]) if offered or producer != "core" else {}
    if not offered and not content.get("fields"):
        content = {"metadata_only": True}
    key, stamp = identity()
    return {"id": key, "organization_id": organization, "written_at": stamp, "event": name, **pair, **content}
