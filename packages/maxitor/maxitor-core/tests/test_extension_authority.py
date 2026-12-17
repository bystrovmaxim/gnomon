# packages/maxitor/maxitor-core/tests/test_extension_authority.py
"""Exercise the real token recipients, action gates, public adapter and independent graph exporter."""

import json
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from maxitor.core.auth_coordinator import CoreAuthCoordinator
from maxitor.core.extensions.core_extension_role import CoreExtensionRole
from maxitor.core.extensions.private_action import is_private
from maxitor.core.extensions.registered_socket import RegisteredSocket, check_registry, registered_sockets
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.roles import ROLE_REGISTRY, AccountRole
from maxitor.core.server import ROUTES
from maxitor.core.tokens import SESSION_COOKIE, SessionTokensController
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.roles import CORE_ROLES, ServiceRole
from starlette.requests import Request

from aoa.action_machine.auth import ApplicationRole
from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator
from aoa.action_machine.context.context import Context
from aoa.action_machine.exceptions.access_denied import AccessDenied
from tests.extension_host.contracts import PAIR, SOCKET, VERSION, target
from tests.extension_host.dispatch_version_action import DispatchVersionAction
from tests.extension_host.private_read import registry
from tests.extension_host.private_read_action import PrivateReadAction, ReadParams
from tests.extension_host.runtime import host, machine
from tests.fakes import SECRET, KeptLogger, World


def request(header: bytes, value: str) -> Request:
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/core/passport",
            "query_string": b"",
            "headers": [(header, value.encode())],
        }
    )


async def verify_gate(context: Context) -> None:
    runtime = machine(KeptLogger())
    async with host(runtime).connect("probe") as binding:
        with pytest.raises(AccessDenied):
            await runtime.run(context, PrivateReadAction(), ReadParams())
        assert (await binding.sockets[SOCKET].read_version()).version == VERSION


def assert_external_registry(roles: Mapping[str, type[ApplicationRole]]) -> None:
    assert CoreExtensionRole.name not in roles and CoreExtensionRole not in roles.values()


async def test_session_ignores_the_internal_name_but_keeps_the_account() -> None:
    assert_external_registry(ROLE_REGISTRY)
    issuer = SessionTokensController(SECRET)
    token = issuer.session("account-1", datetime.now(UTC), sid="session-1")
    claims = issuer.read_session(token)
    assert claims and claims["roles"] == ["account"]
    extra = jwt.encode({**claims, "roles": ["account", CoreExtensionRole.name]}, SECRET, algorithm="HS256")
    coordinator = CoreAuthCoordinator(SECRET)
    normal = await coordinator.process(request(b"cookie", f"{SESSION_COOKIE}={token}"))
    context = await coordinator.process(request(b"cookie", f"{SESSION_COOKIE}={extra}"))
    assert context.user == normal.user
    assert (context.user.user_id, context.user.session_id, context.user.roles) == (
        "account-1",
        "session-1",
        (AccountRole,),
    )
    await verify_gate(context)


async def test_plugin_ignores_the_internal_name_but_keeps_the_service(monkeypatch: pytest.MonkeyPatch) -> None:
    assert_external_registry(CORE_ROLES)
    key = Ed25519PrivateKey.generate()
    issuer = PluginTokensController(key)
    audience = "io.x.notes"
    subject = f"plugin:{audience}"
    token = issuer.issue(audience, subject, "service-1", "acme", ["service"], datetime.now(UTC))
    claims = issuer.read(token)
    assert claims and claims["roles"] == ["service"]
    extra = jwt.encode(
        {**claims, "roles": ["service", CoreExtensionRole.name]}, key, algorithm="EdDSA", headers={"kid": issuer.kid}
    )
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _: issuer.jwks())
    coordinator = JwtAuthCoordinator(
        jwks_url="http://127.0.0.1:8020/api/v1/jwks",
        algorithm="EdDSA",
        issuer="maxitor",
        audience=audience,
        role_registry=CORE_ROLES,
        session_id_claim="sid",
    )
    normal = await coordinator.process(request(b"authorization", f"Bearer {token}"))
    context = await coordinator.process(request(b"authorization", f"Bearer {extra}"))
    assert normal is not None and context is not None and context.user == normal.user
    assert (context.user.user_id, context.user.session_id, context.user.roles) == (subject, "service-1", (ServiceRole,))
    await verify_gate(context)


def test_issuer_cannot_write_an_internal_role_supplied_by_a_caller() -> None:
    issuer = PluginTokensController(Ed25519PrivateKey.generate())
    roles = ["service", CoreExtensionRole.name]
    token = issuer.issue("notes", "plugin:notes", None, "acme", roles, datetime.now(UTC))
    claims = issuer.read(token)
    assert claims and claims["roles"] == ["service"]


def test_extension_api_import_is_inert() -> None:
    code = """
import sys
from maxitor.core.extension_api import Bind, Binding, Socket, Version
for module in sys.modules:
    if module.startswith('maxitor.core.'):
        assert module.startswith('maxitor.core.extension_api'), module
    assert not module.startswith(('maxitor.plugin_installer', 'aoa.', 'asyncpg', 'fastapi', 'maxitor_plugin_sdk')), module
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True)


def test_no_private_action_or_schema_is_visible_on_the_adapter() -> None:
    assert is_private(PrivateReadAction) and is_private(DispatchVersionAction)
    assert not any(is_private(action) for _, _, action in ROUTES)
    app: Any = World().client.app
    surface = json.dumps(app.openapi()) + repr([(route.path, route.name) for route in app.routes])
    for private in (
        "PrivateReadAction",
        "DispatchVersionAction",
        "ExtensionRefusedEvent",
        "ReportExtensionRefusal",
        "probe-read",
        "core-extension",
    ):
        assert private not in surface
    assert "/api/v1/core/passport" in surface


def test_catalog_and_operations_agree_in_both_directions() -> None:
    ordinary = select_core(VERSION)
    check_registry(ordinary, registered_sockets())
    with pytest.raises(ValueError, match="core-reads"):
        check_registry(ordinary, {})
    intake = registered_sockets()["events-accept"]
    with pytest.raises(ValueError, match="events-accept"):
        check_registry(ordinary, {**registered_sockets(), "events-accept": replace(intake, operations={**intake.operations, "accept": ROUTES[0][2]})})
    check_registry(target(), registry())
    for build, registered in [
        (ordinary, {**registered_sockets(), **registry()}),
        (target(), {}),
        (target(2), registry()),
        (target(1, PAIR), registry()),
    ]:
        with pytest.raises(ValueError, match=SOCKET):
            check_registry(build, registered)
    registered_socket = registry()[SOCKET]
    for operations in ({}, {"other": DispatchVersionAction}, {"version": PrivateReadAction}, {"version": ROUTES[0][2]}):
        with pytest.raises(ValueError, match=SOCKET):
            check_registry(target(), {SOCKET: RegisteredSocket(registered_socket.contract, operations)})
    changed = replace(registered_socket.contract, purpose="A different operation")
    with pytest.raises(ValueError, match=SOCKET):
        check_registry(target(), {SOCKET: replace(registered_socket, contract=changed)})


def test_marker_and_role_are_independent_requirements(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(PrivateReadAction, "_role_info", {"spec": AccountRole})
    with pytest.raises(ValueError, match=SOCKET):
        check_registry(target(), registry())


def test_an_unmarked_child_is_not_a_socket_target(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(PrivateReadAction, "__maxitor_private_action__")
    with pytest.raises(ValueError, match=SOCKET):
        check_registry(target(), registry())


def test_fresh_ordinary_graph_has_core_types_only() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-m", "maxitor.web.build_graph"], capture_output=True, text=True, check=True
    )
    graph = json.loads(result.stdout)
    names = {node["id"] for node in graph["nodes"]}
    assert "maxitor.core.extensions.core_extension_role.CoreExtensionRole" in names
    assert "maxitor.core.extensions.report_extension_refusal_action.ReportExtensionRefusalAction" in names
    assert not any(name.endswith((".RunVersionAction", ".TakeUpPendingAction")) for name in names)
    assert not any("extension_host" in name or "maxitor_probe" in name or "PrivateReadAction" in name for name in names)
