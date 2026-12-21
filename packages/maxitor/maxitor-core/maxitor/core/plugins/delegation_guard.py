"""Runner-owned ASGI entry point copied into every backend, independent of the installed SDK."""

from __future__ import annotations

import asyncio
import base64
import http.client
import json
import os
from collections.abc import Iterable
from importlib import import_module
from importlib.metadata import Distribution
from typing import Any
from urllib.parse import urlsplit

MAX_REFERENCE_BYTES = 65536
_IDENTITY_PREFIXES = (b"x-maxitor-", b"x-reference-", b"x-user-", b"x-plugin-", b"x-organization-", b"x-forwarded-user")


def check_image(installed: Iterable[Distribution]) -> None:
    """Inspect installed file manifests, including packages with unrelated project names."""
    count = sum(path.name == "maxitor-plugin.yaml" for distribution in installed for path in distribution.files or ())
    if count != 1:
        raise ValueError("a plugin image must contain exactly one plugin passport")


class DelegationGuard:
    """Recheck plugin callers at the core before dispatch. The provider still verifies the signature."""

    def __init__(self, app: Any, plugin: str, release: str, gateway: str):
        self.app = app
        self.plugin = plugin
        self.release = release
        self.gateway = gateway

    def verify(self, credential: str, request: dict[str, str]) -> int:
        origin = urlsplit(self.gateway)
        if origin.scheme not in ("http", "https") or not origin.hostname:
            return 502
        protocol = http.client.HTTPSConnection if origin.scheme == "https" else http.client.HTTPConnection
        client = protocol(origin.hostname, origin.port, timeout=3)
        try:
            client.request(
                "POST",
                "/api/v1/gateway/delegation/check",
                body=json.dumps(request),
                headers={"Authorization": credential, "Content-Type": "application/json"},
            )
            response = client.getresponse()
            if response.status in (401, 403, 404, 422):
                return response.status
            if response.status == 200 and json.loads(response.read(128)) == {"accepted": True}:
                return 200
            return 502
        finally:
            client.close()

    @staticmethod
    def purpose(header: str) -> str:
        """Classify only. Neither this peek nor the guard replaces signature verification at the provider."""
        try:
            scheme, _, token = header.partition(" ")
            if scheme.lower() != "bearer":
                return "ordinary"
            _, encoded, _ = token.split(".")
            claims = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
            if not isinstance(claims, dict):
                raise ValueError("invalid claims")
        except (ValueError, UnicodeError):
            return "invalid"
        if "source" in claims or claims.get("purpose") in ("delegated", "reference-read"):
            return "delegated"
        if claims.get("purpose") == "original" and "journal" not in claims:
            return "original"
        if claims.get("purpose") in ("original", "host") or claims.get("sub") == "core:events":
            return "ordinary"
        return "invalid" if claims.get("iss") == "maxitor" and "org" in claims else "ordinary"

    async def admission(self, scope: dict[str, Any], body: bytes | None = None) -> int:
        headers = [v for k, v in scope["headers"] if k.lower() == b"authorization"]
        if body is not None and any(
            key.lower() in (b"cookie", b"content-encoding") or key.lower().startswith(_IDENTITY_PREFIXES)
            for key, _ in scope["headers"]
        ):
            return 401
        if not headers:
            return 200 if body is None else 401
        if len(headers) != 1:
            return 401
        header = headers[0].decode("latin1")
        purpose = self.purpose(header)
        if purpose != "delegated" and not (purpose == "original" and body is None):
            return 200 if purpose == "ordinary" and body is None else 401
        if scope["type"] != "http":
            return 401
        return await self.delegated(scope, header, body)

    async def delegated(self, scope: dict[str, Any], header: str, body: bytes | None = None) -> int:
        """Prove the actual request as received at this release's entry point."""
        try:
            raw = scope["raw_path"].decode("ascii")
            query = scope["query_string"].decode("ascii")
            _, prefix, plugin, api, organization, *_ = raw.split("/")
            if prefix != "p" or api != "api" or plugin != self.plugin or not organization:
                return 404
            request = {
                "organization": organization,
                "plugin": self.plugin,
                "release": self.release,
                "method": scope["method"],
                "scope": raw + ("?" + query if query else ""),
            }
            if body is not None:
                if raw != scope["path"]:
                    return 404
                request["body"] = base64.b64encode(body).decode("ascii")
            return await asyncio.to_thread(self.verify, header, request)
        except (ValueError, OSError, http.client.HTTPException, KeyError):
            return 502

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] in ("http", "websocket"):
            parts = scope.get("path", "").split("/")
            reference = len(parts) >= 7 and parts[1] == "p" and parts[3] == "api" and parts[5:7] == ["references", "v1"]
            body = None
            if reference and scope["type"] == "http":
                data = bytearray()
                while True:
                    message = await receive()
                    if message["type"] != "http.request":
                        return
                    chunk = message.get("body", b"")
                    if len(data) + len(chunk) > MAX_REFERENCE_BYTES:
                        break
                    data.extend(chunk)
                    if not message.get("more_body"):
                        body = bytes(data)
                        break
            status = 422 if reference and body is None else await self.admission(scope, body)
            if status != 200:
                if scope["type"] == "websocket":
                    await send({"type": "websocket.close", "code": 4403})
                    return
                await send(
                    {
                        "type": "http.response.start",
                        "status": status,
                        "headers": [(b"cache-control", b"private, no-store")],
                    }
                )
                await send({"type": "http.response.body", "body": b""})
                return
            if body is not None:
                scope.setdefault("state", {})["maxitor_reference_verified"] = True
                delivered = False

                async def replay() -> Any:
                    nonlocal delivered
                    if delivered:
                        return await receive()
                    delivered = True
                    return {"type": "http.request", "body": body, "more_body": False}

                await self.app(scope, replay, send)
                return
        await self.app(scope, receive, send)


def create_app() -> DelegationGuard:
    """Uvicorn loads the original wheel's factory behind the reviewed image's guard."""
    app = import_module("uvicorn.importer").import_from_string(os.environ["MAXITOR_BACKEND_FACTORY"])()
    return DelegationGuard(
        app,
        os.environ["MAXITOR_REVIEWED_PLUGIN"],
        os.environ["MAXITOR_REVIEWED_RELEASE"],
        os.environ["MAXITOR_GATEWAY_URL"],
    )
