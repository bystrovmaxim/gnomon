"""One measured sequence, using the same entry points as the single-step CLI."""

import asyncio
import hashlib
import json
import secrets
from uuid import uuid4

from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from notes_observer.app import Added, Renamed
from plugin_issuer import INVITE, NOTES
from task_source.app import PASSPORT, close
from worker_fixture import Worker

from .scenario import Plugins, ack, fresh, host, invitation, registry, submit, web


async def enable_tasks(db, key):
    _, version = await registry.install(db, PASSPORT["id"], direct=False)
    await db.execute(
        "UPDATE plugin_version SET service_key_hash=$1 WHERE id=$2", hashlib.sha256(key.encode()).hexdigest(), version
    )
    await db.execute("INSERT INTO plugin_event_captures VALUES ($1)", version)
    await db.execute("INSERT INTO plugin_event_types VALUES ($1,$2,'TaskClosedEvent','{}')", uuid4(), version)


async def subscribe_notes(root, db):
    contract = json.loads((root / "plugins/maxitor_notes/event-contract.json").read_bytes())
    await db.execute("UPDATE plugin SET passport_id=$1 WHERE passport_id=$2", NOTES, host.WRITER)
    await db.execute("DELETE FROM plugin_event_types WHERE plugin_version_id=$1", host.VERSION)
    await registry.publish(db, "ItemAddedEvent", schema=Added)
    await registry.publish(db, "ItemRenamedEvent", schema=Renamed)
    rule = await registry.subscribe(db, host.VERSION, "InvitationAcceptedEvent", writer="core")
    await db.execute(
        "UPDATE plugin_event_subscriptions SET receiver=$2,receiver_schema=$3 WHERE id=$1",
        rule,
        INVITE,
        json.dumps(contract["receivers"][INVITE]),
    )


async def prepare(root, db, observer, late=False):
    plugins = await asyncio.to_thread(Plugins, root, db)
    key = secrets.token_hex(24)
    if late:
        await observer.execute("UPDATE organization_plugin SET state='disabled'")
    else:
        await subscribe_notes(root, observer)
        await enable_tasks(observer, key)
    row = invitation()
    plugins.grant = str(await registry.grant(observer))
    assert (await plugins.request("journal"))["points"] == []
    return plugins, dict(task=key, web=secrets.token_hex(24), ids=[], invitation=row, late=late)


async def issue(plugins, data, db, observer, action, value=None):
    if action == "accept":
        row, auth = data["invitation"], web(data["web"])
    elif action == "task":
        before = await observer.fetch("SELECT * FROM organization_plugin ORDER BY id")
        assert any(entry["state"] == "enabled" for entry in before)
        row, auth = await close(host.ORG), {"service_key": data["task"]}
        assert await observer.fetch("SELECT * FROM organization_plugin ORDER BY id") == before
    elif action == "enable":
        await enable_tasks(observer, data["task"])
        row, auth = {**host.fact(), "event": "PluginEnabledEvent"}, web(data["web"])
    else:
        previous = data["change"] if action == "rename" else None
        result = await plugins.request("notes", write=value, previous=previous)
        if not result["offers"]:
            assert action == "rename" and previous
            assert (await plugins.request("journal"))["points"] == data["ids"]
            return {"unchanged": True}
        (row,) = result["offers"]
        assert row["event"] == ("ItemRenamedEvent" if previous else "ItemAddedEvent")
        if previous:
            assert row["fields"]["item_id"] == previous["item_id"]
        data["change"] = {**(previous or {}), **result["change"]}
        auth = {"service_key": host.SERVICE}
    await submit(db, [row], **auth)
    copies = await registry.copies(observer, row)
    expected = [JOURNAL_ID] + ([NOTES] if action == "accept" and not data["late"] else [])
    assert sorted(c["subscriber_key"] for c in copies) == sorted(expected)
    data["ids"].append(row["id"])
    result = {}

    async def receive(request):
        body = json.loads(request.content)
        assert body["id"] == row["id"]
        if body.get("envelope_kind") == "named":
            for _ in range(1 if data.get("browser") else 2):
                status = await plugins.request("notes", row=body)
                assert status["count"] == 1 and status["receipts"] == [row["id"]]
            data["count"] = status["count"]
        else:
            assert not {"fields", "invitation_id", "account_id", "user_id"}.intersection(body)
            result.update(await plugins.request("journal", row=body))
            if action == "add" and not data.get("browser"):
                assert await plugins.request("journal", row=body) == result
        return ack(body)

    worker = Worker(db, receive)
    for _ in copies:
        assert (await worker.step()).status == "delivered"
    assert result["points"] == result["cards"] == data["ids"]
    assert result["bars"] == [len(data["ids"])] * 3
    return dict(
        event=row["event"],
        id=row["id"],
        points=len(result["points"]),
        **({"change": data["change"]} if action in ("add", "rename") else {}),
    )


async def sequence(root, state, late):
    async with fresh(root, state, "late" if late else "journal") as (db, conn, _):
        plugins, data = await prepare(root, db, conn, late)
        steps = [("accept", None)]
        steps += [("enable", None)] if late else [("add", "Payments"), ("rename", "Billing"), ("rename", "Billing")]
        steps.append(("task", None))
        events = [await issue(plugins, data, db, conn, *step) for step in steps]
        saved = await plugins.request("journal", revoke=True)
        assert saved["points"] == data["ids"] and saved["bookmark"] == data["ids"][:2]
        if late:
            assert saved["writers"] == ["core", "core", PASSPORT["id"]]
        else:
            assert data["count"] == 1 and events[-2].get("unchanged")
            assert saved["writers"] == ["core", NOTES, NOTES, PASSPORT["id"]]
            assert saved["details"][1]["title"] == saved["details"][2]["old_title"] == "Payments"
            assert saved["details"][2]["title"] == "Billing"
        assert not saved["details"][0] and not saved["details"][-1]
        return dict(
            expected=data["ids"],
            events=[e["event"] for e in events if "event" in e],
            actual=saved["points"],
            cards=saved["cards"],
            totals=saved["bars"],
            bookmark=saved["bookmark"],
            revoked=True,
            restored=True,
        )


def check(root, state):
    return {
        "example": asyncio.run(sequence(root, state, False)),
        "later": asyncio.run(sequence(root, state, True)),
        "periods": asyncio.run(access_periods(root, state)),
    }


async def access_periods(root, state):
    from datetime import timedelta

    from maxitor.core.extension_api.delivery import EndPeriodParams

    async with fresh(root, state, "grant") as (db, conn, _):
        resources = {}
        async with host.service(db, resources=resources) as client:
            before = host.fact()
            assert (await client.submit([before])).is_success and not await registry.copies(conn, before)
            generation = await registry.grant(conn)
            sensitive = dict(host.fact(), channel="security")
            foreign = dict(host.fact(), organization_id=host.BIRCH)
            assert (await client.submit([sensitive, foreign])).is_success
            assert not await registry.copies(conn, foreign)
            (copy,) = await registry.copies(conn, sensitive)
            assert not {"fields", "detail"}.intersection(json.loads(copy["body"]))
            end = EndPeriodParams(organization=host.ORG, subscriber=JOURNAL_ID, since=registry.BEGIN, grant=generation)
            await conn.execute("UPDATE organization_journal_grants SET ended_at=now()")
            intake = resources["intake"]
            assert (await intake.reconcile(end)).resolved == 1 and not (await intake.reconcile(end)).resolved
            gap = host.fact()
            assert (await client.submit([gap])).is_success and not await registry.copies(conn, gap)
            boundary = await conn.fetchval("SELECT clock_timestamp()")
            replacement = uuid4()
            await conn.execute(
                """INSERT INTO organization_journal_grants SELECT $1,organization_id,organization_plugin_id,
                plugin_version_id,$2,$3,NULL,wheel_digest FROM organization_journal_grants WHERE generation=$4""",
                uuid4(),
                replacement,
                boundary,
                generation,
            )
            delayed = dict(host.fact(), written_at=(boundary - timedelta(microseconds=1)).isoformat())
            current = dict(host.fact(), written_at=boundary.isoformat())
            assert (await client.submit([before, gap, delayed, current])).is_success
            for row in (before, gap, delayed):
                assert not await registry.copies(conn, row)
            (saved,) = await registry.copies(conn, current)
            assert saved["grant_generation"] == replacement and saved["position"] == 2
            return dict(
                excluded=[before["id"], foreign["id"], gap["id"], delayed["id"]],
                retired=sensitive["id"],
                accepted=current["id"],
            )
