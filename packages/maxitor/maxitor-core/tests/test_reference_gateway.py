"""Follow the exact plugin gateway request from exchange to the receiver's verified action context."""

import base64
import hashlib
import json
from contextlib import closing
from uuid import UUID, uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from maxitor.core.plugins.actions.read_plugin_access_action import AccessParams, ReadPluginAccessAction
from maxitor.core.plugins.delegation_guard import DelegationGuard
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.presence.following import Following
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
from tests.test_optional_access import grant_journal
from tests.test_presence import join

ROOT = "/p/catalog/api/atlas/references/v1/"
TARGET = "targets/item?key=team%2F7&source=card&relation=link"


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


def test_exact_query_is_bound_and_decoded_only_once(world):
    original = f.issued(world)
    with receiver(world) as client:
        for encoded, key in (("team%2F7", "team/7"), ("team%252F7", "team%2F7")):
            suffix = TARGET.replace("team%2F7", encoded)
            response = exchange(world, original, suffix)
            assert response.status_code == 200, response.text
            token = response.json()["token"]
            answer = request(client, token, suffix)
            assert answer.status_code == 200, answer.text
            assert answer.json()["input"]["key"] == key
            assert answer.json()["scope"]["purpose"] == "resolve"
            assert request(client, token, suffix.replace("team", "Team")).status_code == 401
            assert not exchange(world, token, suffix).is_success
        opened = TARGET.replace("item?", "item/open?") + "&lifetime=" + str(uuid4())
        token = exchange(world, original, opened).json()["token"]
        assert request(client, token, opened).json()["scope"]["purpose"] == "open"


def test_direct_access_wrong_audience_and_plain_delegations_stop_before_dispatch(world):
    original = f.issued(world)
    token = exchange(world, original, TARGET).json()["token"]
    ordinary = f.exchange(world, original).json()["token"]
    with receiver(world, guarded=False) as direct:
        assert request(direct, token, TARGET).status_code == 401
    with receiver(world, audience="org.other") as wrong:
        assert request(wrong, token, TARGET).status_code == 401
    with receiver(world) as client:
        assert request(client, original, TARGET).status_code == 401
        assert request(client, ordinary, TARGET).status_code == 401
        assert request(client, token, TARGET, **{"x-user-id": str(uuid4())}).status_code == 401
        assert request(client, token, TARGET, b"a" * 65537).status_code == 422


@pytest.mark.parametrize("suffix", [
    TARGET + "&key=other", TARGET + "&%6Bey=other", TARGET + "&extra=field",
    TARGET.replace("team%2F7", ""), TARGET.replace("team%2F7", "a" * 129), TARGET.replace("team%2F7", "%C2%A3"),
    TARGET.replace("team%2F7", "%xx"), TARGET.replace("item", "item%2Fother"), TARGET.replace("item", "item%5Cother"),
    TARGET.replace("card", "task"), TARGET.replace("link", "extra"), TARGET.replace("item", "missing"),
    TARGET.replace("item?", "item/open?"), TARGET + "&lifetime=" + str(uuid4()),
])
def test_malformed_or_undeclared_target_does_not_issue_a_bearer(world, suffix):
    result = exchange(world, f.issued(world), suffix)
    assert result.status_code in (404, 422)
    assert "token" not in result.json()


def test_reserve_is_bound_to_member_tab_installations_and_the_exact_bytes(world):
    tab = join(world, f.ORG)
    actor = world.storage.tables['"user"'][0]
    original = f.issued(world, tab=tab, tab_revision=0)
    body = json.dumps(attachment()).encode()
    token = exchange(world, original, "reserve", body).json()["token"]
    with receiver(world) as client:
        delivered = request(client, token, "reserve", body)
        assert delivered.status_code == 200, delivered.text
        result = delivered.json()
        assert result["subject"] == actor["account_id"] and result["organization"] == f.ORG
        assert result["scope"]["organization_id"] == actor["organization_id"]
        assert result["scope"]["user_id"] == actor["id"]
        assert result["scope"]["owner_organization_plugin_id"] == f.selected(world, "catalog")["id"]
        assert result["scope"]["consumer_organization_plugin_id"] == f.selected(world, "board")["id"]
        assert result["bytes"] == base64.b64encode(body).decode()
        for changed in (b" " + body, body.replace(b"a1", b"a2")):
            assert request(client, token, "reserve", changed).status_code == 401
        assert not request(client, token, "reserve", body, method="PUT").is_success
        assert not request(client, token, "reserve", body, **{"x-maxitor-user": "someone"}).is_success
        assert not request(client, token, "reserve", body, cookie="sid=invalid").is_success
        assert not request(client, original, "reserve", body).is_success
        forest = world.presence.forests.setdefault(actor["organization_id"], Following())
        forest.follow(actor["account_id"], "leader", tab)
        world.presence.write_versions[tab] = 1
        assert request(client, token, "reserve", body).status_code == 403
        following = f.issued(world, tab=tab, tab_revision=1)
        assert exchange(world, following, "reserve", body).status_code == 403


def test_invalid_reservations_never_reach_owner(world):
    bearer = f.issued(world, tab=join(world, f.ORG), tab_revision=0)
    record = attachment()
    for change in (
        {"organization_id": str(uuid4())}, {"consumer_organization_plugin_id": str(uuid4())},
        {"generation": record["operation_id"]}, {"operation_id": record["target"]["lifetime"]},
        {"slot": record["slot"] | {"version": True}}, {"source": record["source"] | {"unknown": True}},
        {"target": record["target"] | {"key": ""}},
    ):
        assert exchange(world, bearer, "reserve", json.dumps(record | change).encode()).status_code == 422
    body = json.dumps(record).encode()
    duplicate = b'{"relation":"link",' + body[1:]
    for invalid in (duplicate, b"not-json", body + b" " * 65536):
        assert exchange(world, bearer, "reserve", invalid).status_code == 422


def test_replay_identity_is_business_input_only():
    from maxitor_plugin_sdk.references.reference_body import ReferenceBody
    from maxitor_plugin_sdk.references.reference_settlement import ReferenceSettlement
    from pydantic import ValidationError

    data = attachment()
    reservation = ReferenceBody.model_validate(data)
    assert reservation.fingerprint() == ReferenceBody.model_validate_json(json.dumps(data, sort_keys=True)).fingerprint()
    assert reservation.fingerprint() != ReferenceBody.model_validate(data | {"relation": "another"}).fingerprint()
    with pytest.raises(ValidationError):
        reservation.operation_id = uuid4()
    settlement = data | dict(originating_operation_id=data["operation_id"], outcome="saved", resulting_slot_version=1)
    for change in ({"resulting_slot_version": 0}, {"outcome": "removed"}, {"outcome": "cancelled"}, {"sid": "other"}):
        with pytest.raises(ValidationError):
            ReferenceSettlement.model_validate(settlement | change)


def test_only_scoped_service_settles_the_exact_consumer_operation(world):
    original, backend = f.issued(world, tab=join(world, f.ORG), tab_revision=0), service(world)
    record = attachment()
    assert not exchange(world, backend, TARGET).is_success
    assert not exchange(world, backend, "reserve", json.dumps(record).encode()).is_success
    with receiver(world) as client:
        for step, outcome, version in (("confirm", "saved", 1), ("release", "removed", 1), ("cancel", "cancelled", None)):
            evidence = record | dict(
                originating_operation_id=record["operation_id"], outcome=outcome, resulting_slot_version=version,
            )
            if step == "release":
                evidence["operation_id"] = str(uuid4())
            raw = json.dumps(evidence).encode()
            assert not exchange(world, original, step, raw).is_success
            result = exchange(world, backend, step, raw)
            assert result.status_code == 200, result.text
            token = result.json()["token"]
            answer = request(client, token, step, raw).json()
            assert answer["scope"]["purpose"] == step and answer["scope"]["user_id"] is None
            assert answer["input"] == evidence
            assert not request(client, backend, step, raw).is_success
            status = f"operations/{evidence['operation_id']}/{evidence['generation']}?step={step}"
            query = exchange(world, backend, status).json()["token"]
            assert request(client, query, status).json()["scope"]["purpose"] == "status"
            assert not exchange(world, original, status).is_success


@pytest.mark.parametrize("change", ["owner", "consumer", "membership", "approval", "contract"])
def test_stale_reference_proof_stops_immediately(world, change):
    grant = grant_journal(world) if change == "approval" else None
    original = f.issued(world)
    token = exchange(world, original, TARGET).json()["token"]
    with receiver(world) as client:
        assert request(client, token, TARGET).is_success
        if change == "membership":
            world.storage.tables['"user"'][0]["status"] = "blocked"
        elif grant:
            grant["ended_at"] = world.plugins.clock
        elif change == "contract":
            world.plugins._version_of(f.selected(world, "board")["plugin_version_id"])["reference_uses"] = None
        else:
            f.advance(f.selected(world, "board" if change == "consumer" else "catalog"))
        assert not request(client, token, TARGET).is_success
        assert not exchange(world, original, TARGET).is_success


async def test_internal_reads_are_member_and_recipient_specific_and_cannot_be_exchanged(world):
    original = f.issued(world)
    tokens = PluginTokensController(world.gateway_key)
    claims = tokens.read(original)
    actor = world.storage.tables['"user"'][0]
    access = await ActionProductMachine(graph_coordinator=create_node_graph_coordinator()).run(
        Context(user=UserInfo(user_id="guest", roles=(GuestRole,))), ReadPluginAccessAction(),
        AccessParams(organization=actor["organization_id"], account=actor["account_id"]),
        {REGISTRY: PluginRegistryStorageWrapper(world.plugins)},
    )
    owner, consumer = access.named("catalog"), access.named("board")
    record = attachment()
    locator = base64.urlsafe_b64encode(
        UUID(actor["organization_id"]).bytes + UUID(owner.installation).bytes + UUID(record["target"]["lifetime"]).bytes
    ).decode()
    candidates = json.dumps({"target_locator": locator}).encode()
    sources = json.dumps(dict(
        owner_organization_plugin_id=owner.installation, target=record["target"], candidates=[dict(
            consumer_organization_plugin_id=consumer.installation, source=record["source"], relation="link",
            slot_id=record["slot"]["id"], slot_key=record["slot"]["key"], generation=record["generation"],
        )],
    )).encode()
    event = tokens.issue_delivery(
        recipient=owner.passport_id, release=owner.version_id, organization=UUID(actor["organization_id"]),
        code=f.ORG, generation="test", receiver="test",
    )
    for purpose, peer, body in (("candidates", None, candidates), ("sources", consumer, sources)):
        name = peer.name if peer else owner.name
        token = tokens.issue_reference_read(
            access=access, account=claims["sub"], session=claims["sid"], code=f.ORG, owner=owner, consumer=peer,
            body=body,
        )
        with receiver(world, name=name) as client:
            answer = request(client, token, purpose, body, name=name)
            assert answer.status_code == 200, answer.text
            assert answer.json()["scope"]["purpose"] == purpose
            assert not request(client, token, purpose, body + b" ", name=name).is_success
            for invalid in (original, event, service(world)):
                assert not request(client, invalid, purpose, body, name=name).is_success
            assert not exchange(world, original, purpose, body).is_success
            assert not exchange(world, token, TARGET).is_success
        with receiver(world, name=name, release=str(uuid4())) as wrong:
            assert not request(wrong, token, purpose, body, name=name).is_success
    f.advance(f.selected(world, "catalog"))
    with receiver(world, name="board") as stale:
        assert not request(stale, token, "sources", sources, name="board").is_success
