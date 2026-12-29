"""Follow the exact plugin gateway request from exchange to the receiver's verified action context."""

import base64
import json
from uuid import UUID, uuid4

import pytest
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.presence.following import Following

from tests import optional_fixture as f
from tests.reference_gateway_fixture import attachment, exchange, receiver, reference_access, request, service
from tests.reference_gateway_fixture import world as world
from tests.test_optional_access import grant_journal
from tests.test_presence import join

TARGET = "targets/item?key=team%2F7&source=card&relation=link"


def test_exact_query_is_bound_and_decoded_only_once(world):
    original = f.issued(world)
    with receiver(world) as client:
        # A literal percent escape in a key must survive exactly one round of decoding.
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
        # Replay the previously valid token after this tab becomes read-only through Follow.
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
    access = await reference_access(world, actor)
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


def test_delegation_binds_each_recipient_to_its_uninterrupted_enabled_period(world):
    from maxitor_plugin_sdk.installation_authority import InstallationAuthority

    from tests.test_plugin_availability import ask

    tokens = PluginTokensController(world.gateway_key)
    owner = f.selected(world, "catalog")
    consumer = f.selected(world, "board")
    # Upgrading an enabled installation changes the selection proof but keeps the original enabled period.
    f.advance(owner)
    f.advance(consumer)
    member = f.issued(world, tab=join(world, f.ORG), tab_revision=0)
    backend = service(world)
    for token, row in (
        (member, consumer), (backend, consumer), (exchange(world, member, TARGET).json()["token"], owner),
        (f.exchange(world, backend).json()["token"], owner),
    ):
        claims = tokens.read(token)
        assert InstallationAuthority.from_claims(claims) == InstallationAuthority(
            organization_id=UUID(row["organization_id"]), installation_id=UUID(row["id"]),
            release=UUID(row["plugin_version_id"]), enabled_since=row["created_at"],
        )
    with receiver(world) as client:
        scoped = exchange(world, member, TARGET).json()["token"]
        assert request(client, scoped, TARGET).is_success
        owner["state"] = "removing"
        assert not request(client, scoped, TARGET).is_success
        owner["state"] = "removed"
        world.plugins.tables["organization_plugin"].append(dict(owner, state="enabled", id=str(uuid4())))
        assert not request(client, scoped, TARGET).is_success
        assert not exchange(world, member, TARGET).is_success
        assert not f.exchange(world, backend).is_success
        assert ask(world, member).status_code == ask(world, backend).status_code == 401
        fresh = exchange(world, f.issued(world), TARGET).json()["token"]
        assert request(client, fresh, TARGET).is_success


@pytest.mark.parametrize("field", ["organization_id", "installation_id", "release", "enabled_since"])
def test_gateway_rejects_missing_or_inconsistent_signed_recipient_claims(world, field):
    import jwt

    from tests.test_plugin_availability import ask

    tokens = PluginTokensController(world.gateway_key)
    original = f.issued(world)
    delegated = f.exchange(world, original).json()["token"]
    for token in (original, delegated):
        claims = tokens.read(token)
        for value in (None, "2024-01-01T10:00:00Z" if field == "enabled_since" else str(uuid4())):
            if value is None:
                claims.pop(field, None)
            else:
                claims[field] = value
            invalid = jwt.encode(claims, world.gateway_key, algorithm="EdDSA", headers={"kid": tokens.kid})
            if token == original:
                assert ask(world, invalid).status_code == 401
                assert f.exchange(world, invalid).status_code == 401
            else:
                assert f.replay(world, invalid).status_code == 401
