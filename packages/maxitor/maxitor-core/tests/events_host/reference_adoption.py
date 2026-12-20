"""Test an additional consumer, distinct tenancies and both slot foreign keys in the deployed schema."""

from hashlib import sha256
from uuid import uuid4

import asyncpg

TASKS = "reference_tasks"
CALENDAR = "reference_calendar"


async def snapshot(case):
    db = case.db["notes"]
    package = case.notes_dir
    code = [(str(path.relative_to(package)), sha256(path.read_bytes()).hexdigest()) for path in sorted(package.rglob("*.py"))]
    assert code
    columns = await db.fetch("""
        SELECT c.relname, a.attname, a.atttypid::regtype::text, a.attnotnull
          FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
         WHERE c.relnamespace=current_schema()::regnamespace AND a.attnum>0 AND NOT a.attisdropped
         ORDER BY c.relname, a.attnum
    """)
    assert any(row["relname"] == "reference_targets" for row in columns)
    definitions = await db.fetch("""
        SELECT relname, conname AS name, pg_get_constraintdef(k.oid) AS definition
          FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid
         WHERE c.relnamespace=current_schema()::regnamespace
         UNION ALL
        SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname=current_schema()
         ORDER BY 1, 2, 3
    """)
    assert any(row["name"] == "protected_reference_target_state" for row in definitions)
    config = await case.host.admin.fetchrow("""
        SELECT i.id, i.state, i.plugin_version_id, v.schema_name, v.database_user, v.sha256,
               v.service_key_hash, p.passport_id, backend.address
          FROM organization_plugin i JOIN plugin_version v ON v.id=i.plugin_version_id
          JOIN plugin p ON p.id=v.plugin_id
          JOIN plugin_process backend ON backend.plugin_version_id=v.id AND backend.kind='backend'
         WHERE i.organization_id=$1 AND i.id=$2
    """, case.organization_id, case.installations["notes"])
    digest = sha256(case.notes_wheel.read_bytes()).hexdigest()
    assert config and config["sha256"] == digest and config["address"] == case.addresses["notes"]
    return code, digest, (columns, definitions), config


async def reject_bad_keys(case):
    db = case.db[TASKS]
    operations = await db.fetch("""
        SELECT id, reference_slot_id, subject_reference_attachment_id FROM reference_operations
        WHERE organization_id=$1 AND reference_action_code='attach' AND reference_operation_state='saved'
        ORDER BY created_at
    """, case.organization_id)
    first = operations[0]
    other = next(row for row in operations if row["reference_slot_id"] != first["reference_slot_id"])
    for field in ("subject_reference_attachment_id", "previous_reference_attachment_id"):
        async with db.transaction():
            assignment = ", reference_action_code='replace'" if field.startswith("previous") else ", reference_action_code='detach'"
            try:
                async with db.transaction():
                    await db.execute(
                        f"UPDATE reference_operations SET {field}=$3{assignment} WHERE organization_id=$1 AND id=$2",
                        case.organization_id, first["id"], other["subject_reference_attachment_id"],
                    )
            except asyncpg.ForeignKeyViolationError as refusal:
                assert refusal.constraint_name == "reference_operation_" + field.partition("_")[0]
            else:
                raise AssertionError("a generation from another slot was accepted")


async def check(case):
    before = await snapshot(case)
    await case.host.install_calendar()
    await case.start(CALENDAR)
    assert before == await snapshot(case)
    target = await case.note()
    item = case.item_id
    card = await case.create(CALENDAR, "22")
    await case.attach(CALENDAR, card, target)
    await case.drain(CALENDAR)
    await case.delete(item, target, 1)
    refusal = await case.publication(item)
    assert refusal.status_code == 409, refusal.text
    await case.detach(CALENDAR, await case.item(CALENDAR, "22"))
    await case.drain(CALENDAR)
    assert (await case.publish(item))["number"] == 2
    same = await case.note()
    task = await case.create(TASKS, "team/7")
    literal = await case.create(TASKS, "team%2F7")
    for source in (task, literal):
        await case.attach(CALENDAR, await case.item(CALENDAR, "22"), source["source"], index=1)
        linked = await case.item(CALENDAR, "22")
        assert linked["slots"][1]["target"]["key"] == source["source"]["key"]
        await case.detach(CALENDAR, linked, index=1)
        await case.drain(CALENDAR)
    for index in range(2):
        await case.attach(TASKS, await case.item(TASKS, "team/7"), same, index=index)
    await case.drain(TASKS)
    await reject_bad_keys(case)
    forged = case.edit_request(task, same, 0) | {"consumer_organization_plugin_id": str(uuid4())}
    assert not (await case.request(TASKS, "POST", "/references/attach", json=forged)).is_success
    record = await case.request(TASKS, "POST", "/references/remove", json={
        "source": task["source"], "operation_id": str(uuid4()),
    })
    assert record.is_success, record.text
    await case.drain(TASKS)
    await case.check_tenants(literal, same)
    return {"unchanged": ["code", "wheel", "schema", "configuration"], "calendar_alone": True, "foreign_keys": 2,
            "independent_slots": 2, "distinct_keys": ["team/7", "team%2F7"], "isolated_organizations": 2}
