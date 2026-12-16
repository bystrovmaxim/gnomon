"""Verify storage-backed process revocation at issuance and on every signed request."""

from hashlib import sha256
from uuid import uuid4

import httpx
import pytest
from events_host import SERVICE, fact, service
from fixtures_events import observer


@pytest.mark.parametrize("process", ["installer", "runner", "worker"])
async def test_revocation_survives_restart_until_rotation(database, process):
    db = await observer(database)
    key = str(uuid4())
    digest = sha256(key.encode()).hexdigest()
    try:
        async with service(database, credentials={process: digest}, service_key=key) as client:
            assert (await client.submit([fact()])).json()["results"][0]["reason"] == "undeclared_event"
            assert await db.fetchval("SELECT key_hash FROM event_service_keys WHERE process_name=$1", process) == digest
            await db.execute("UPDATE event_service_keys SET revoked_at=now() WHERE process_name=$1", process)
            result = await client.submit([fact()])
            assert result.status_code == 401
            assert all(value not in result.text for value in (key, digest))
        async with service(database, credentials={process: digest}, service_key=key) as client:
            with pytest.raises(httpx.HTTPStatusError) as refused:
                await client.submit([fact()])
            assert refused.value.response.status_code == 401
        replacement = str(uuid4())
        rotated = sha256(replacement.encode()).hexdigest()
        async with service(database, credentials={process: rotated}, service_key=replacement) as client:
            assert (await client.submit([fact()])).status_code == 200
            assert (
                await db.fetchval(
                    "SELECT count(*) FROM event_service_keys WHERE process_name=$1 AND key_hash=$2 AND revoked_at IS NULL",
                    process,
                    rotated,
                )
                == 1
            )
    finally:
        await db.close()


async def test_existing_plugin_key_cannot_be_reused_by_a_core_process(database):
    with pytest.raises(ValueError, match="reused service verifier"):
        async with service(database, credentials={"runner": sha256(SERVICE.encode()).hexdigest()}):
            pytest.fail("conflicting process identity")
