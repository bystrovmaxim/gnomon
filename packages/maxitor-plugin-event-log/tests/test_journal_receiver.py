"""Only reviewed metadata is committed, including on redelivery."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from journal_support import ENTRIES, RECEIVE, event, send
from plugin_database import BIRCH, sql
from plugin_issuer import NOTES


def test_authority_and_rollback(dsn, client, issuer):
    row = event(1)
    assert client.post(RECEIVE, json=row).status_code in (401, 403, 404)
    assert client.post(RECEIVE, json=row, headers=issuer.worker(code="birch", org=BIRCH)).status_code in (401, 403, 404)
    headers = issuer.worker()
    for bad in (
        {"organization_id": BIRCH},
        {"fields": {"email": "private"}},
        {
            "writer": NOTES,
            "event": "ItemAddedEvent",
            "channel": "security",
            "detail": {"item_id": str(uuid4()), "title": "private"},
        },
        {"detail": {"item_id": str(uuid4()), "title": "private"}},
    ):
        assert client.post(RECEIVE, json={**row, **bad}, headers=headers).status_code == 422
    issuer.active = False
    assert client.post(RECEIVE, json=row, headers=headers).status_code in (401, 403, 404)
    issuer.active = True
    sql(dsn, "ALTER TABLE event_log_entries ADD CONSTRAINT refuse CHECK(queue_position=0)")
    assert client.post(RECEIVE, json=row, headers=headers).status_code >= 500
    assert sql(dsn, "SELECT count(*) FROM handled_events") == 0
    sql(dsn, "ALTER TABLE event_log_entries DROP CONSTRAINT refuse")
    send(client, issuer, row)
    assert sql(dsn, "SELECT count(*) FROM event_log_entries_versions") == 1


def test_new_writer_keeps_all_fields_separate_from_authoritative_metadata(client, issuer):
    fields = {
        "amount": 0, "paid": False, "category": None, "tags": ["<b>literal</b>", "", None],
        "nested": {"id": "inner", "active": True}, "writer": "different", "event": "Other",
    }
    row = event(1, writer="com.vendor.invoices", event="InvoiceReceivedEvent", fields=fields)
    send(client, issuer, row)
    send(client, issuer, row)
    (entry,) = client.get(ENTRIES).json()["entries"]
    assert entry["writer"] == row["writer"] and entry["event"] == row["event"]
    assert entry["fields"] == fields
    at = client.get(ENTRIES, params={"at": entry["saved_at"]}).json()["entries"]
    assert at == [entry]


def test_concurrent_duplicate_and_retired_receipt(dsn, client, issuer):
    row = event(1, writer="io.test.tasks", event="FutureFact", channel="security")
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: send(client, issuer, row), range(2)))
    sent = event(
        2,
        writer=NOTES,
        event="ItemAddedEvent",
        written_at="2022-01-01T00:00:00.000000Z",
        fields={"item_id": str(uuid4()), "title": "Payments"},
    )
    send(client, issuer, sent)
    send(client, issuer, row)
    entries = client.get(ENTRIES).json()["entries"]
    assert [e["id"] for e in entries] == [sent["id"], row["id"]]
    assert not entries[1].get("fields") and entries[0]["fields"]["title"] == "Payments"
    assert entries[0]["saved_at"] > entries[1]["saved_at"]
    assert sql(dsn, "SELECT count(*) FROM event_log_entries_versions WHERE author_id IS NULL") == 2
    assert sql(dsn, "SELECT count(*) FROM handled_events") == 1


def test_original_approval_cannot_write_after_same_version_reinstallation(dsn, client, issuer):
    headers = issuer.worker()
    sql(dsn, "UPDATE active_writers SET installation_id=$1 WHERE organization_id=$2", uuid4(), issuer.organization)
    response = client.post(RECEIVE, json=event(1), headers=headers)
    assert response.status_code in (401, 403, 404)
    for table in ("event_receipt_marks", "handled_events", "event_log_entries", "event_log_entries_versions"):
        assert sql(dsn, f"SELECT count(*) FROM {table}") == 0
