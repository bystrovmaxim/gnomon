"""A signed, retried invitation affects only the service counter of its own organization."""

from uuid import uuid4

from fastapi.testclient import TestClient
from maxitor_notes.app import create_app
from maxitor_plugin_sdk.events.identity import identity
from plugin_database import ATLAS, BIRCH, sql
from plugin_issuer import INVITE, KEYS, NOTES


def invitation(position):
    key, stamp = identity()
    return dict(
        id=key,
        channel="business",
        level="info",
        writer="core",
        event="InvitationAcceptedEvent",
        envelope_kind="named",
        position=position,
        acknowledged_mark=position,
        written_at=stamp,
        fields=dict(
            organization_id=ATLAS,
            account_id=str(uuid4()),
            invitation_id=str(uuid4()),
            user_id=str(uuid4()),
            is_admin=False,
        ),
    )


def test_delivery_counts_once_after_rollback_and_receipt_cleanup(dsn, issuer):
    url = "/p/notes/api/atlas" + INVITE
    a, b = invitation(1), invitation(2)

    def count(org):
        return sql(
            dsn,
            "SELECT coalesce(sum(accepted_count),0) FROM accepted_invitation_counts WHERE organization_id=$1 AND id=$1",
            org,
        )

    with TestClient(create_app(dsn, KEYS), raise_server_exceptions=False) as client:
        worker = issuer.worker(NOTES)
        for headers in [issuer.reader(NOTES), issuer.worker(NOTES, "birch", BIRCH)]:
            assert client.post(url, json=a, headers=headers).status_code in (401, 403, 404)

        def deliver(row):
            return client.post(url, json=row, headers=worker)

        assert deliver({**a, "fields": {**a["fields"], "organization_id": BIRCH}}).status_code in (403, 404, 422)
        assert deliver({**a, "event": "OtherEvent"}).status_code in (403, 404, 422)
        sql(dsn, "ALTER TABLE accepted_invitation_counts ADD CONSTRAINT abort CHECK (accepted_count=0)")
        assert deliver(a).status_code >= 500
        assert not count(ATLAS) and not sql(dsn, "SELECT count(*) FROM handled_events")
        sql(dsn, "ALTER TABLE accepted_invitation_counts DROP CONSTRAINT abort")
        for row, expected in [(a, 1), (a, 1), (b, 2), (a, 2)]:
            reply = deliver(row)
            assert reply.status_code == 200, reply.text
            assert reply.json() == {"id": row["id"], "received": True}
            assert count(ATLAS) == expected and count(BIRCH) == 0
    assert sql(dsn, "SELECT saved_mark FROM event_receipt_marks") == 2
    assert sql(dsn, "SELECT id::text FROM handled_events") == b["id"]
    assert not sql(dsn, "SELECT (SELECT count(*) FROM note)+(SELECT count(*) FROM item)")
    assert (
        sql(dsn, "SELECT count(*) FROM information_schema.columns WHERE table_name='accepted_invitation_counts'") == 5
    )
