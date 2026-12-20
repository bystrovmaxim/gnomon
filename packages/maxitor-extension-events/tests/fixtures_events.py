"""Seed two organizations using the reviewed declaration shape."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import asyncpg
from events_host import ORG, VERSION, WRITER, fact
from maxitor_plugin_sdk.events.envelope import EVENTS_ROLE
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID, PATH
from maxitor_plugin_sdk.events.projection import canonical
from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
from maxitor_plugin_sdk.events.received_event import ReceivedEvent
from pydantic import BaseModel, ConfigDict, TypeAdapter

BEGIN = datetime(2025, 1, 1, tzinfo=UTC)
TEN = BEGIN.replace(hour=10)


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str


class Extended(Message):
    color: str | None = None


async def observer(database):
    return await asyncpg.connect(database["postgres"], server_settings={"search_path": "app,ext_events"})


async def publish(db, name, *, source=VERSION, schema=Extended):
    event = uuid4()
    payload = canonical(schema.model_json_schema())
    await db.execute(
        "INSERT INTO plugin_event_types VALUES ($1,$2,$3,$4,$5)",
        event,
        source,
        name,
        payload.decode(),
        sha256(payload).hexdigest(),
    )
    await db.execute("INSERT INTO plugin_event_offers VALUES ($1,$2,'business','info')", uuid4(), event)
    return event


def offered(name, **change):
    item = fact()
    del item["metadata_only"]
    return {**item, "event": name, "fields": {"title": "Coffee", "color": "black"}, **change}


async def install(db, key, *, org=ORG, start=BEGIN, direct=True, writer=WRITER, optional=False):
    plugin, version, installation = uuid4(), uuid4(), uuid4()
    await db.execute("INSERT INTO plugin VALUES ($1,$2,$3)", plugin, key, key.rsplit(".", 1)[-1])
    await db.execute("INSERT INTO plugin_version VALUES ($1,$2,NULL)", version, plugin)
    await db.execute("INSERT INTO organization_plugin VALUES ($1,$2,$3,'enabled',$4)", installation, org, version, plugin)
    await db.execute(
        "INSERT INTO organization_plugin_versions VALUES ($1,$2,$3,'enabled',$4,NULL)",
        installation,
        org,
        version,
        start,
    )
    if direct:
        await dependency(db, version, writer, optional=optional)
    return installation, version


async def dependency(db, version, writer, *, optional=False):
    if optional:
        await db.execute(
            "INSERT INTO plugin_optional_dependencies VALUES ($1,$2,$3,$4,'>=1,<2',$5,NULL)",
            uuid4(), version, writer, writer.rsplit(".", 1)[-1], BEGIN,
        )
    else:
        await db.execute("INSERT INTO plugin_dependency VALUES ($1,$2)", version, writer)


async def replace_release(db, installation, at, number, *, optional=None):
    version = uuid4()
    await db.execute(
        "INSERT INTO plugin_version SELECT $1,plugin_id,NULL,$2 FROM organization_plugin WHERE id=$3",
        version, number, installation,
    )
    if optional is not None:
        await dependency(db, version, WRITER, optional=optional)
    await db.execute(
        "UPDATE organization_plugin_versions SET valid_to_at=$2 WHERE id=$1 AND valid_to_at IS NULL", installation, at
    )
    await db.execute("UPDATE organization_plugin SET plugin_version_id=$2 WHERE id=$1", installation, version)
    await db.execute(
        "INSERT INTO organization_plugin_versions VALUES ($1,$2,$3,'enabled',$4,NULL)", installation, ORG, version, at
    )
    return version


async def period(db, subscriber, event, start=TEN, *, full=False, end=None):
    identity = await db.fetchval(
        """INSERT INTO plugin_event_periods
            (id, organization_id, subscriber_organization_plugin_id, provider_organization_plugin_id,
             event_name, channel_code, level_code, full_input, started_at, ended_at, created_at, updated_at)
        SELECT $1,op.organization_id,$2,op.id,$3,'business','info',$4,$5,$6,$5,$6
        FROM organization_plugin op JOIN plugin p ON p.id=op.plugin_id
        WHERE op.organization_id=$7 AND p.passport_id=$8 RETURNING id""",
        uuid4(), subscriber, event, full, start, end, ORG, WRITER,
    )
    assert identity is not None
    return identity


async def subscribe(db, version, name, *, ordinal=0, channel="business", level="info", writer=WRITER):
    sub = uuid4()
    owner = await db.fetchval(
        "SELECT p.name FROM plugin p JOIN plugin_version v ON v.plugin_id=p.id WHERE v.id=$1", version
    )
    kinds = {name == "any"}
    for entry in await db.fetch("SELECT any_event FROM plugin_event_subscriptions WHERE plugin_version_id=$1", version):
        kinds.add(entry["any_event"])
    if len(kinds) == 2:
        schema = TypeAdapter(ReceivedAnyEvent | ReceivedEvent[Message]).json_schema()
    else:
        schema = ReceivedAnyEvent.model_json_schema() if name == "any" else ReceivedEvent[Message].model_json_schema()
    receiver = {
        "path": "/events/input",
        "action": "ReceiveAction",
        "route": f"/p/{owner}/api/{{organization}}/events/input",
        "roles": [EVENTS_ROLE],
        "envelope": schema,
    }
    await db.execute(
        "UPDATE plugin_event_subscriptions SET receiver_schema=$2 WHERE plugin_version_id=$1",
        version, json.dumps(receiver),
    )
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
            for value in (item,) if isinstance(item, str) else item:
                await db.execute(f"INSERT INTO plugin_event_{table} VALUES ($1,$2,$3)", uuid4(), sub, value)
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
