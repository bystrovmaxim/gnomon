"""The actual consumer with a signed request, a restricted provider and an isolated transport."""

from datetime import UTC, datetime
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor_dashboard.app import create_app
from maxitor_dashboard.provider_gateway import ProviderGatewayController


@pytest.fixture
def dashboard(monkeypatch):
    tokens = PluginTokensController(Ed25519PrivateKey.generate())
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _: tokens.jwks())
    monkeypatch.setenv("MAXITOR_GATEWAY_URL", "https://gateway.invalid")
    keys = [str(uuid4()) for _ in range(201)]
    calls = []
    flags = {"available": True, "attachment": True, "timeout": False, "deny": False, "cycle": False}
    token = tokens.issue(
        "io.github.bystrovmaxim.dashboard",
        str(uuid4()),
        str(uuid4()),
        "atlas",
        ["member"],
        datetime.now(UTC),
        binding="selection",
        edges="connections",
    )

    def respond(request):
        assert request.headers["authorization"] == "Bearer " + token and "cookie" not in request.headers
        assert request.url.host == "gateway.invalid"
        calls.append(request.url.path)
        if request.method == "POST":
            assert request.url.path == "/api/v1/gateway/availability"
            return httpx.Response(
                200, json={"available": flags["available"], "attachments": {"item-dashboard": flags["attachment"]}}
            )
        assert request.url.path == "/p/notes/api/atlas/lists/list_items"
        if flags["timeout"]:
            raise httpx.TimeoutException("offline")
        if flags.get("revoke"):
            flags["attachment"] = False
        if flags.get("at"):
            assert request.url.params["at"] == flags["at"]
        if flags["deny"]:
            return httpx.Response(403)
        assert request.url.params["limit"] == "200"
        after = request.url.params.get("after")
        if after:
            assert after == keys[199]
        page = keys[200:] if after else keys[:200]
        return httpx.Response(
            200,
            json={
                "entries": [
                    {"key": key, "title": "Title " + str(keys.index(key)), "icon": "note", "private": "hidden"}
                    for key in page
                ],
                "next": None if after and not flags["cycle"] else keys[199],
            },
        )

    gateway = ProviderGatewayController("https://gateway.invalid", transport=httpx.MockTransport(respond))
    with TestClient(create_app(jwks_url="https://issuer.invalid/jwks", gateway=gateway)) as client:

        def read(key, org="atlas", signed=True, at=None):
            headers = {"Authorization": "Bearer " + token} if signed else {}
            query = {"item_id": key}
            if at is not None:
                query["at"] = at
            return client.get(f"/p/dashboard/api/{org}/item", params=query, headers=headers)

        yield read, keys, calls, flags


def test_title_only_and_second_page(dashboard):
    read, keys, calls, _ = dashboard
    for index in (0, 200):
        assert read(keys[index]).json() == {"key": keys[index], "title": "Title " + str(index)}
    assert sum(path.endswith("list_items") for path in calls) == 3
    assert calls[-1].endswith("availability")


def test_no_provider_read_without_context_or_access(dashboard):
    read, keys, calls, flags = dashboard
    assert read(keys[0], signed=False).status_code in (401, 403)
    assert read(keys[0], org="other").status_code in (401, 403)
    assert not calls
    flags["attachment"] = False
    assert read(keys[0]).status_code == 404
    flags.update(attachment=True, available=False)
    assert read(keys[0]).status_code == 404
    assert not any(path.endswith("list_items") for path in calls)


def test_denial_and_missing_are_indistinguishable_and_temporary_failure_can_retry(dashboard):
    read, keys, _, flags = dashboard
    missing = read(str(uuid4()))
    flags["deny"] = True
    forbidden = read(keys[0])
    assert forbidden.status_code == missing.status_code == 404 and forbidden.json() == missing.json()
    flags.update(deny=False, timeout=True)
    assert read(keys[0]).status_code == 502
    flags.update(timeout=False, cycle=True)
    assert read(str(uuid4())).status_code == 502
    assert read(keys[0]).status_code == 200


def test_history_follows_every_cursor_and_current_access_is_checked_again(dashboard):
    read, keys, calls, flags = dashboard
    flags["at"] = "2026-12-17T18:30:02.123456Z"
    assert read(keys[-1], at=flags["at"]).status_code == 200
    flags["revoke"] = True
    reply = read(keys[0], at=flags["at"])
    assert reply.status_code == 404 and "title" not in reply.text
    assert calls[-1].endswith("availability")
    assert "no-store" in reply.headers["cache-control"]
