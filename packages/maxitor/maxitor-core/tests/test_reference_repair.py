"""Operator consent, private discovery and recovery through authenticated core routes."""

import json
import logging
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from maxitor.core.plugins.gateways.reference_read_gateway import ReferenceReadGateway
from maxitor.core.storage.reference_operator_storage import ReferenceOperatorStorage

from tests.optional_fixture import BASE, advance, issued, selected
from tests.test_plugins_marketplace import _bound
from tests.test_reference_gateway import service
from tests.test_reference_preview import _references

ROOT = "/api/v1/plugins/references/"


@pytest.mark.parametrize("role", ["service", "member"])
def test_discovery_only_exposes_reviewed_direct_installations(role):
    w = _references(True)
    token = service(w) if role == "service" else issued(w)
    headers = {"Authorization": "Bearer " + token}
    url = BASE + "reference-provider"
    request = {"organization": "atlas"}
    consumer = selected(w, "board")
    owner = selected(w, "catalog")
    result = w.client.post(url, headers=headers, json=request)
    assert result.is_success, result.text
    assert result.json()["organization_id"] == consumer["organization_id"]
    assert result.json()["consumer_organization_plugin_id"] == consumer["id"]
    assert not result.json().get("owner")
    request["provider_id"] = "org.catalog"
    reply = w.client.post(url, headers=headers, json=request)
    assert reply.is_success, reply.text
    assert reply.json()["owner"] == "catalog"
    assert reply.json()["owner_organization_plugin_id"] == owner["id"]
    for change in ({"provider_id": "org.unrelated"}, {"organization": "birch"}):
        assert w.client.post(url, headers=headers, json={**request, **change}).status_code in (401, 404)
    owner["state"] = "disabled"
    assert w.client.post(url, headers=headers, json=request).status_code in (401, 404)


def test_operator_policy_is_scoped_and_default_deny():
    org, account = uuid4(), uuid4()
    assert not ReferenceOperatorStorage("").allows(org, account, "inspect")
    policy = ReferenceOperatorStorage(f"{org}/{account}/inspect,{org}/{account}/retry")
    assert policy.allows(org, account, "inspect")
    assert policy.allows(org, account, "retry")
    assert not policy.allows(org, account, "repair")
    assert not policy.allows(uuid4(), account, "inspect")
    assert not policy.allows(org, uuid4(), "inspect")
    for invalid in ("*/*/repair", f"{org}/{account}/anything", f"{org}/installer/inspect"):
        with pytest.raises(ValueError):
            ReferenceOperatorStorage(invalid)


@pytest.mark.parametrize("case", ["allowed", "inspection_only", "service", "installer", "different_org", "no_tab",
                                  "missing", "live", "moved", "stale", "unavailable", "retry", "altered", "lost_reply"])
def test_a_review_never_unlocks_by_itself(monkeypatch, case, caplog):
    caplog.set_level(logging.INFO, logger="maxitor.references.interventions")
    w = _references(True)
    owner = selected(w, "catalog")
    consumer = selected(w, "board")
    tenant = UUID(owner["organization_id"])
    tab = _bound(w)
    operation, generation = str(uuid4()), str(uuid4())
    time = datetime.now(UTC).isoformat()
    calls = []

    def allowed(self, organization, account, permission):
        return organization == tenant and case != "different_org" and (permission == "inspect" or case != "inspection_only")

    async def query(self, address, path, token, body):
        assert token and address.startswith("http://127.0.0.1:")
        request = json.loads(body)
        route = path.rsplit("/", 1)[-1]
        calls.append(route)
        if route == "pending":
            assert request["owner_organization_plugin_id"] == owner["id"]
            return json.dumps(dict(records=[dict(
                consumer_organization_plugin_id=consumer["id"], generation=generation,
                operation_id=operation, attempted_at=time,
            )])).encode()
        assert request["consumer_organization_plugin_id"] == consumer["id"]
        if case == "unavailable":
            return None
        assert request["generation"] == generation and request["operation_id"] == operation
        if route == "evidence":
            if case == "moved":
                advance(consumer)
            return json.dumps(dict(outcome=case if case in {"live", "missing"} else "cancelled")).encode()
        if route == "reschedule":
            return b'{"outcome":"scheduled"}'
        assert route == "redeliver" and request["ticket"] and request["reason"] == "Cancelled edit"
        if case == "lost_reply" and calls.count("redeliver") == 1:
            return None
        return json.dumps(dict(outcome="repaired", recorded_at=time)).encode()

    monkeypatch.setattr(ReferenceOperatorStorage, "allows", allowed)
    monkeypatch.setattr(ReferenceReadGateway, "query", query)
    select = dict(organization="atlas", installation=owner["id"])
    if case in {"service", "installer"}:
        bearer = service(w) if case == "service" else "installer"
        w.client.cookies.clear()
        assert w.client.get(ROOT + "operations", params=select, headers={"Authorization": "Bearer " + bearer}).status_code in (401, 403)
        assert not calls
        return
    response = w.client.get(ROOT + "operations", params=select)
    if case == "different_org":
        assert response.status_code == 403 and not calls
        return
    assert response.status_code == 200, response.text
    row = response.json()["operations"][0]
    assert row["decision"] == "unknown" and row["consumer"] == "board"
    assert response.json()["can_repair"] == (case != "inspection_only")
    if case != "retry":
        response = w.client.get(ROOT + "operations", params={**select, "operation_id": operation, "generation": generation})
        if case in {"moved", "unavailable"}:
            assert response.status_code == (409 if case == "moved" else 503), response.text
            return
        assert response.is_success, response.text
        row = response.json()["operations"][0]
        assert row["decision"] == (case if case in ("missing", "live") else "cancelled")
    body = {field: row[field] for field in ("generation", "operation_id", "attempt_id", "observed", "review")}
    body.update(code="atlas", installation=owner["id"])
    route = "retry" if case == "retry" else "repair"
    if route == "repair":
        body["reason"] = "Cancelled edit"
    if case == "altered":
        body["generation"] = str(uuid4())
    if case == "stale":
        advance(consumer)
    if case == "no_tab":
        w.client.event_hooks["request"].remove(w._bind_organization_write)
    response = w.client.post(ROOT + route, json=body, headers=tab if case != "no_tab" else {})
    if case == "lost_reply":
        assert response.status_code == 503
        response = w.client.post(ROOT + route, json=body, headers=tab)
    if case != "no_tab":
        records = [json.loads(entry.getMessage()) for entry in caplog.records if entry.name == "maxitor.references.interventions"]
        expected = {
            "allowed": ["repaired"], "retry": ["scheduled"], "lost_reply": ["unavailable", "repaired"],
        }.get(case, ["refused"])
        assert [record["outcome"] for record in records] == expected
        for record in records:
            assert record["attempt_id"] == body["attempt_id"] and record["command"] == route
            assert record["generation"] == body["generation"] and record["operation_id"] == operation
            assert record["installation"] == owner["id"] and record["organization"] == str(tenant)
            assert UUID(record["account"]) and datetime.fromisoformat(record["recorded_at"]).tzinfo
            assert record["reason"] and "Cancelled edit" not in json.dumps(record) and body["review"] not in json.dumps(record)
    if case in ("inspection_only", "no_tab"):
        assert response.status_code == 403 and "redeliver" not in calls
    elif case == "retry":
        assert response.json()["outcome"] == "scheduled" and "reschedule" in calls
    elif case in ("allowed", "lost_reply"):
        assert response.status_code == 200, response.text
        assert response.json()["outcome"] == "repaired"
        assert response.json()["audit"]["reason"] == "Cancelled edit"
        assert "redeliver" in calls
    else:
        assert response.status_code == 409, response.text
        assert "redeliver" not in calls


async def test_internal_operator_reads_and_service_repair_require_distinct_credentials(monkeypatch):
    from maxitor.core.plugins.actions.read_plugin_access_action import AccessParams, ReadPluginAccessAction
    from maxitor.core.plugins.delegation_guard import DelegationGuard
    from maxitor.core.plugins.plugin_tokens import PluginTokensController
    from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper

    from aoa.action_machine.auth import GuestRole
    from aoa.action_machine.context import Context, UserInfo
    from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
    from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
    from tests.test_reference_gateway import attachment, exchange, receiver, request

    world = _references(True)

    def verify(guard, credential, payload):
        return world.client.post(BASE + "delegation/check", json=payload, headers={"authorization": credential}).status_code

    monkeypatch.setattr(DelegationGuard, "verify", verify)
    original = issued(world)
    backend = service(world)
    tokens = PluginTokensController(world.gateway_key)
    claims = tokens.read(original)
    actor = world.storage.tables['"user"'][0]
    access = await ActionProductMachine(graph_coordinator=create_node_graph_coordinator()).run(
        Context(user=UserInfo(user_id="guest", roles=(GuestRole,))), ReadPluginAccessAction(),
        AccessParams(organization=actor["organization_id"], account=actor["account_id"]),
        {REGISTRY: PluginRegistryStorageWrapper(world.plugins)},
    )
    owner, consumer = access.named("catalog"), access.named("board")
    item = attachment()
    item["relation"] = "attachment"
    intent = dict(
        operation_id=item["operation_id"], generation=item["generation"], actor_id=claims["sub"],
        attempt_id=str(uuid4()), reason="Recover cancellation", expires=int(datetime.now(UTC).timestamp()) + 60,
    )
    intent["ticket"] = tokens.repair_ticket(
        access, owner, consumer, UUID(intent["operation_id"]), UUID(intent["generation"]),
        UUID(intent["actor_id"]), UUID(intent["attempt_id"]), intent["reason"], intent["expires"],
    )
    for action in ("pending", "evidence", "reschedule", "redeliver"):
        peer = consumer if action != "pending" else None
        name = peer.name if peer else owner.name
        payload = dict(owner_organization_plugin_id=owner.installation, action=action)
        if peer:
            payload.update(consumer_organization_plugin_id=consumer.installation, generation=item["generation"], operation_id=item["operation_id"])
        if action == "redeliver":
            payload.update(intent)
        raw = json.dumps(payload).encode()
        token = tokens.issue_reference_read(
            access=access, account=claims["sub"], session=claims["sid"], code="atlas", owner=owner,
            consumer=peer, body=raw, purpose=action,
        )
        with receiver(world, name=name) as client:
            answer = request(client, token, action, raw, name=name)
            assert answer.status_code == 200, (action, answer.text)
            assert not request(client, token, action, raw + b" ", name=name).is_success
            assert not request(client, backend, action, raw, name=name).is_success
    proof = {**item, **intent, "outcome": "cancelled", "resulting_slot_version": None, "originating_operation_id": item["operation_id"]}
    raw = json.dumps(proof).encode()
    assert not exchange(world, original, "repair", raw).is_success
    for key in ("attempt_id", "actor_id", "generation", "reason", "ticket"):
        changed = dict(proof)
        changed[key] = "0" * 64 if key == "ticket" else str(uuid4())
        assert not exchange(world, backend, "repair", json.dumps(changed).encode()).is_success
    delegated = exchange(world, backend, "repair", raw)
    assert delegated.is_success, delegated.text
    with receiver(world) as client:
        result = request(client, delegated.json()["token"], "repair", raw)
        assert result.is_success, result.text
        assert result.json()["scope"]["purpose"] == "repair"
