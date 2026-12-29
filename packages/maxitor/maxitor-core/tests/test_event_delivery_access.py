"""The event-only credential cannot be exchanged or used outside the exact target."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor_plugin_sdk.events.identity import identity
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID, PATH
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.receipts_domain import ReceiptsDomain
from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
from maxitor_plugin_sdk.events.received_result import ReceivedResult
from maxitor_plugin_sdk.events.receiver_access import event_receiver
from maxitor_plugin_sdk.events.receiver_auth_coordinator import ReceiverAuthCoordinator, verify_delivery
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from pydantic import Field

from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


def test_receiver_requires_exact_scope_and_only_events():
    private = Ed25519PrivateKey.generate()
    issuer = PluginTokensController(private)
    target = dict(
        recipient="io.test.notes",
        release=str(uuid4()),
        organization=uuid4(),
        code="atlas",
        generation="a" * 32,
        receiver="/receive",
    )
    authority = InstallationAuthority(
        organization_id=target["organization"], installation_id=uuid4(),
        release=UUID(target["release"]), enabled_since=datetime.now(UTC),
    )
    token = issuer.issue_delivery(**target, authority=authority)
    claims = verify_delivery(token, issuer.jwks(), **target)
    assert claims["sub"] == "core:events" and claims["roles"] == ["events"]
    assert InstallationAuthority.from_claims(claims) == authority
    with pytest.raises(ValueError):
        verify_delivery(issuer.issue_delivery(**target), issuer.jwks(), **target)
    with pytest.raises(ValueError):
        issuer.issue_delivery(**target, authority=authority.model_copy(update={"release": uuid4()}))
    assert claims["exp"] - claims["iat"] == 60
    assert issuer.read_writer(token) is None
    for field, other in (
        ("recipient", "io.test.birch"),
        ("release", str(uuid4())),
        ("code", "birch"),
        ("organization", uuid4()),
        ("generation", "b" * 32),
        ("receiver", "/wrong"),
    ):
        with pytest.raises(ValueError):
            verify_delivery(token, issuer.jwks(), **{**target, field: other})
    for fields in (
        {"roles": ["events", "service"]},
        {"roles": ["member"]},
        {"sub": "core"},
        {"exp": claims["iat"] + 61},
        {"iat": claims["iat"] - 100, "exp": claims["iat"] - 10},
        {"iss": "other"},
        {"optional_period_id": str(uuid4())},
        {"attempt_id": str(uuid4())},
        {"can_skip": True},
        {"review": "administrator"},
        {"grant": str(uuid4())},
    ):
        bad = jwt.encode({**claims, **fields}, private, algorithm="EdDSA", headers={"kid": issuer.kid})
        with pytest.raises(ValueError):
            verify_delivery(bad, issuer.jwks(), **target)
    ordinary = issuer.issue(target["recipient"], "plugin:test", None, "atlas", ["service"], datetime.now(UTC))
    with pytest.raises(ValueError):
        verify_delivery(ordinary, issuer.jwks(), **target)


class ReceiverParams(BaseParams):
    delivery: ReceivedAnyEvent = Field(description="Verified delivery")


@meta(description="Check the SDK access decision in a real action", domain=ReceiptsDomain)
@event_receiver
class SampleDeliveryAction(BaseAction[ReceiverParams, ReceivedResult]):
    @summary_aspect("Acknowledge only after the decision")
    async def receive_summary(
        self, params: ReceiverParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ReceivedResult:
        return ReceivedResult(id=params.delivery.id, received=True)


async def test_receiver_decision_uses_the_authenticated_route():
    issuer = PluginTokensController(Ed25519PrivateKey.generate())
    organization = uuid4()

    async def keys():
        return issuer.jwks()

    async def resolve(code):
        return organization if code == "atlas" else None

    authority = InstallationAuthority(
        organization_id=organization, installation_id=uuid4(), release=uuid4(), enabled_since=datetime.now(UTC),
    )
    auth = ReceiverAuthCoordinator("io.test.notes", str(authority.release), "a" * 32, "/events", keys, resolve)
    token = issuer.issue_delivery(
        recipient="io.test.notes",
        release=str(authority.release),
        authority=authority,
        organization=organization,
        code="atlas",
        generation="a" * 32,
        receiver="/events",
    )
    request = SimpleNamespace(headers={"authorization": "Bearer " + token}, path_params={"organization": "atlas"})
    caller = await auth.process(request)
    assert caller.user.installation == authority
    key, stamp = identity()
    params = ReceiverParams(
        delivery=ReceivedAnyEvent(
            id=key,
            writer="core",
            event="Added",
            channel="business",
            level="info",
            written_at=stamp,
            position=1,
            acknowledged_mark=1,
            envelope_kind="any",
            fields={},
        )
    )
    machine = EventMachine().machine
    result = await machine.run(caller, SampleDeliveryAction(), params, {})
    assert result.id == params.delivery.id
    request.path_params["organization"] = "birch"
    assert await auth.process(request) is None
    with pytest.raises(AccessDenied):
        await machine.run(
            caller.model_copy(update={"user": caller.user.model_copy(update={"user_id": "account"})}),
            SampleDeliveryAction(),
            params,
            {},
        )


async def test_previous_grant_is_refused_even_before_token_expiry():
    issuer = PluginTokensController(Ed25519PrivateKey.generate())
    org, grant = uuid4(), uuid4()
    authority = InstallationAuthority(
        organization_id=org, installation_id=uuid4(), release=uuid4(), enabled_since=datetime.now(UTC),
    )

    async def keys():
        return issuer.jwks()

    async def resolve(code):
        return org

    async def approval(organization, version):
        assert organization == org and version == str(authority.release)
        return grant

    auth = ReceiverAuthCoordinator(JOURNAL_ID, str(authority.release), "a" * 32, PATH, keys, resolve, approval)
    token = issuer.issue_delivery(
        recipient=JOURNAL_ID,
        release=str(authority.release),
        authority=authority,
        organization=org,
        code="atlas",
        generation="a" * 32,
        receiver=PATH,
        grant=grant,
    )
    request = SimpleNamespace(headers={"authorization": "Bearer " + token}, path_params={"organization": "atlas"})
    assert await auth.process(request)
    grant = uuid4()
    assert not await auth.process(request)
    grant = None
    assert not await auth.process(request)
