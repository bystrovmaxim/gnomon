"""Signed gateway requests to the actual per-plugin AOA adapters."""

import importlib
import time
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from maxitor.core.plugins.plugin_tokens import PluginTokensController


@pytest.fixture(params=["a", "b"])
def plugin(request, monkeypatch):
    name = request.param
    module = importlib.import_module("maxitor_diagram_" + name + ".app")
    grants = {"A", "B"}
    store = module.FixtureController(lambda _who, point: point in grants)
    secret = Ed25519PrivateKey.generate()
    tokens = PluginTokensController(secret)
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _: tokens.jwks())
    app = module.create_app(jwks_url="https://issuer.invalid/jwks", store=store)
    passport = module.read_passport()
    with TestClient(app) as client:
        def request_view(path, params=None, *, claims=None, without=None, invalid=False, signed=True, algorithm="EdDSA"):
            payload = {"iss": "maxitor", "aud": passport["id"], "sub": str(uuid4()), "org": "demo", "roles": ["member"],
                       "sid": str(uuid4()), "exp": int(time.time()) + 90, **(claims or {})}
            payload.pop(without, None)
            key = Ed25519PrivateKey.generate() if invalid else secret
            token = jwt.encode(payload, key if algorithm == "EdDSA" else b"x" * 32, algorithm=algorithm, headers={"kid": tokens.kid})
            headers = {"Authorization": "Bearer " + token} if signed else {}
            return client.get(f"/p/{passport['name']}/api/demo/{path}", params=params, headers=headers)
        assert client.get("/health").status_code == 200
        yield request_view, grants, store, name
