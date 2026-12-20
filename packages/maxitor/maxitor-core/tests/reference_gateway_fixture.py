"""Gateway accounts, scoped calls and an ASGI recipient with the real SDK verifier."""

import base64
import hashlib
import json
from contextlib import closing
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from maxitor.core.plugins.actions.read_plugin_access_action import AccessParams, ReadPluginAccessAction
from maxitor.core.plugins.delegation_guard import DelegationGuard
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor_plugin_sdk.roles import CORE_ROLES
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.testclient import TestClient

from aoa.action_machine.auth import GuestRole
from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator
from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from tests import optional_fixture as f

ROOT = "/p/catalog/api/atlas/references/v1/"


def attachment():
    return dict(
        operation_id=str(uuid4()), generation=str(uuid4()), relation="link",
        target=dict(type="item", key="team/7", lifetime=str(uuid4())),
        source=dict(type="card", key="a1", lifetime=str(uuid4())),
        slot=dict(id=str(uuid4()), key="main", version=0),
    )


def exchange(world, token, suffix, body=b"", method=None):
    verb = method or ("POST" if body else "GET")
    return f.exchange(
        world, token, method=verb, scope=ROOT + suffix,
        body=base64.b64encode(body).decode("ascii"), write=verb != "GET",
    )


def service(world):
    secret = uuid4().hex
    key = f.selected(world, "board")["plugin_version_id"]
    world.plugins._version_of(key)["service_key_hash"] = hashlib.sha256(secret.encode()).hexdigest()
    return world.client.post(f.BASE + "service-token", json=dict(service_key=secret, organization="atlas")).json()["token"]


@pytest.fixture
def world(monkeypatch):
    w = f.pair()
    for name in ("board", "catalog"):
        release = w.plugins._version_of(f.selected(w, name)["plugin_version_id"])
        declaration = dict(id=str(uuid4()), contract_version=1, target_type="item")
        if name == "catalog":
            release["reference_targets"] = json.dumps([declaration])
        else:
            declaration.update(owner_passport_id="org.catalog", source_type="card", relation="link")
            release["reference_uses"] = json.dumps([declaration])

    def verify(guard, credential, payload):
        response = w.client.post(f.BASE + "delegation/check", json=payload, headers={"authorization": credential})
        assert response.status_code < 500, response.text
        return response.status_code

    monkeypatch.setattr(DelegationGuard, "verify", verify)
    yield w
    w.client.close()


def receiver(world, *, name="catalog", audience=None, release=None, guarded=True):
    from maxitor_plugin_sdk.references.reference_auth_coordinator import ReferenceAuthCoordinator

    key = world.gateway_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    actual = f.selected(world, name)["plugin_version_id"]
    recipient = audience or f"org.{name}"
    auth = ReferenceAuthCoordinator(
        recipient, release or actual, JwtAuthCoordinator(
            secret_key=key, algorithm="EdDSA", audience=recipient, issuer="maxitor", role_registry=CORE_ROLES,
            session_id_claim="sid",
        ),
    )

    async def provider(scope, receive, send):
        request = Request(scope, receive)
        scope["path_params"] = {"organization": "atlas"}
        ctx = await auth.process(request)
        if not ctx:
            await JSONResponse({}, status_code=401)(scope, receive, send)
            return
        principal = ctx.user
        await JSONResponse({
            "subject": principal.user_id, "organization": principal.organization,
            "scope": principal.reference_scope.model_dump(mode="json"),
            "input": principal.reference_input.model_dump(mode="json"),
            "bytes": base64.b64encode(await request.body()).decode(),
        })(scope, receive, send)

    app = DelegationGuard(provider, name, actual, "http://gateway") if guarded else provider
    return closing(TestClient(app))


def request(client, token, suffix, body=b"", *, name="catalog", method=None, **headers):
    path = f"/p/{name}/api/atlas/references/v1/{suffix}"
    return client.request(
        method or ("POST" if body else "GET"), path,
        headers={"authorization": "Bearer " + token, "content-type": "application/json", **headers},
        content=body,
    )


async def reference_access(world, actor):
    """Resolve the current member's reviewed pair directly from the action machine."""
    return await ActionProductMachine(graph_coordinator=create_node_graph_coordinator()).run(
        Context(user=UserInfo(user_id="guest", roles=(GuestRole,))), ReadPluginAccessAction(),
        AccessParams(organization=actor["organization_id"], account=actor["account_id"]),
        {REGISTRY: PluginRegistryStorageWrapper(world.plugins)},
    )
