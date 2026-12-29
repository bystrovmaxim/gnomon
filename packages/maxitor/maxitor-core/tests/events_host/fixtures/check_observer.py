"""Check the two publication contracts without importing the sender."""

import json
import sys
import tomllib
from copy import deepcopy
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from maxitor_plugin_sdk.events.contract_changes import project_payload
from maxitor_plugin_sdk.events.projection import project
from maxitor_plugin_sdk.events.release import Release
from maxitor_plugin_sdk.events.subscription import check_subscriptions, select_input


def required():
    from notes_observer.app import VERSIONS, Renamed, contract, release

    path = Path(__file__).resolve().parents[5] / "maxitor-plugin-template/graph.json"
    version = tomllib.loads(path.with_name("pyproject.toml").read_text())["project"]["version"]
    notes = project(json.loads(path.read_bytes()), version)
    writer = notes["producer"]
    event = writer + ":ItemRenamedEvent"
    future = deepcopy(notes)
    future["version"] = "0.20.0"
    for collection in ("catalog", "events"):
        future[collection][event]["payload"]["properties"]["revision"] = {"type": "integer"}
    releases = (Release.of(notes, "a" * 64), Release.of(future, "b" * 64))
    data = {"item_id": "7", "old_title": "Payments", "new_title": "Billing", "revision": 8}
    for variant in VERSIONS:
        passport = release(variant)
        receivers = contract(variant)["receivers"]
        check_subscriptions(passport, receivers, releases)
        rules = passport["events"]["receives"]
        choice = select_input(rules, writer, "ItemRenamedEvent", "business", "info")
        if variant == "drop":
            assert choice is None
            continue
        mixed = variant in ("mixed", "reverse")
        assert choice == ("/events/item-renamed", "any" if mixed else "named")
        if mixed:
            assert len(rules) == 2 and len(receivers) == 1
        actual = project_payload(
            data, future["events"][event]["payload"], None if mixed else Renamed.model_json_schema()
        )
        assert actual == data if mixed else actual == {k: v for k, v in data.items() if k != "revision"}
    assert not any(module.startswith("maxitor_notes") for module in sys.modules)
    print(json.dumps(sorted(VERSIONS)))


def _delivery(rule, position, payloads):
    wildcard = rule["events"] == "any"
    name = "ItemAddedEvent" if wildcard else rule["events"][0]
    return dict(
        id=f"01938901-6f00-7aaa-ba00-{position:012d}",
        writer=rule["from"],
        event=name,
        channel="business",
        level="info",
        position=position,
        acknowledged_mark=position,
        written_at="2026-01-03T12:00:00Z",
        envelope_kind="any" if wildcard else "named",
        fields=payloads[name],
    )


def _rollback(client, path, headers, row, dsn):
    from optional_observer.storage import ObservationStorage
    from plugin_database import sql

    original = ObservationStorage.increment

    async def fail_after_increment(store, organization):
        await original(store, organization)
        raise RuntimeError("simulated rollback")

    with pytest.MonkeyPatch.context() as failure:
        failure.setattr(ObservationStorage, "increment", fail_after_increment)
        assert not client.post(path, headers=headers, json=row).is_success
    for table in ("observation_counts", "observation_counts_versions", "handled_events", "event_receipt_marks"):
        assert sql(dsn, "SELECT count(*) FROM " + table) == 0


def optional(variant):
    """Run the unpacked release with genuine signed reader and worker credentials."""
    from optional_observer.app import PASSPORT, create_app
    from plugin_database import ATLAS, BIRCH, sql
    from plugin_issuer import KEYS, private_issuer

    dsn = sys.stdin.read()
    recipient = PASSPORT["id"]
    payloads = {
        "ItemAddedEvent": {"item_id": "7", "title": "Payments"},
        "ItemRenamedEvent": {"item_id": "7", "old_title": "Payments", "new_title": "Billing"},
        "InvitationAcceptedEvent": {
            "organization_id": ATLAS,
            "account_id": str(uuid4()),
            "invitation_id": str(uuid4()),
            "user_id": str(uuid4()),
            "is_admin": False,
        },
    }
    link = "/p/optional_observer/api/atlas"

    with pytest.MonkeyPatch.context() as patch:
        issuer = private_issuer(patch, dsn=dsn)

        def worker(receiver, *, code="atlas", organization=ATLAS):
            token = issuer.tokens.issue_delivery(
                recipient=recipient,
                release=issuer.release,
                code=code,
                organization=UUID(organization),
                authority=issuer.authority(organization),
                generation=issuer.generation,
                receiver=receiver,
                grant=None,
            )
            return {"authorization": "Bearer " + token}

        rules = PASSPORT["events"]["receives"]
        assert len(rules) == {"standalone": 2, "mixed": 4, "wildcard": 3}[variant]
        with TestClient(create_app(dsn, KEYS), raise_server_exceptions=False) as client:
            reader = issuer.reader(recipient)
            assert client.get(link + "/result", headers=reader).json() == {"count": 0}
            for position, rule in enumerate(rules, start=1):
                path = rule["receiver"]
                row = _delivery(rule, position, payloads)
                if position == 1:
                    _rollback(client, link + path, worker(path), row, dsn)
                for wrong in (reader, worker("/events/unrelated"), worker(path, code="birch", organization=BIRCH)):
                    refused = client.post(link + path, headers=wrong, json=row)
                    assert refused.status_code in (401, 403, 404), refused.text
                # A lost reply must lead to the same acknowledgement and no second effect.
                for _ in range(2):
                    response = client.post(link + path, headers=worker(path), json=row)
                    assert response.status_code == 200, response.text
                    assert response.json() == {"id": row["id"], "received": True}
                assert client.get(link + "/result", headers=reader).json() == {"count": position}
                assert sql(dsn, "SELECT saved_mark FROM event_receipt_marks") == position
                assert sql(dsn, "SELECT array_agg(id::text) FROM handled_events") == [row["id"]]
            birch = link.replace("atlas", "birch") + "/result"
            assert client.get(birch, headers=issuer.reader(recipient, code="birch")).json() == {"count": 0}
            assert client.get(birch, headers=reader).status_code in (401, 403, 404)
            assert sql(dsn, "SELECT count(*) FROM observation_counts_versions") == len(rules)
            late = worker(rules[0]["receiver"])
            sql(dsn, "UPDATE active_writers SET installation_id=$1 WHERE organization_id=$2", uuid4(), UUID(ATLAS))
            delivery = _delivery(rules[0], len(rules) + 1, payloads)
            assert not client.post(link + rules[0]["receiver"], headers=late, json=delivery).is_success
            assert sql(dsn, "SELECT saved_mark FROM event_receipt_marks") == len(rules)
        with TestClient(create_app(dsn, KEYS)) as restarted:
            result = restarted.get(link + "/result", headers=issuer.reader(recipient)).json()
            assert result == {"count": len(rules)}
            print(json.dumps(result))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--optional"]:
        optional(sys.argv[2])
    else:
        required()
