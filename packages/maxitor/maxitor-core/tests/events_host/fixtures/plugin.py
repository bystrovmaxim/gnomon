"""Separate action machine for each plugin, with a signed fixture issuer and private tab."""

import json
import os
import sys
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from controls import Barrier
from fastapi.testclient import TestClient
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from plugin_database import ATLAS, BIRCH, sql
from plugin_issuer import INVITE, KEYS, NOTES, private_issuer


def notes(data, issuer, patch):
    from maxitor_notes.app import create_app
    from maxitor_notes.storage.notes_storage import NotesStorage

    offers = []
    dsn = data["dsn"]
    if data.get("pause"):
        lock = NotesStorage.lock_write_selection

        async def pause(store, organization):
            Barrier(data["pause"]).block()
            return await lock(store, organization)

        patch.setattr(NotesStorage, "lock_write_selection", pause)
    if data.get("write"):

        async def submit(_client, rows):
            if data.get("before_send"):
                gate = Barrier(data["before_send"])
                (gate.directory / "offer").write_text(rows[0]["id"])
                gate.block()
            offers.extend(rows)
            return httpx.Response(200, json=dict(results=[dict(id=r["id"], status="accepted") for r in rows]))

        async def health(_client, sample):
            return httpx.Response(200, json={"recorded": True})

        patch.setattr(IntakeClient, "submit", submit)
        patch.setattr(IntakeClient, "health", health)
        os.environ.update(
            MAXITOR_GATEWAY_URL="http://127.0.0.1:3000",
            MAXITOR_PLUGIN_SERVICE_KEY="fixture",
            MAXITOR_EVENTS_DEPLOYMENT="a" * 64,
        )
    with TestClient(create_app(dsn, KEYS)) as client:
        if data.get("write"):
            client.headers.update(issuer.reader(NOTES))
            path = "/p/notes/api/atlas/items"
            previous = data.get("previous")
            payload = dict(title=data["write"])
            if previous:
                payload.update(item_id=previous["item_id"], base_moment=previous["changed_at"])
            reply = (client.patch if previous else client.post)(path, json=payload)
            assert reply.status_code == 200 and len(issuer.checks) == 1
            if data.get("edit_note"):
                item = reply.json()["item_id"]
                notes = "/p/notes/api/atlas/notes"
                assert client.post(notes, json={"item_id": item, "body": "Original draft"}).is_success
                note = client.get(f"{path}/{item}/draft").json()["changes"][0]["note_id"]
                assert client.patch(notes, json={"item_id": item, "note_id": note, "body": "Edited draft"}).is_success
                return dict(item=item, note=note, account=issuer.account, offers=offers)
        else:
            path = "/p/notes/api/atlas" + INVITE
            row = data["row"]
            for wrong in (issuer.reader(NOTES), issuer.worker(NOTES, "birch", BIRCH)):
                assert client.post(path, json=row, headers=wrong).status_code in (401, 403, 404)
            reply = client.post(path, json=row, headers=issuer.worker(NOTES))
            assert reply.status_code == 200 and reply.json() == {"id": row["id"], "received": True}
            if data.get("committed"):
                Barrier(data["committed"]).block()
            return dict(
                reply=reply.json(),
                count=sql(dsn, "SELECT sum(accepted_count)::bigint FROM accepted_invitation_counts"),
                mark=sql(dsn, "SELECT saved_mark FROM event_receipt_marks"),
                receipts=sql(dsn, "SELECT array_agg(id::text) FROM handled_events"),
            )
    return dict(change=reply.json(), offers=[r for r in offers if r["event"] in ("ItemAddedEvent", "ItemRenamedEvent")])


def journal(data, issuer):
    from journal_support import BARS, ENTRIES, RANGE, send
    from maxitor_event_log.app import create_app

    issuer.grant = UUID(data["grant"])
    with TestClient(create_app(data["dsn"], KEYS)) as client:
        client.headers.update(issuer.reader())
        if data.get("row"):
            send(client, issuer, data["row"])
        entries = client.get(ENTRIES).json()["entries"]
        ids = [e["id"] for e in reversed(entries)]
        bars = [
            sum(b["added"] for b in client.get(BARS, params=dict(**RANGE, width=w)).json()["bars"])
            for w in (1, 60, 86400)
        ]
        assert bars == [len(ids)] * 3
        bookmark = []
        if len(entries) >= 2:
            past = client.get(ENTRIES, params={"at": entries[-2]["saved_at"]}).json()
            bookmark = [e["id"] for e in reversed(past["entries"])]
            assert bookmark == ids[:2]
        if data.get("revoke"):
            issuer.active = False
            denied = [
                (ENTRIES, {}),
                (BARS, dict(**RANGE, width=60)),
            ]
            for active in (False, True):
                issuer.active = active
                if active:
                    issuer.grant = uuid4()
                for path, params in denied:
                    assert client.get(path, params=params).status_code in (401, 403, 404)
            client.headers.update(issuer.reader())
            assert client.get(ENTRIES).json()["entries"] == entries
        return dict(
            entries=ids,
            bars=bars,
            bookmark=bookmark,
            writers=[e["writer"] for e in reversed(entries)],
            fields=[e.get("fields") for e in reversed(entries)],
        )


def stateless(data, issuer):
    from stateless.app import ID, RECEIVER, Snapshot, create_app

    organization = UUID(BIRCH if data.get("birch") else ATLAS)
    code = "birch" if data.get("birch") else "atlas"
    os.environ["OBSERVER_HOME"] = data["home"]
    assert not any(key.endswith(("_DSN", "DATABASE_URL")) for key in os.environ)
    token = issuer.tokens.issue_delivery(
        recipient=ID,
        release=issuer.release,
        organization=organization,
        authority=issuer.authority(str(organization)),
        code=code,
        generation=issuer.generation,
        receiver=RECEIVER,
        grant=None,
    )
    with TestClient(create_app(KEYS)) as client:
        result = client.post(
            "/p/stateless/api/" + code + RECEIVER, json=data["row"], headers={"authorization": "Bearer " + token}
        )
        assert result.status_code == 200 and result.json()["id"] == data["row"]["id"]
    return Snapshot(Path(data["home"]), organization).read()


def observer(data, issuer, patch):
    from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
    from notes_observer.app import create_app, observations, release
    from stateless.app import Snapshot

    async def jwks(_client, url):
        assert url == "https://core.invalid/jwks"
        return httpx.Response(200, json=issuer.tokens.jwks())

    patch.setattr(httpx.AsyncClient, "get", jwks)
    variant = data["variant"]
    path = "/events/item-renamed"
    token = issuer.tokens.issue_delivery(
        recipient=release(variant)["id"],
        release=issuer.release,
        organization=UUID(ATLAS),
        authority=issuer.authority(ATLAS),
        code="atlas",
        generation=issuer.generation,
        receiver=path,
        grant=None,
    )
    with TestClient(create_app(variant)) as client:
        response = client.post(
            "/p/notes_observer/api/atlas" + path, json=data["row"], headers={"authorization": "Bearer " + token}
        )
        assert response.status_code == 200 and response.json()["id"] == data["row"]["id"]
        (received,) = observations
        assert isinstance(received, ReceivedAnyEvent) == (variant != "original")
        assert received.model_dump(mode="json")["fields"] == data["row"]["fields"]
        saved = Snapshot(Path(data["home"]), UUID(ATLAS))
        saved.record(received)
        return saved.read()


if __name__ == "__main__":
    data = json.loads(sys.stdin.readline())
    with pytest.MonkeyPatch.context() as patch:
        server = private_issuer(patch, dsn=data.get("dsn"))
        result = {
            "notes": lambda: notes(data, server, patch),
            "observer": lambda: observer(data, server, patch),
            "journal": lambda: journal(data, server),
            "stateless": lambda: stateless(data, server),
        }[data["plugin"]]()
        print(json.dumps(result, default=str))
