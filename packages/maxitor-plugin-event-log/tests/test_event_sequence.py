"""The complete example uses one receipt, one result and one addition per original id."""

import pytest
from journal_support import BARS, ENTRIES, RANGE, send
from plugin_database import sql
from plugin_issuer import NOTES


@pytest.mark.parametrize("sequence", ["late"], indirect=True)
def test_core_only_then_enabled_writer(sequence, client, issuer):
    invite, task = sequence
    send(client, issuer, invite)
    assert [e["writer"] for e in client.get(ENTRIES).json()["entries"]] == ["core"]
    send(client, issuer, task)
    assert [e["writer"] for e in client.get(ENTRIES).json()["entries"]] == ["io.test.tasks", "core"]


@pytest.mark.parametrize("sequence", ["both"], indirect=True)
def test_four_ids_two_at_second_save_and_back_to_now(sequence, client, issuer, dsn):
    rows = sequence
    assert [row["writer"] for row in rows] == ["core", NOTES, NOTES, "io.test.tasks"]
    assert "fields" not in rows[0] and rows[3]["fields"] == {"task_id": "task-42"}
    send(client, issuer, rows[0])
    assert client.get(ENTRIES).json()["entries"][0]["writer"] == "core"
    send(client, issuer, rows[1])
    send(client, issuer, rows[1])
    bookmark = client.get(ENTRIES).json()["entries"][0]["saved_at"]
    for row in rows[2:]:
        send(client, issuer, row)
    for _ in range(2):
        past = client.get(ENTRIES, params={"at": bookmark}).json()["entries"]
        assert [e["id"] for e in past] == [r["id"] for r in reversed(rows[:2])]
        assert past[0]["fields"]["title"] == "Payments"
    now = client.get(ENTRIES).json()["entries"]
    assert [e["id"] for e in now] == [r["id"] for r in reversed(rows)]
    assert now[1]["fields"]["old_title"] == "Payments"
    assert now[2]["saved_at"] == bookmark
    for width in (1, 60, 86400):
        bars = client.get(BARS, params={**RANGE, "width": width}).json()["bars"]
        assert sum(b["added"] for b in bars) == 4
    assert sql(dsn, "SELECT count(*) FROM event_log_entries_versions") == 4
    assert sql(dsn, "SELECT count(*) FROM handled_events") == 1
