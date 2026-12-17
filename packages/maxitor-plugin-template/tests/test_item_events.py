"""Use the real tab-authorized adapter and collect the SDK's wire offers."""

from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from maxitor_notes.app import create_app
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from plugin_database import ATLAS
from plugin_issuer import KEYS, NOTES


@pytest.fixture
def recording_client(dsn, issuer, monkeypatch):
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
        yield client, posted


def test_only_successful_item_changes_are_offered(recording_client, issuer):
    client, posted = recording_client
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


def test_edit_names_the_editor_and_verifies_the_item(recording_client, issuer):
    client, posted = recording_client
    api = "/p/notes/api/atlas"
    item, other = [client.post(api + "/items", json={"title": title}).json()["item_id"] for title in ("Billing", "Plans")]
    assert client.post(api + "/notes", json={"item_id": item, "body": "Original"}).is_success
    note = client.get(f"{api}/items/{item}/draft").json()["changes"][0]["note_id"]
    assert client.post(api + "/revisions", json={"item_id": item, "title": "First", "comment": "First release"}).is_success
    author = issuer.account
    issuer.account = str(uuid4())
    client.headers.update(issuer.reader(NOTES))
    change = dict(item_id=item, note_id=note, base_revision=1, base_body="Original", body="Edited")
    assert client.patch(api + "/notes", json={**change, "item_id": other}).status_code == 404
    assert client.patch(api + "/notes", json=change).is_success
    (edited,) = [row["fields"] for row in posted if row["event"] == "NoteEditedEvent"]
    assert edited["editor_id"] == issuer.account != author
    assert edited["item_id"] == item and edited["note_id"] == note
    assert edited["item_title"] == "Billing"


def test_journal_sees_each_note_change_once_without_its_contents(recording_client, issuer):
    client, posted = recording_client
    api = "/p/notes/api/atlas"
    item = client.post(api + "/items", json={"title": "Payments"}).json()["item_id"]
    notes = api + "/notes"
    revisions = api + "/revisions"
    release = {"item_id": item, "title": "Private revision", "comment": "Private comment"}
    assert client.post(notes, json={"item_id": item, "body": ""}).status_code == 422
    assert client.post(notes, json={"item_id": item, "body": "First draft"}).is_success
    draft = client.get(f"{api}/items/{item}/draft").json()
    note = draft["changes"][0]["note_id"]
    edit = {"item_id": item, "note_id": note, "body": "Edited draft"}
    assert client.patch(notes, json=edit).is_success
    assert client.patch(notes, json=edit).is_success
    assert client.post(revisions, json=release).json()["number"] == 1
    assert client.post(revisions, json=release).status_code == 409
    edit.update(base_body="Edited draft", base_revision=1)
    assert client.patch(notes, json=edit).is_success
    assert client.patch(notes, json={**edit, "body": "Unpublished change"}).is_success
    assert client.delete(f"{api}/draft/{note}").is_success
    assert client.delete(f"{api}/draft/{note}").is_success
    remove = f"{notes}/{note}?item_id={item}&base_revision=1"
    assert client.delete(remove).is_success
    assert client.delete(remove).is_success
    assert client.post(revisions, json=release).json()["number"] == 2
    assert client.post(revisions + "/rollback", json={**release, "to_revision": 1}).json()["number"] == 3

    assert [entry["event"] for entry in posted] == [
        "ItemAddedEvent",
        "NoteAddedEvent",
        "NoteEditedEvent",
        "NotesPublishedEvent",
        "NoteEditedEvent",
        "NoteChangeRevertedEvent",
        "NoteDeletedEvent",
        "NotesPublishedEvent",
        "PublicationRolledBackEvent",
    ]
    assert len({entry["id"] for entry in posted}) == len(posted)
    _check_note_payloads(posted[1:], item, note, issuer.account)


def _check_note_payloads(entries, item, note, editor):
    for entry in entries:
        assert entry["organization_id"] == ATLAS
        assert (entry["channel"], entry["level"]) == ("business", "info")
        if entry["event"] == "NoteEditedEvent":
            assert entry["fields"] == {
                "item_id": item, "item_title": "Payments", "note_id": note,
                "editor_id": editor, "editor_name": "Admin",
            }
            continue
        assert entry["metadata_only"] is True
        assert set(entry) == {"id", "written_at", "organization_id", "channel", "level", "event", "metadata_only"}
