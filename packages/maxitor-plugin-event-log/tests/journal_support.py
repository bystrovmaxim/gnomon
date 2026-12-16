"""Test vocabulary for the journal's actual HTTP endpoints."""

from maxitor_plugin_sdk.events.identity import identity
from maxitor_plugin_sdk.events.journal_policy import PATH

BASE = "/p/event_log/api/atlas"
RECEIVE = BASE + PATH
ENTRIES = BASE + "/entries"
HISTORY = BASE + "/history/"
BARS = HISTORY + "event_log_bars"
POINTS = HISTORY + "list_event_milestones"
CARD = HISTORY + "event_milestone_card"
RANGE = dict(from_at="2020-01-01T00:00:00.000000Z", to_at="2090-01-01T00:00:00.000000Z")


def event(position, **changes):
    key, stamp = identity()
    return {
        **dict(
            id=key,
            position=position,
            acknowledged_mark=position,
            writer="core",
            event="InvitationAcceptedEvent",
            written_at=stamp,
            channel="business",
            level="info",
        ),
        **changes,
    }


def send(client, issuer, row):
    result = client.post(RECEIVE, json=row, headers=issuer.worker())
    assert result.status_code == 200, result.text
    assert result.json() == {"id": row["id"], "received": True}
