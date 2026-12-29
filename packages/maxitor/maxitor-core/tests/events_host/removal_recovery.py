"""Interrupt the real installer and restart the database without ever re-submitting an accepted removal."""

import asyncio
import hashlib
import json
from datetime import datetime
from itertools import pairwise
from urllib.parse import urlsplit

import asyncpg
from maxitor.core.plugins.actions.run_plugin_removal_action import RunPluginRemovalAction, RunPluginRemovalParams
from maxitor.core.plugins.removal_target import RemovalTarget
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY
from maxitor.core.schemas import identifier
from maxitor.plugin_installer.installer_context import installer_context
from maxitor.plugin_installer.settings import InstallerSettings

from . import installation
from .reference_case import checked
from .reference_server import machine
from .removal_controls import scenario


async def snapshot(case):
    """Fingerprint every physical tenant row in memory. Report counts only."""
    conn = case.db["notes"]
    tables = await conn.fetch(
        """SELECT table_name FROM information_schema.columns WHERE table_schema=current_schema()
           AND column_name='organization_id' ORDER BY table_name""",
    )
    counts, fingerprints = {}, {}
    for table in tables:
        name = table["table_name"]
        data = await conn.fetchrow(
            f"""SELECT count(1) AS total, jsonb_agg(to_jsonb(r) ORDER BY to_jsonb(r))::text AS rows
                FROM {identifier(name)} r WHERE organization_id=$1""", case.organization_id,
        )
        counts[name] = data["total"]
        fingerprints[name] = hashlib.sha256((data["rows"] or "").encode()).hexdigest()
    assert "note" in counts and "note_versions" in counts and "reference_admissions" in counts
    return counts, fingerprints


async def history(case):
    return await case.host.admin.fetch(
        """SELECT operation,author_id,valid_from_at,valid_to_at,state FROM organization_plugin_versions
           WHERE organization_id=$1 AND id=$2 AND state IN ('removing','removed') ORDER BY valid_from_at""",
        case.organization_id, case.installations["notes"],
    )


async def admission(case):
    row = await case.db["notes"].fetchrow(
        """SELECT id,organization_plugin_id,reference_admission_state,admission_epoch,maintenance_operation_id
           FROM reference_admissions WHERE organization_id=$1""", case.organization_id,
    )
    assert row and row["organization_plugin_id"] == case.installations["notes"]
    return row


async def owners(case):
    key = f"plugin-removal:{case.organization_id}:{case.host.plugins['notes']}"
    return await case.host.admin.fetch(
        """SELECT l.pid,s.state,s.xact_start FROM pg_locks l JOIN pg_stat_activity s ON s.pid=l.pid
           WHERE l.locktype='advisory' AND l.granted AND l.mode='ExclusiveLock' AND l.objsubid=1
           AND l.database=(SELECT oid FROM pg_database WHERE datname=current_database())
           AND l.classid::bigint=((hashtext($1)::bigint >> 32) & 4294967295)
           AND l.objid::bigint=(hashtext($1)::bigint & 4294967295)""", key,
    )


async def status(case, state="removing"):
    data = checked(await case.core_request("GET", f"/api/v1/organizations/{case.code}/plugins"))
    rows = [r for r in data["installed"] + data["removed"] if r["installation_id"] == str(case.installations["notes"])]
    assert len(rows) == 1 and rows[0]["state"] == state
    return rows[0]["removal"]


async def lost_reply(case):
    """Send an entire valid HTTP request and close the connection without reading any response."""
    plan = await case.review()
    assert plan["review"] and not plan["refusal"]
    endpoint = urlsplit(case.origin)
    body = json.dumps(dict(
        code=case.code, installation_id=plan["removal"]["installation_id"], name="notes",
        passport_id=case.host.passports["notes"], review=plan["review"],
    )).encode()
    _, writer = await asyncio.open_connection(endpoint.hostname, endpoint.port)
    headers = {"Host": endpoint.netloc, "Content-Type": "application/json", "Content-Length": len(body), **case.headers["admin"]}
    request = "POST /api/v1/plugins/remove HTTP/1.1\r\n" + "".join(f"{key}: {value}\r\n" for key, value in headers.items())
    writer.write(request.encode() + b"\r\n" + body)
    await writer.drain()
    writer.close()
    await writer.wait_closed()
    await case.wait(state="removing")
    assert len(await history(case)) == 1


async def restart_database(case):
    """Restart only this driver's persistent disposable cluster. Docker removes its volume on fixture cleanup."""
    state = case.child
    assert "-removal-recovery-" in state["id"]
    before = await case.host.admin.fetchval("SELECT pg_postmaster_start_time()")
    address = installation.address(state, 5432)
    await asyncio.to_thread(installation.docker, "restart", installation.verify(state, "db"))
    assert installation.address(state, 5432) == address
    async with asyncio.timeout(30):
        while True:
            try:
                admin = await asyncpg.connect(case.db_info["postgres"])
                break
            except (OSError, asyncpg.CannotConnectNowError, asyncpg.ConnectionDoesNotExistError):
                await asyncio.sleep(0.1)
    case.stack.push_async_callback(admin.close)
    assert await admin.fetchval("SELECT pg_postmaster_start_time()") > before
    for peer in case.peers:
        peer.host.admin = admin
        if "notes" in peer.db:
            peer.db["notes"] = await peer.schema_connection(peer.host.schemas["notes"])


async def stale_finalizer(case):
    """A late queued identity cannot begin another run on a completed installation."""
    target = RemovalTarget(
        case.organization_id, case.host.plugins["notes"], case.installations["notes"],
        case.releases["notes"], case.host.passports["notes"],
    )
    registry = PluginRegistryStorage(connection_params=case.host.installer_dsn)
    await registry.open()
    try:
        outcome = await machine().run(
            installer_context(InstallerSettings(dsn=case.host.installer_dsn)),
            RunPluginRemovalAction(), RunPluginRemovalParams(target=target), {REGISTRY: registry, WHEELS_CONNECTION_KEY: case.store},
        )
        assert outcome.outcome == "stale"
    finally:
        await registry.close()


async def claim_result(worker, after=0):
    async with asyncio.timeout(30):
        while len(worker.log("claim")) <= after:
            worker.alive()
            await asyncio.sleep(0.1)
    return worker.log("claim")[-1]["outcome"]


async def interrupted(worker, count):
    async with asyncio.timeout(30):
        while True:
            failures = [r for r in worker.log("interrupted") if r["action"] == "RunPluginRemovalAction"]
            if len(failures) >= count:
                return failures[-1]["reason"]
            worker.alive()
            await asyncio.sleep(0.1)


async def interrupt_pickup(case, original, open_gate):
    """Keep the original worker claim throughout a core restart and competing discovery."""
    worker, rival = case.installer, case.competitor
    async with case.pause("before_batch") as pickup:
        await case.scan()
        await pickup.reached()
        (owner,) = await owners(case)
        assert owner["xact_start"] is None
        initial = await status(case)
        assert initial["remaining_records"] == sum(original[0].values()) and not initial["resumed"]
        (case.folder / "count.offline").touch()
        try:
            assert (await status(case))["remaining_records"] is None
        finally:
            (case.folder / "count.offline").unlink()
        # Restart the HTTP service without releasing the installer's pinned advisory lock.
        await case.core_stack.aclose()
        await case.start_core()
        assert (await owners(case))[0]["pid"] == owner["pid"]
        await rival.start()
        assert await claim_result(rival) == "busy"
        await rival.stop()
        operations = [r["operation"] for r in await history(case)]
        assert operations == ["RemovePluginAction", "RemovalPickup"], operations
        # Startup quarantines the formerly selected release even though this installer could not claim it.
        held_gate = await admission(case)
        assert held_gate["id"] == open_gate["id"] and held_gate["reference_admission_state"] == "held"
        assert held_gate["admission_epoch"] == open_gate["admission_epoch"] + 1 and held_gate["maintenance_operation_id"]
        protected = await snapshot(case)
        assert original[0] == protected[0]
        assert {name for name, value in protected[1].items() if original[1][name] != value} == {"reference_admissions"}
        assert (await owners(case))[0]["pid"] == owner["pid"]
        await worker.stop()
    assert not await owners(case)
    assert (await status(case))["remaining_records"] is None
    return initial, protected


async def reject_changed_layout(case, protected):
    worker = case.installer
    # An extra table makes scope uncertain. The new installer may inspect but cannot erase or record a takeover.
    await case.db["notes"].execute("CREATE TABLE unexpected_removal_copy (id uuid PRIMARY KEY, organization_id uuid)")
    try:
        await worker.start()
        fault = await interrupted(worker, 1)
        assert fault in ("ValueError", "ActionError", "ActionExecutionError"), fault
        assert len(await history(case)) == 2 and not await owners(case)
    finally:
        await case.db["notes"].execute("DROP TABLE unexpected_removal_copy")
    assert await snapshot(case) == protected


async def interrupt_deletion(case, protected):
    worker = case.installer
    async with case.pause("within_batch") as deleting:
        await case.scan()
        await deleting.reached()
        (owner,) = await owners(case)
        assert owner["xact_start"] and await snapshot(case) == protected
        await restart_database(case)
        assert await snapshot(case) == protected and not await owners(case)
    await interrupted(worker, 2)


async def interrupt_completion(case):
    worker = case.installer
    async with case.pause("before_finish") as finishing:
        await case.scan()
        await finishing.reached()
        current = await status(case)
        assert current["remaining_records"] == 0 and current["resumed"] and current["completed_at"] is None
        assert not any((await snapshot(case))[0].values())
        await worker.stop()
    assert not await owners(case)
    await worker.start()
    assert await claim_result(worker) == "removed"
    await case.wait(scan=False)


async def verify_history(case, accepted, initial):
    completed = await history(case)
    assert [r["operation"] for r in completed] == [
        "RemovePluginAction", "RemovalPickup", "RemovalTakeover", "RemovalTakeover", "RemovalTakeover", "CompletePluginRemovalAction",
    ]
    assert all(r["author_id"] is None for r in completed[1:])
    assert all(left["valid_to_at"] == right["valid_from_at"] for left, right in pairwise(completed))
    final = await status(case, "removed")
    assert final["requested_by"] == initial["requested_by"] == "admin"
    assert datetime.fromisoformat(final["requested_at"]) == accepted["valid_from_at"]
    assert datetime.fromisoformat(final["completed_at"]) == completed[-1]["valid_from_at"]
    assert final["remaining_records"] == 0 and final["resumed"]
    await stale_finalizer(case)
    assert completed == await history(case) and not await owners(case)
    return completed


async def check(root, state):
    async with scenario(root, state, "recovery") as case:
        await case.note()
        await case.beta.note()
        beta = await snapshot(case.beta)
        await lost_reply(case)
        original = await snapshot(case)
        open_gate = await admission(case)
        assert open_gate["reference_admission_state"] == "open" and not open_gate["maintenance_operation_id"]
        (accepted,) = await history(case)
        assert accepted["author_id"] == case.host.accounts["admin"]
        assert accepted["operation"] == "RemovePluginAction"
        initial, protected = await interrupt_pickup(case, original, open_gate)
        await reject_changed_layout(case, protected)
        await interrupt_deletion(case, protected)
        await interrupt_completion(case)
        completed = await verify_history(case, accepted, initial)
        worker, rival = case.installer, case.competitor
        assert await snapshot(case.beta) == beta
        after, _ = await snapshot(case)
        batches = worker.log("batch")
        assert all(0 < batch["rows"] <= batch["limit"] for batch in batches)
        assert sum(b["rows"] for b in batches) == sum(original[0].values())
        return {
            "criterion": "SC-005", "expected": "one accepted removal, three takeovers, one verified completion",
            "actual": [r["operation"] for r in completed], "timestamps": [r["valid_from_at"].isoformat() for r in completed],
            "before": original[0], "after": after, "other_tenant_unchanged": beta[0], "batches": batches,
            "interruptions": ["before_batch", "within_batch", "before_finish"], "restarts": ["core", "installer", "postgres"],
            "claim_results": rival.log("claim") + worker.log("claim"),
            "lost_reply": "committed", "count_failure": "unknown", "changed_layout": "held", "late_finalizer": "stale",
            "requester_preserved": True, "startup_fence": "open to held, epoch advanced once",
        }
