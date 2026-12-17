"""Validate the journal responses against the unmodified SDK history contract."""

import json
from pathlib import Path
from uuid import uuid4

import jsonschema
import maxitor_plugin_sdk
from journal_support import BARS, ENTRIES, HISTORY, RANGE, event, send
from plugin_database import BIRCH
from plugin_issuer import NOTES


def response(client, url, kind, **params):
    result = client.get(url, params=params)
    assert result.status_code == 200, result.text
    contract = json.loads((Path(maxitor_plugin_sdk.__file__).parent / "schemas/history-2.schema.json").read_text())
    jsonschema.validate(result.json(), {"$ref": "#/$defs/" + kind, "$defs": contract["$defs"]})
    return result.json()


def test_journal_does_not_register_milestones_or_cards(client, issuer):
    row = event(1)
    send(client, issuer, row)
    assert client.get(HISTORY + "list_event_milestones", params=RANGE).status_code == 404
    assert client.get(HISTORY + "event_milestone_card", params={"id": row["id"]}).status_code == 404


def test_ranges_and_scoped_paging(client, issuer):
    issuer.gaps = ["org.legacy"]
    empty = client.get(ENTRIES).json()
    assert empty["entries"] == [] and empty["gaps"] == issuer.gaps
    rows = [
        event(i, writer=NOTES, event="ItemAddedEvent", fields={"item_id": str(uuid4()), "title": "<b>title & text</b>"})
        for i in range(1, 6)
    ]
    for row in rows:
        send(client, issuer, row)
    first = client.get(ENTRIES, params={"limit": 2}).json()
    assert len(first["entries"]) == 2 and first["cursor"]
    second = client.get(ENTRIES, params={"limit": 2, "cursor": first["cursor"]}).json()
    assert [e["position"] for e in first["entries"] + second["entries"]] == [5, 4, 3, 2]
    saved = client.get(ENTRIES).json()["entries"][::-1]
    assert [e["id"] for e in saved] == [r["id"] for r in rows]
    assert saved[0]["fields"]["title"] == "<b>title & text</b>"
    start, end = saved[0]["saved_at"], saved[2]["saved_at"]
    interval = dict(from_at=start, to_at=end)
    assert client.get(ENTRIES, params={"at": end}).json()["entries"] == saved[:3][::-1]
    other = client.get(ENTRIES.replace("atlas", "birch"), headers=issuer.reader(code="birch", org=BIRCH))
    assert other.status_code == 200 and other.json()["entries"] == []
    for width in (1, 2592000):
        bars = response(client, BARS, "bars", **interval, width=width)["bars"]
        assert sum(b["added"] for b in bars) == 2
        assert all(b["changed"] == b["removed"] == 0 for b in bars)
    for width in (0, 2592001):
        assert client.get(BARS, params={**interval, "width": width}).status_code == 422
    for extra in ({"at": start}, {"cursor": "tampered"}):
        assert client.get(ENTRIES, params={"cursor": first["cursor"], **extra}).status_code in (404, 422)
    issuer.grant = uuid4()
    assert client.get(ENTRIES, headers=issuer.reader(), params={"cursor": first["cursor"]}).status_code in (404, 422)


def test_all_read_paths_fail_closed(client, issuer):
    row = event(1)
    send(client, issuer, row)
    for path, params in [(ENTRIES, {}), (BARS, {**RANGE, "width": 60})]:
        issuer.active = True
        for headers in [issuer.reader(roles=["member"]), issuer.worker(), issuer.reader(code="birch")]:
            assert client.get(path, headers=headers, params=params).status_code in (401, 403, 404)
        issuer.active = False
        denied = client.get(path, params=params)
        assert denied.status_code in (401, 403, 404) and row["id"] not in denied.text
