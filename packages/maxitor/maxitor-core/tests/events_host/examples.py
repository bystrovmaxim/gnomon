"""Authorized writes, activation windows and the ordinary receiver without PostgreSQL."""

import asyncio
import fcntl
import json
import re
from datetime import timedelta
from tempfile import TemporaryDirectory
from uuid import uuid4

import httpx
from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
from maxitor_plugin_sdk.events.received_event import ReceivedEvent
from notes_observer.app import Renamed, contract
from plugin_issuer import NOTES
from worker_fixture import Worker

from . import installation, journal
from .controls import Actor, Clock
from .scenario import Plugins, ack, database, fresh, host, initialize, registry


class NewRename(Renamed):
    revision: int | None = None


async def _install_observers(conn, event):
    """Return the installation whose eligibility changes during routing."""
    for key, mode in (
        ("one", "mixed"),
        ("two", "reverse"),
        ("old", "original"),
        ("indirect", "original"),
        ("channel", "original"),
        ("level", "original"),
    ):
        inst, version = await registry.install(conn, "io.test." + key, direct=key != "indirect", writer=NOTES)
        if key == "two":
            disable = inst
        path = "/events/item-renamed"
        rules = {"mixed": [event, "any"], "reverse": ["any", event]}.get(mode, [event])
        schema = contract(mode)["receivers"][path]
        for idx, choice in enumerate(rules):
            rule = await registry.subscribe(
                conn,
                version,
                choice,
                ordinal=idx,
                writer=NOTES,
                level="critical" if key == "level" else "info",
                channel="debug" if key == "channel" else "business",
            )
            await conn.execute(
                "UPDATE plugin_event_subscriptions SET receiver=$2,receiver_schema=$3 WHERE id=$1",
                rule,
                path,
                json.dumps(schema),
            )
    return disable


def _check_attempts(effects, recipients, attempts, exact, later, fields):
    assert effects == {"one": 3, "two": 2, "old": 3}
    assert [body for key, body in zip(recipients, attempts, strict=True) if key == recipients[0]][:2] == [
        attempts[0]
    ] * 2
    assert attempts.count(attempts[0]) == (3 if attempts[0]["envelope_kind"] == "any" else 2)
    assert len([r for r in attempts if r["id"] == exact["id"]]) == 4
    for row in attempts:
        if row["envelope_kind"] == "named":
            assert ReceivedEvent[Renamed].model_validate(row).fields.model_dump() == fields
        else:
            actual = ReceivedAnyEvent.model_validate(row)
            assert actual.fields == (later["fields"] if row["id"] == later["id"] else fields)


async def routing(root, state):
    from pathlib import Path

    from maxitor.core.extension_api.delivery import TargetResult

    async with fresh(root, state, "routing") as (db, conn, _):
        event = "ItemRenamedEvent"
        source = await registry.publish(conn, event, schema=Renamed)
        await conn.execute("UPDATE plugin SET passport_id=$1 WHERE passport_id=$2", NOTES, host.WRITER)
        fields = dict(item_id=str(uuid4()), old_title="Payments", new_title="Billing")
        begin = registry.BEGIN

        def fact(offset):
            return registry.offered(
                event, fields=fields.copy(), written_at=(begin + timedelta(microseconds=offset)).isoformat()
            )

        async with host.service(db) as client:
            first = fact(0)
            assert (await client.submit([first])).is_success and not await registry.copies(conn, first)
            disable = await _install_observers(conn, event)
            early, exact, later = map(fact, (-1, 0, 1))
            assert (await client.submit([early, exact])).is_success
            assert not await registry.copies(conn, early)
            await conn.execute(
                "UPDATE plugin_event_types SET payload_schema=$2 WHERE id=$1",
                source,
                json.dumps(NewRename.model_json_schema()),
            )
            later["fields"]["revision"] = 7
            assert (await client.submit([later])).is_success
            counts = []
            for row in (exact, later):
                copies = await registry.copies(conn, row)
                assert [c["subscriber_key"] for c in copies] == ["io.test.old", "io.test.one", "io.test.two"]
                counts.append(len(copies))
            await conn.execute("UPDATE organization_plugin SET state='disabled' WHERE id=$1", disable)
            after = fact(2)
            assert (await client.submit([after])).is_success
            counts.append(len(await registry.copies(conn, after)))
            assert counts == [3, 3, 2]
            await conn.execute("UPDATE organization_plugin SET state='enabled' WHERE id=$1", disable)
        attempts = []
        effects = {}
        recipients = []
        modes = {"one": "mixed", "two": "reverse", "old": "original"}

        async def route(request):
            key = request.subscriber.split(".")[-1]
            assert key in modes
            recipients.append(key)
            return TargetResult(
                status="ready",
                endpoint=f"http://127.0.0.1:8021/p/{key}/api/atlas/events/input",
                token="fixture",
                release=str(uuid4()),
            )

        async def receive(request):
            body = json.loads(request.content)
            attempts.append(body)
            key = recipients[-1]
            home = Path(space) / key
            home.mkdir(exist_ok=True)
            actor = Actor(root, "plugin.py", plugin="observer", variant=modes[key], row=body, home=str(home))
            effects[key] = (await asyncio.to_thread(actor.wait))["count"]
            if len(attempts) == 1:
                raise httpx.ReadError("reply lost")
            return ack(body)

        worker = Worker(db, receive, resolve=route)
        clock = Clock()
        with TemporaryDirectory(dir=root) as space:
            assert (await worker.step(clock.advance(minutes=2))).status == "retry"
            for _ in range(8):
                assert (await worker.step(clock.advance(seconds=2))).status == "delivered"
        _check_attempts(effects, recipients, attempts, exact, later, fields)
        assert (await worker.step(clock.advance(hours=1))).status == "idle"
        return dict(
            ids=[r["id"] for r in (early, exact, later, after)],
            copies=[0, *counts],
            attempts=[r["id"] for r in attempts],
            revision=7,
            effects=effects,
            recipients=recipients,
        )


def stateless(root):
    first = host.fact()
    row = {k: v for k, v in first.items() if k not in ("metadata_only", "organization_id")}
    row.update(envelope_kind="any", writer=NOTES, fields={"title": "Payments"}, position=1, acknowledged_mark=1)
    other = dict(row, id=host.fact()["id"], position=3, acknowledged_mark=3)
    with TemporaryDirectory(dir=root) as home:

        def observe(record, birch=False):
            return Actor(root, "plugin.py", home=home, plugin="stateless", row=record, birch=birch).wait()

        assert observe(row) == observe(row, True)
        assert observe(row)["count"] == 1
        result = observe(other)
        assert result == observe(row) == observe(other) == dict(mark=3, count=2, last=other["id"])
        assert observe(row, True)["count"] == 1
        return result


def check(root, state):
    return dict(routing=asyncio.run(routing(root, state)), stateless=stateless(root))


def _read_example(file):
    if file.is_symlink() or not file.is_file() or file.stat().st_mode & 0o077:
        raise ValueError("Invalid private example file")
    record = json.loads(file.read_bytes())
    passwords = record["passwords"]
    if not all(
        re.fullmatch(r"[a-zA-Z0-9_-]{32,64}", value)
        for value in (*passwords.values(), *record["roles"].values(), record["service"])
    ):
        raise ValueError("Invalid private example credentials")
    if not all(re.fullmatch("plugin_[0-9a-f]{32}", name) for name in record["databases"].values()):
        raise ValueError("Invalid private database name")
    return record


async def step(root, state, args):
    child = {**state, "id": state["id"] + "-example"}
    file = root / "private-example.json"
    initial = not file.exists()
    if initial:
        if not args.accept_invitation:
            raise ValueError("Start the example by accepting the prepared invitation")
        passwords = installation.secrets_for_run()
        installation.launch(child, passwords)
        record = dict(passwords=passwords)
    else:
        record = _read_example(file)
        passwords = record["passwords"]
    postgres = "postgresql://postgres:" + passwords["postgres"] + "@" + installation.address(child, 5432)
    db = database(root, postgres)
    if initial:
        await initialize(db)
        record["roles"] = {role: db[role].split("@")[0].rsplit(":", 1)[1] for role in ("app", "ext_events")}
    else:
        for role in ("app", "ext_events"):
            db[role] = "postgresql://" + role + ":" + record["roles"][role] + "@" + postgres.split("@")[1] + "/postgres"
    conn = await registry.observer(db)
    try:
        if initial:
            plugins, data = await journal.prepare(root, db, conn)
            record.update(
                grant=plugins.grant,
                databases={k: v.rsplit("/", 1)[1] for k, v in plugins.dbs.items()},
                data=data,
                service=host.SERVICE,
            )
        else:
            host.SERVICE = record["service"]
            plugins = Plugins.restore(root, postgres, record)
            data = record["data"]
        action = "accept" if args.accept_invitation else "task" if args.close_task else "add" if args.add else "rename"
        if action == "accept" and not initial:
            raise ValueError("The example invitation has already been accepted")
        result = await journal.issue(plugins, data, db, conn, action, args.add or args.rename_last)
        temp = file.with_suffix(".tmp")
        temp.write_text(json.dumps(record))
        temp.chmod(0o600)
        temp.replace(file)
        return result
    finally:
        await conn.close()


def example(root, state, args):
    with (root / "example.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return asyncio.run(step(root, state, args))
