"""The installed wheel and its profile must agree on inclusive bounds and alerts."""

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import pytest
import yaml
from events_host import ORG, service
from fixtures_events import observer
from worker_fixture import Worker, queued


@pytest.fixture(scope="module")
def settings(packaged):
    from maxitor_events import settings as rules

    passport = yaml.safe_load((packaged / "maxitor-extension.yaml").read_bytes())
    assert {r["name"] for r in passport["settings"]} == set(rules.BOUNDS)
    return rules


def test_public_profile_and_every_boundary(settings):
    values = {k: "1" for k in settings.BOUNDS}
    for name, (lower, upper) in settings.BOUNDS.items():
        for good in [lower, upper]:
            settings.validate({**values, name: str(good)})
        for bad in [str(lower - 1), str(upper + 1), "1.0", "١", " 2", "-1", "", None]:
            with pytest.raises(ValueError):
                settings.validate({**values, name: bad})
        with pytest.raises(ValueError):
            settings.validate({k: v for k, v in values.items() if k != name})
    with pytest.raises(ValueError):
        settings.validate({**values, "UNKNOWN": "1"})


def test_zero_is_only_valid_for_retention(settings):
    values = {k: "1" for k in settings.BOUNDS}
    settings.validate({**values, settings.KEEP: "0"})
    for name in set(values) - {settings.KEEP}:
        with pytest.raises(ValueError):
            settings.validate({**values, name: "0"})
    assert settings.BOUNDS[settings.PENDING][1] == 8388607
    assert settings.BOUNDS[settings.BATCH][1] == 100


@pytest.mark.asyncio
async def test_queue_equality_and_recovery(database, monkeypatch):
    from maxitor_events.actions import inspect_delivery_status_action as inspection

    db = await observer(database)
    try:
        await queued(database, db, "SettingsCheck", count=2)
        resources = {}
        async with service(
            database,
            resources=resources,
            MAXITOR_EVENTS_QUEUE_ALERT_DEPTH=2,
            MAXITOR_EVENTS_QUEUE_ALERT_SECONDS=30,
            MAXITOR_EVENTS_ATTEMPT_ALERT_COUNT=1,
        ):
            intake = resources["intake"]

            async def observe():
                return (await intake.status(UUID(ORG))).queues

            assert (await observe())[0].alarms == ["depth"]

            async def receiver(request):
                if broken:
                    raise httpx.ReadError("offline")
                return httpx.Response(200, json={"id": json.loads(request.content)["id"], "received": True})

            broken = True
            worker = Worker(database, receiver)
            assert (await worker.step()).status == "retry"
            created = await db.fetchval("SELECT created_at FROM event_deliveries WHERE position=1")

            class Clock:
                @staticmethod
                def now(zone):
                    return created.astimezone(zone) + timedelta(seconds=30)

            with monkeypatch.context() as patch:
                patch.setattr(inspection, "datetime", Clock)
                head = (await observe())[0]
            assert head.age == 30 and set(head.alarms) == {"age", "depth", "attempts"}
            broken = False
            for remaining in (1, 0):
                assert (await worker.step(datetime.now(UTC) + timedelta(minutes=1))).status == "delivered"
                current = await observe()
                assert len(current) == remaining and not any(q.alarms for q in current)
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_writer_at_threshold_and_immediate_failures(database):
    resources = {}
    async with service(database, resources=resources, MAXITOR_EVENTS_PENDING_ALERT_BYTES=1024) as client:
        for size, code in [(1023, None), (1024, None), (0, "limit"), (0, "refused"), (0, "write_failed"), (0, None)]:
            sample = dict(
                pending_bytes=size,
                oldest_pending_at=datetime.now(UTC).isoformat() if size else None,
                failures=int(code == "write_failed"),
                limit_refusals=int(code == "limit"),
                refusals=int(code == "refused"),
                error=code,
            )
            assert (await client.health(sample)).is_success
            writer = (await resources["intake"].status(None)).writers[0]
            assert writer.alarms == (["pending_bytes"] if size == 1024 else [code] if code else [])
