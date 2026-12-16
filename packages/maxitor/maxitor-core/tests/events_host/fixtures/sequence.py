"""Run the core and the packaged extension apart from the journal's AOA process."""

import asyncio
import hashlib
import json
import secrets
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
from events_host import ORG, SERVICE, VERSION, WRITER, provision, service
from fixtures_events import grant, install, observer, offered, publish
from notes_observer.app import Added, Renamed
from task_source.app import PASSPORT, TaskClosedEvent, close
from worker_fixture import Worker

SITE = Path(sys.argv[1])
NOTES = "io.github.bystrovmaxim.notes"


async def submit(database, row, key, **options):
    async with service(database, service_key=key, **options) as client:
        response = await client.submit([row])
        assert response.status_code == 200, response.text
        assert response.json()["results"][0]["status"] == "accepted", response.text


async def main(postgres, late):
    database = {
        role: postgres.replace("://postgres:", f"://{role}:") + "/postgres"
        for role in ("postgres", "app", "ext_events")
    }
    database["package"] = SITE
    await provision(database)
    db = await observer(database)
    web_key, task_key = secrets.token_hex(16), secrets.token_hex(16)

    async def enable_tasks():
        _, release = await install(db, PASSPORT["id"], direct=False)
        await db.execute(
            "UPDATE plugin_version SET service_key_hash=$1 WHERE id=$2",
            hashlib.sha256(task_key.encode()).hexdigest(),
            release,
        )
        await db.execute("INSERT INTO plugin_event_captures VALUES ($1)", release)
        await db.execute(
            "INSERT INTO plugin_event_types VALUES ($1,$2,'TaskClosedEvent',$3)",
            uuid4(), release, json.dumps(TaskClosedEvent.model_json_schema(mode="serialization")),
        )

    try:
        if late:
            await db.execute("UPDATE organization_plugin SET state='disabled'")
        else:
            await db.execute("UPDATE plugin SET passport_id=$1 WHERE passport_id=$2", NOTES, WRITER)
            await db.execute("DELETE FROM plugin_event_types WHERE plugin_version_id=$1", VERSION)
            await publish(db, "ItemAddedEvent", schema=Added)
            await publish(db, "ItemRenamedEvent", schema=Renamed)
            await enable_tasks()
        generation = await grant(db)
        invitation = offered(
            "InvitationAcceptedEvent",
            fields={
                "organization_id": ORG,
                "invitation_id": str(uuid4()),
                "user_id": str(uuid4()),
                "account_id": str(uuid4()),
                "is_admin": False,
            },
        )
        await submit(database, invitation, web_key, credentials={"web": hashlib.sha256(web_key.encode()).hexdigest()})
        originals = [invitation]
        if late:
            await enable_tasks()
        else:
            item = str(uuid4())
            added = offered("ItemAddedEvent", fields={"item_id": item, "title": "Payments"})
            renamed = offered(
                "ItemRenamedEvent",
                fields={"item_id": item, "old_title": "Payments", "new_title": "Billing"},
                written_at="2025-01-02T00:00:00.000000Z",
            )
            for row in (added, renamed):
                await submit(database, row, SERVICE)
                originals.append(row)
        task = await close(ORG)
        await submit(database, task, task_key)
        originals.append(task)

        deliveries = []

        async def receive(request):
            body = json.loads(request.content)
            deliveries.append(body)
            return httpx.Response(200, json={"id": body["id"], "received": True})

        worker = Worker(database, receive)
        for row in originals:
            assert (await worker.step()).status == "delivered"
            assert deliveries[-1]["id"] == row["id"]
        assert (await worker.step(datetime.now(UTC) + timedelta(hours=1))).status == "idle"
        return {"organization": ORG, "grant": str(generation), "deliveries": deliveries}
    finally:
        await db.close()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(main(sys.stdin.read().strip(), sys.argv[2] == "late"))))
