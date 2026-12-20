"""Exercise both observer releases on populated #95 queues with committed receiver effects."""

import asyncio
import json
from contextlib import AsyncExitStack
from datetime import UTC, datetime, timedelta
from importlib.metadata import version
from uuid import uuid4

import asyncpg
from events_host import ORG
from fixtures_events import BEGIN
from maxitor.core.extensions.migrate import Script, apply_pending
from maxitor.core.storage.extension_migrations_storage import ExtensionMigrationsStorage
from maxitor_plugin_sdk.events.identity import identity
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID, PATH
from maxitor_plugin_sdk.events.projection import canonical
from plugin_issuer import INVITE, NOTES

from aoa.action_machine.resources.postgres import PostgresPool

from .failures.optional_queue import outcomes
from .optional_case import OptionalCase
from .optional_database import fresh_registry, upgrade_registry
from .scenario import Plugins, ack, invitation

ACTIVE = BEGIN + timedelta(seconds=1)
HISTORY = "SELECT * FROM extension_migrations ORDER BY ordinal"


async def _registry(case):
    """Install the pre-period contracts and approve the journal before enabling it."""
    generation = uuid4()
    for key, variant in ((NOTES, "notes"), (JOURNAL_ID, "journal")):
        release = await case.list_release(variant)
        installation = str(uuid4())
        async with case.registry.transaction():
            await case.registry.insert(
                "organization_plugin",
                dict(
                    id=installation,
                    organization_id=ORG,
                    plugin_id=str(case.plugins[key]),
                    plugin_version_id=str(release),
                    state="installing",
                    reason=None,
                    installed_by=case.user,
                    created_at=BEGIN,
                    updated_at=None,
                ),
                BEGIN,
                None,
                "InstallFixture",
            )
            if key == JOURNAL_ID:
                await case.registry.insert(
                    "organization_journal_grants",
                    dict(
                        id=str(uuid4()),
                        organization_id=ORG,
                        organization_plugin_id=installation,
                        plugin_version_id=str(release),
                        approved_by=case.user,
                        ended_by=None,
                        wheel_digest=case.digests[variant],
                        generation=str(generation),
                        started_at=ACTIVE,
                        ended_at=None,
                        created_at=ACTIVE,
                        updated_at=None,
                    ),
                    ACTIVE,
                    case.admin,
                    "GrantJournalAction",
                )
            await case.registry.update(
                "organization_plugin",
                dict(organization_id=ORG, id=installation),
                dict(state="enabled", updated_at=ACTIVE),
                ACTIVE,
                None,
                "EnableFixture",
            )
    assert (await case.registry.journal_access(ORG)).generation == generation
    return generation


async def _previous(case, plugins):
    scripts = sorted((case.db["package"] / "migrations").glob("*.sql"))
    old = tuple(Script.read("events", file.name, file.read_bytes()) for file in scripts[:3])
    async with PostgresPool(case.db["ext_events"], min_size=1, max_size=2) as pool:
        ledger = ExtensionMigrationsStorage(pool=pool)
        await ledger.open()
        try:
            await apply_pending(ledger, "events", "1.4.0", old, 0)
        finally:
            await ledger.close()

    generation = await _registry(case)
    plugins.grant = str(generation)
    conn = await asyncpg.connect(case.db["ext_events"])
    try:
        return await _populate(conn, plugins, generation)
    finally:
        await conn.close()


async def _populate(conn, plugins, generation):
    """Reproduce an acknowledged first position and a lost second reply on the old schema."""
    accepted = datetime.now(UTC)
    day = accepted.date()
    await conn.execute(
        f"CREATE TABLE event_deliveries_{day:%Y%m%d} PARTITION OF event_deliveries "
        f"FOR VALUES FROM ('{day}') TO ('{day + timedelta(days=1)}')"
    )
    queues = {NOTES: uuid4(), JOURNAL_ID: uuid4()}
    for subscriber, queue in queues.items():
        await conn.execute("INSERT INTO event_queues VALUES ($1,$2,$3,3,$4,NULL)", queue, subscriber, ORG, accepted)
        await conn.execute("INSERT INTO event_queue_heads VALUES ($1,$2,2,$3,NULL)", uuid4(), queue, accepted)
    records = []
    for position in (1, 2):
        row = invitation()
        at = ACTIVE + timedelta(hours=position)
        row["id"], row["written_at"] = identity(int(at.timestamp()) * 10**9)
        records.append(row)
        await conn.execute(
            "INSERT INTO event_submissions (id,writer_key,writer_release,created_at) VALUES ($1,'core',$2,$3)",
            row["id"],
            version("maxitor"),
            accepted,
        )
        await conn.execute("INSERT INTO event_acceptances VALUES ($1,'core',$2,NULL)", row["id"], accepted)
        for subscriber, queue in queues.items():
            named = subscriber == NOTES
            body = {key: row[key] for key in ("id", "event", "channel", "level", "written_at")}
            body.update(writer="core", position=position, acknowledged_mark=position)
            if named:
                body.update(fields=row["fields"], envelope_kind="named")
            await conn.execute(
                """INSERT INTO event_deliveries (
                       id,accepted_day,event_acceptance_id,event_queue_id,position,enabled_since,writer_release,
                       event_name,channel_code,level_code,written_at,receiver,envelope_kind,body,grant_generation,
                       attempts,next_attempt_at,last_error_code,resolved_at,resolution_code,created_at,updated_at
                   ) VALUES ($1,$2,$3,$4,$5,$6,$7,'InvitationAcceptedEvent','business','info',$8,$9,$10,$11,
                             $12,1,$13,$14,$15,$16,$13,$13)""",
                uuid4(),
                day,
                row["id"],
                queue,
                position,
                ACTIVE,
                version("maxitor"),
                at,
                INVITE if named else PATH,
                "named" if named else "journal",
                canonical(body).decode(),
                None if named else generation,
                accepted,
                "timeout" if position == 2 else None,
                accepted if position == 1 else None,
                "delivered" if position == 1 else None,
            )
            result = await plugins.request("notes" if named else "journal", row=body)
            if named:
                assert result["mark"] == result["count"] == position and result["receipts"] == [row["id"]]
            else:
                assert result["entries"] == [item["id"] for item in records]
    return records


async def _receipts(plugins, ids):
    """Compare original business rows as well as independently committed SDK receipts."""
    snapshot = {}
    for name, dsn in plugins.dbs.items():
        reader = await asyncpg.connect(dsn)
        try:
            mark = await reader.fetchrow("SELECT * FROM event_receipt_marks WHERE organization_id=$1", ORG)
            receipts = await reader.fetch("SELECT * FROM handled_events WHERE organization_id=$1", ORG)
            expected = len(ids) if name == "journal" else 2
            assert mark["saved_mark"] == expected and len(receipts) == 1
            assert receipts[0]["queue_position"] == expected and str(receipts[0]["id"]) == ids[expected - 1]
            if name == "journal":
                effects = await reader.fetch("SELECT * FROM event_log_entries ORDER BY queue_position")
                assert [str(entry["id"]) for entry in effects] == ids
            else:
                effects = await reader.fetch("SELECT * FROM accepted_invitation_counts")
                assert len(effects) == 1 and effects[0]["accepted_count"] == 2
            snapshot[name] = dict(mark=mark, receipts=receipts, effects=effects)
        finally:
            await reader.close()
    return snapshot


async def _positions(conn):
    return await conn.fetch(
        """SELECT to_jsonb(q) AS queue,to_jsonb(h) AS head,
                  to_jsonb(d)-'optional_period_id'-'attempt_id'-'last_failed_delivery_at' AS delivery
             FROM event_deliveries d JOIN event_queues q ON d.event_queue_id=q.id
             JOIN event_queue_heads h ON h.event_queue_id=q.id ORDER BY q.id,d.position"""
    )


async def _activate(case, stack, plugins, ids):
    # Compare the database, queue and plugin snapshots before any upgraded worker can settle a head.
    conn = case.conn
    prefix = await conn.fetch(HISTORY)
    assert len(prefix) == 3 and all(row["release_version"] == "1.4.0" for row in prefix)
    positions = await _positions(conn)
    assert len(positions) == 4
    receipts = await _receipts(plugins, ids)
    grant = await conn.fetchrow("SELECT * FROM organization_journal_grants")
    assert str(grant["generation"]) == plugins.grant and grant["ended_at"] is None
    await upgrade_registry(case.root, case.db, conn)
    if case.variant == "mixed":
        await case.install("writer")
    case.installation = await case.install(case.variant)
    case.release = case.releases[case.variant]
    case.service = await stack.enter_async_context(AsyncExitStack())
    await case.restart()
    upgraded = await conn.fetch(HISTORY)
    assert upgraded[:-1] == prefix and upgraded[-1]["release_version"] == "1.5.0"
    assert await _positions(conn) == positions
    assert await _receipts(plugins, ids) == receipts
    assert await conn.fetchrow("SELECT * FROM organization_journal_grants") == grant
    for subscriber in (NOTES, JOURNAL_ID):
        first, pending = await outcomes(case, ["delivered", None], subscriber=subscriber)
        assert [first["event_id"], pending["event_id"]] == ids
        assert not first["optional_period_id"] and not pending["optional_period_id"]
        assert pending["last_failed_delivery_at"] and not pending["attempt_id"]
    return receipts, upgraded, grant


async def _retry_and_replay(case, plugins, original, ids, receipts):
    async def receive(request):
        if request.url.path.startswith("/p/optional_observer/api/"):
            return await case.receive(request)
        body = json.loads(request.content)
        if request.url.path.endswith(INVITE):
            result = await plugins.request("notes", row=body)
            assert result["count"] == 2 and result["receipts"] == ids[1:]
        else:
            assert request.url.path.endswith(PATH)
            result = await plugins.request("journal", row=body)
            assert result["entries"] == (ids if body["position"] == 2 else [*ids, body["id"]])
        return ack(body)

    # Both old queues need their second acknowledgement. Both receivers already committed that effect.
    worker = case.worker(receive)
    for _ in range(2):
        assert (await worker.step()).status == "delivered"
    assert await _receipts(plugins, ids) == receipts
    # The new Notes event reaches the independent journal and the newly installed observer.
    optional = await case.submit("notes")
    for _ in range(2):
        assert (await worker.step()).status == "delivered"
    assert await case.mark() == await case.count() == 1
    all_ids = [*ids, optional[0]["id"]]
    committed = await _receipts(plugins, all_ids)
    assert committed["notes"] == receipts["notes"]
    assert committed["journal"]["effects"][:2] == receipts["journal"]["effects"]
    await case.restart()
    await case.send(original, "core")
    await case.send(optional)
    assert (await case.worker(receive).step()).status == "idle"
    assert await _receipts(plugins, all_ids) == committed
    return all_ids


async def _verify_replay(case, plugins, ids, all_ids, upgraded, grant):
    conn = case.conn
    assert await conn.fetch(HISTORY) == upgraded
    assert await conn.fetchrow("SELECT * FROM organization_journal_grants") == grant
    notes = await outcomes(case, ["delivered"] * 2, subscriber=NOTES)
    journal = await outcomes(case, ["delivered"] * 3, subscriber=JOURNAL_ID)
    (observation,) = await outcomes(case, ["delivered"])
    assert [r["event_id"] for r in notes] == ids
    assert [r["event_id"] for r in journal] == all_ids
    assert all(r["grant_generation"] == grant["generation"] for r in journal)
    assert observation["event_id"] == all_ids[-1] and observation["optional_period_id"]
    assert await case.mark() == await case.count() == 1
    assert (await plugins.request("journal"))["entries"] == all_ids


async def _upgrade(root, state, variant):
    async with (
        fresh_registry(root, state, "upgrade-" + variant, previous=True) as (db, conn, child),
        AsyncExitStack() as stack,
    ):
        case = OptionalCase(root, db, conn, child, variant)
        await case.registry.open()
        stack.push_async_callback(case.registry.close)
        plugins = await asyncio.to_thread(Plugins, root, db)
        original = await _previous(case, plugins)
        ids = [item["id"] for item in original]
        receipts, upgraded, grant = await _activate(case, stack, plugins, ids)
        all_ids = await _retry_and_replay(case, plugins, original, ids, receipts)
        await _verify_replay(case, plugins, ids, all_ids, upgraded, grant)
        return dict(
            migrations=[row["release_version"] for row in upgraded],
            pending_retries=2,
            retained_receipt_marks=[2, 2],
            required_effects=2,
            retained_grant=True,
            journal_entries=3,
            optional_effects=1,
            replay_copies=0,
        )


async def check(root, state):
    return {variant: await _upgrade(root, state, variant) for variant in ("standalone", "mixed")}
