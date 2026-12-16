"""Seed two organizations using the reviewed declaration shape."""

import json
from datetime import UTC, datetime
from uuid import uuid4

import asyncpg
from events_host import ORG, VERSION, WRITER, fact
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID, PATH
from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
from maxitor_plugin_sdk.events.received_event import ReceivedEvent
from pydantic import BaseModel, ConfigDict, TypeAdapter

BEGIN = datetime(2025, 1, 1, tzinfo=UTC)


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str


class Extended(Message):
    color: str | None = None


async def observer(database):
    return await asyncpg.connect(database["postgres"], server_settings={"search_path": "app,ext_events"})


async def publish(db, name, *, source=VERSION, schema=Extended):
    event = uuid4()
    await db.execute(
        "INSERT INTO plugin_event_types VALUES ($1,$2,$3,$4)",
        event,
        source,
        name,
        json.dumps(schema.model_json_schema()),
    )
    await db.execute("INSERT INTO plugin_event_offers VALUES ($1,$2,'business','info')", uuid4(), event)
    return event


def offered(name, **change):
    item = fact()
    del item["metadata_only"]
    return {**item, "event": name, "fields": {"title": "Coffee", "color": "black"}, **change}


async def install(db, key, *, org=ORG, start=BEGIN, direct=True, writer=WRITER):
    plugin, version, installation = uuid4(), uuid4(), uuid4()
    await db.execute("INSERT INTO plugin VALUES ($1,$2)", plugin, key)
    await db.execute("INSERT INTO plugin_version VALUES ($1,$2,NULL)", version, plugin)
    await db.execute("INSERT INTO organization_plugin VALUES ($1,$2,$3,'enabled')", installation, org, version)
    await db.execute(
        "INSERT INTO organization_plugin_versions VALUES ($1,$2,$3,'enabled',$4,NULL)",
        installation,
        org,
        version,
        start,
    )
    if direct:
        await db.execute("INSERT INTO plugin_dependency VALUES ($1,$2)", version, writer)
    return installation, version


async def subscribe(db, version, name, *, ordinal=0, channel="business", level="info", writer=WRITER):
    sub = uuid4()
    schema = TypeAdapter(ReceivedAnyEvent | ReceivedEvent[Message]).json_schema()
    receiver = {"path": "/events/input", "action": "ReceiveAction", "envelope": schema}
    await db.execute(
        """INSERT INTO plugin_event_subscriptions VALUES
        ($1,$2,$3,'/events/input',$4,$5,$6,$7,$8)""",
        sub,
        version,
        writer,
        json.dumps(receiver),
        name == "any",
        channel == "any",
        level == "any",
        ordinal,
    )
    for table, item in (("names", name), ("channels", channel), ("levels", level)):
        if item != "any":
            await db.execute(f"INSERT INTO plugin_event_{table} VALUES ($1,$2,$3)", uuid4(), sub, item)
    return sub


async def grant(db, *, start=BEGIN):
    installation, version = await install(db, JOURNAL_ID, direct=False)
    await db.execute("INSERT INTO plugin_event_journals VALUES ($1,$2,'organization',$3,'{}')", uuid4(), version, PATH)
    generation = uuid4()
    await db.execute(
        """INSERT INTO organization_journal_grants
        VALUES ($1,$2,$3,$4,$5,$6,NULL,'abc')""",
        uuid4(),
        ORG,
        installation,
        version,
        generation,
        start,
    )
    return generation


async def copies(db, row):
    return await db.fetch(
        """SELECT q.subscriber_key, q.organization_id, d.* FROM event_deliveries d
        JOIN event_queues q ON q.id=d.event_queue_id WHERE event_acceptance_id=$1 ORDER BY subscriber_key""",
        row["id"],
    )
