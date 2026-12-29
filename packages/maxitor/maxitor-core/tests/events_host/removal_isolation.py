"""Remove a real Notes installation across releases, keeping a second tenant on the same deployment."""

import hashlib
import io
import json
import time
from uuid import uuid4

from .reference_case import checked
from .removal_controls import scenario


async def _snapshot(db, organization):
    """Compare every column including version metadata. No value leaves this test process."""
    names = await db.fetch(
        """SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
           JOIN pg_attribute a ON a.attrelid=c.oid AND a.attname='organization_id'
           WHERE n.nspname=current_schema() AND c.relkind='r' ORDER BY c.relname""",
    )
    assert names
    result = {}
    for (name,) in names:
        assert name.replace("_", "").isalnum()
        target = io.BytesIO()
        count = await db.copy_from_query(
            f'SELECT to_jsonb(t) FROM "{name}" AS t WHERE organization_id=$1 ORDER BY 1', organization, output=target,
        )
        result[name] = (int(count.split()[-1]), target.getvalue())
    return result


def _counts(snapshot):
    return {table: row[0] for table, row in snapshot.items()}


async def _volume(case):
    db = case.db["notes"]
    for tenant, size in ((case, 2501), (case.beta, 40000)):
        await db.execute(
            """WITH saved AS (
                 INSERT INTO item(organization_id,id,title,created_at,updated_at)
                 SELECT $1, ('10000000-0000-0000-0000-'||lpad(i::text,12,'0'))::uuid,
                        'Batch '||i, now(), now() FROM generate_series(1,$2::integer) AS i
                 RETURNING *)
               INSERT INTO item_versions(organization_id,id,title,created_at,updated_at,valid_from_at,author_id,operation)
               SELECT organization_id,id,title,created_at,updated_at,created_at,$3,'AddItemAction' FROM saved""",
            tenant.organization_id, size, tenant.host.accounts["admin"],
        )
    for table in ("item", "item_versions"):
        await db.execute(f"ANALYZE {table}")
    assert await db.fetchval(
        """SELECT count(*) FROM item a JOIN item b USING(id)
           WHERE a.organization_id=$1 AND b.organization_id=$2""", case.organization_id, case.beta.organization_id,
    ) == 2501


def _nodes(plan):
    yield plan
    for node in plan.get("Plans", []):
        yield from _nodes(node)


async def _plans(case):
    store = case.registry_installer
    async with store.transaction():
        layout = {t.id: t for t in await store.removal_layout(case.releases["notes"])}
    organization = case.organization_id
    db = case.db["notes"]
    transaction = db.transaction()
    await transaction.start()
    result = {}
    try:
        queries = {
            "lookup": ("SELECT id FROM item WHERE organization_id=$1 ORDER BY id LIMIT 1000", (organization,)),
            "count": ("SELECT count(*) FROM item_versions WHERE organization_id=$1", (organization,)),
            "history": (store.removal_batch_sql(layout["item_versions"]), (organization, 1000)),
            "foreign_key": ("SELECT id FROM note WHERE organization_id=$1 AND item_id=$2", (organization, uuid4())),
        }
        for label, (query, params) in queries.items():
            raw = await db.fetchval("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query, *params)
            plan = json.loads(raw)[0]["Plan"]
            nodes = list(_nodes(plan))
            searches = [node for node in nodes if "Index Name" in node]
            if label == "history":
                limits = [node["Actual Rows"] for node in nodes if node["Node Type"] == "Limit"]
                assert limits == [1000], "the removal query exceeded its physical batch"
            if label != "foreign_key":
                assert searches and all("organization_id" in node.get("Index Cond", "") for node in searches), label
                assert not any(node["Node Type"] == "Seq Scan" for node in nodes), label
            else:
                assert layout["item"].foreign_access
            result[label] = {
                "scans": [node["Node Type"] for node in nodes if "Scan" in node["Node Type"]],
                "shared_blocks": plan["Shared Hit Blocks"] + plan["Shared Read Blocks"],
            }
    finally:
        await transaction.rollback()
    return result


async def _published(case):
    note = await case.note()
    item = case.item_id
    await case.edit(item, note, "Second version", 1)
    assert (await case.publish(item))["number"] == 2
    case.item_bodies[note["key"]] = "Second version"
    await case.add(item)
    return item, note


async def _ambiguous(case, old):
    admin = case.host.admin
    org, installation = case.organization_id, case.installations["notes"]
    before = [await _snapshot(db, org) for db in (old, case.db["notes"])]
    # Only the disposable registry has this deliberate gap in its record of the previous release.
    sql = """UPDATE organization_plugin_versions SET operation=$3
             WHERE organization_id=$1 AND id=$2 AND state='enabled' AND valid_to_at IS NOT NULL"""
    assert await admin.execute(sql, org, installation, "UnverifiedOrigin") == "UPDATE 1"
    try:
        plan = await case.review()
        assert plan["refusal"] == "storage_unverified" and not plan["review"], plan["refusal"]
        assert before == [await _snapshot(db, org) for db in (old, case.db["notes"])]
    finally:
        assert await admin.execute(sql, org, installation, "DeployAndInstallAction") == "UPDATE 1"


async def _credential(case):
    tab = case.headers["admin"]
    return checked(await case.core_request("POST", "/api/v1/gateway/pass", json={
        "plugin": "notes", "organization": case.code, "kind": "backend", "method": "POST",
        "tab": tab["x-maxitor-tab"], "tab_revision": int(tab["x-maxitor-tab-revision"]),
    }))


async def _late(case, grant):
    url = grant["address"] + "/p/notes/api/" + case.code + "/items"
    response = await case.client.post(url, json={"title": "After cutoff"}, headers={"authorization": "Bearer " + grant["token"]})
    assert response.status_code in (401, 403, 404, 409), response.status_code


async def _fresh_home(case, previous):
    path = "/api/v1/gateway/pass"
    data = {"plugin": "notes", "organization": case.code, "kind": "backend", "method": "GET"}
    for selection in ({}, {"notes": str(previous)}):
        response = await case.core_request("POST", path, json={**data, "installations": selection})
        assert response.status_code == 404
    fresh = checked(await case.core_request("POST", path, json={
        **data, "installations": {"notes": str(case.installations["notes"])},
    }))
    assert fresh["address"] == case.addresses["notes"]
    result = await case.client.get(
        fresh["address"] + "/p/notes/api/" + case.code + "/lists/list_items",
        headers={"authorization": "Bearer " + fresh["token"]},
    )
    assert checked(result)["entries"] == []


async def _external(case):
    await case.host.install("dashboard")
    plan = await case.review("dashboard")
    impact = plan["removal"]
    assert impact["external"] and not impact["managed"] and plan["review"], impact["reasons"]
    assert "owner" in impact["storage_notice"] and "Backups" in impact["storage_notice"]
    start = len(case.installer.log("batch"))
    reply = checked(await case.confirm(plan, "dashboard"))
    assert reply == {"state": "removing"}
    await case.wait("dashboard")
    assert len(case.installer.log("batch")) == start
    assert "dashboard" not in case.db


async def _prepare_releases(case, old):
    """Review both versions, then prove a draft can still be saved before confirmation."""
    org, beta = case.organization_id, case.beta
    assert case.releases["notes"] == beta.releases["notes"]
    await _published(case)
    await _published(beta)
    await _volume(case)
    plans = await _plans(case)
    await case.upgrade_notes()
    db = case.db["notes"]
    assert db is not old and case.releases["notes"] != beta.releases["notes"]
    item, note = await _published(case)
    await _ambiguous(case, old)
    review = await case.review()
    assert review["review"] and not review["removal"]["reasons"], review["removal"]["reasons"]
    await case.edit(item, note, "Edit after review", 2)
    assert await db.fetchval(
        "SELECT count(*) FROM note_change WHERE organization_id=$1 AND body='Edit after review'", org,
    ) == 1
    return plans, review


async def _cutoff(case, old, before, original, review, grant):
    """Stop writes to this installation before the first deletion. Keep Beta writable during cleanup."""
    org, beta = case.organization_id, case.beta
    db = case.db["notes"]
    async with case.pause("after_batch") as between, case.pause("before_batch") as gate:
        accepted = checked(await case.confirm(review, typed="notes"))
        assert accepted == {"state": "removing"}
        await case.scan()
        await gate.reached()
        assert not case.installer.log("batch")
        assert all(_counts(rows)["item"] for rows in before)
        for conn, rows in zip((old, db), before, strict=True):
            assert await conn.fetchval("SELECT count(*) FROM item WHERE organization_id=$1", org) == rows["item"][0]
        await _late(case, grant)
        new = await case.request("notes", "POST", "/items", json={"title": "After cutoff"})
        assert new.status_code in (401, 403, 404, 409), new.status_code
        for operation in ("enable", "install", "cancel"):
            refusal = await case.core_request("POST", "/api/v1/plugins/" + operation, json={
                "code": case.code, "passport_id": case.host.passports["notes"], "review": review["review"],
            })
            assert refusal.status_code in (400, 403, 404, 409, 422)
        assert await _snapshot(old, beta.organization_id) == original
        (case.folder / "before_batch.reached").unlink()
        await between.reached()
        await beta.note()
        kept = await _snapshot(old, beta.organization_id)
        assert kept["note"][0] == original["note"][0] + 1
        for table, (_, data) in original.items():
            if data:
                assert set(data.splitlines()).issubset(kept[table][1].splitlines()), table
    return accepted, kept


async def _reinstall(case, identity, old, grant, review):
    await case.host.install("notes_next")
    assert case.installations["notes"] != identity and case.db["notes"] is not old
    await case.actor_headers()
    assert (await case.confirm(review)).status_code == 409
    await _late(case, grant)
    await _fresh_home(case, identity)
    listing = checked(await case.core_request("GET", f"/api/v1/organizations/{case.code}/plugins"))
    assert [x["installation_id"] for x in listing["removed"]] == [str(identity)]
    assert listing["removed"][0]["removal"]["remaining_records"] == 0
    assert any(row["installation_id"] == str(case.installations["notes"]) for row in listing["installed"])
    assert (await case.review())["review"]


async def check(root, state):
    started = time.monotonic()
    async with scenario(root, state, "isolation") as case:
        org, beta = case.organization_id, case.beta
        old = case.db["notes"]
        plans, review = await _prepare_releases(case, old)
        db = case.db["notes"]
        before = [await _snapshot(conn, org) for conn in (old, db)]
        assert all(rows["revision"][0] >= 2 and rows["note_change"][0] for rows in before)
        backup = case.folder / "before-removal.copy"
        backup.write_bytes(b"".join(data for rows in before for _, data in rows.values()))
        digest = hashlib.sha256(backup.read_bytes()).digest()
        original = await _snapshot(old, beta.organization_id)
        identity = case.installations["notes"]
        grant = await _credential(case)
        accepted, kept = await _cutoff(case, old, before, original, review, grant)
        await case.wait(scan=False)
        after = [await _snapshot(conn, org) for conn in (old, db)]
        assert all(not any(_counts(rows).values()) for rows in after)
        assert await _snapshot(old, beta.organization_id) == kept
        assert hashlib.sha256(backup.read_bytes()).digest() == digest
        batches = case.installer.log("batch")
        assert all(0 < batch["rows"] <= batch["limit"] for batch in batches)
        assert sum(batch["rows"] for batch in batches) == sum(sum(_counts(rows).values()) for rows in before)
        assert sum(batch["table"] == "item_versions" for batch in batches) >= 4
        await _reinstall(case, identity, old, grant, review)
        await _external(case)
        assert await _snapshot(old, beta.organization_id) == kept
        return {
            "before": [_counts(rows) for rows in before], "after": [_counts(rows) for rows in after],
            "beta": _counts(kept), "matching_keys": 2501, "batches": batches, "plans": plans,
            "identical_sources": case.identical_sources,
            "backup_unchanged": True, "external_batches": 0, "ambiguous": "storage_unverified",
            "confirmation": accepted, "fresh_installation": True, "stale_confirmation": 409,
            "duration_seconds": round(time.monotonic() - started, 2),
        }
