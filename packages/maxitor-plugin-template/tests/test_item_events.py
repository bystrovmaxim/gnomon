"""Use the real tab-authorized adapter and collect the SDK's wire offers."""

import httpx
from fastapi.testclient import TestClient
from maxitor_notes.app import create_app
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from plugin_database import ATLAS
from plugin_issuer import KEYS, NOTES


def test_only_successful_item_changes_are_offered(dsn, issuer, monkeypatch):
    posted = []

    async def submit(self, rows):
        posted.extend(rows)
        return httpx.Response(200, json={"results": [{"id": r["id"], "status": "accepted"} for r in rows]})

    async def heartbeat(self, sample):
        return httpx.Response(200, json={"recorded": True})

    monkeypatch.setattr(IntakeClient, "submit", submit)
    monkeypatch.setattr(IntakeClient, "health", heartbeat)
    for key, value in {
        "MAXITOR_GATEWAY_URL": "http://127.0.0.1:3000",
        "MAXITOR_PLUGIN_SERVICE_KEY": "fixture",
        "MAXITOR_EVENTS_DEPLOYMENT": "a" * 64,
    }.items():
        monkeypatch.setenv(key, value)
    with TestClient(create_app(dsn, KEYS)) as client:
        client.headers.update(issuer.reader(NOTES))
        path = "/p/notes/api/atlas/items"
        made = client.post(path, json={"title": "Payments"})
        assert made.status_code == 200, made.text
        item = made.json()["item_id"]
        change = {"item_id": item, "title": "Billing", "base_moment": made.json()["changed_at"]}
        renamed = client.patch(path, json=change)
        assert renamed.status_code == 200, renamed.text
        assert client.patch(path, json={**change, "base_moment": renamed.json()["changed_at"]}).is_success
        assert client.patch(path, json={**change, "title": "Late"}).status_code == 409
    assert len(issuer.checks) == 4
    offers = [r for r in posted if r["event"] in ("ItemAddedEvent", "ItemRenamedEvent")]
    assert len(offers) == 2 and offers[0]["id"] != offers[1]["id"]
    assert all(r["organization_id"] == ATLAS and (r["channel"], r["level"]) == ("business", "info") for r in offers)
    assert offers[0]["fields"] == {"item_id": item, "title": "Payments"}
    assert offers[1]["fields"] == {"item_id": item, "old_title": "Payments", "new_title": "Billing"}
    assert all(r.get("metadata_only") for r in posted if r not in offers)
