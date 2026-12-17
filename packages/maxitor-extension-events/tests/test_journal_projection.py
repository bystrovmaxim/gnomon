"""An independent approval grants one safe summary even with no public offer."""

import json
from datetime import timedelta

import pytest
from events_host import BIRCH, fact, service
from fixtures_events import BEGIN, copies, grant, observer


@pytest.mark.asyncio
async def test_metadata_requires_current_grant_organization_and_writer(database):
    db = await observer(database)
    try:
        generation = await grant(db)
        async with service(database) as client:
            early = {**fact(), "written_at": (BEGIN - timedelta(microseconds=1)).isoformat()}
            other = {**fact(), "organization_id": BIRCH}
            valid = {**fact(), "channel": "security", "written_at": BEGIN.isoformat()}
            private = {**fact(), "fields": {"password": "never"}}
            response = await client.submit([early, other, valid, private])
            assert response.status_code == 200, response.text
            assert response.json()["results"][-1]["status"] == "refused"
            for row in (early, other, private):
                assert not await copies(db, row)
            (copy,) = await copies(db, valid)
            assert copy["grant_generation"] == generation and copy["envelope_kind"] == "journal"
            body = json.loads(copy["body"])
            assert body["id"] == valid["id"] and body["channel"] == "security"
            assert "fields" not in body and "detail" not in body
            await db.execute("UPDATE organization_journal_grants SET ended_at=now() WHERE generation=$1", generation)
            later = fact()
            assert (await client.submit([later])).status_code == 200
            assert not await copies(db, later)
    finally:
        await db.close()
