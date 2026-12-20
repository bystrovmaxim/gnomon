"""Check maintenance on the same held, populated installations as the application journeys."""

import asyncio
import json
import logging
from dataclasses import replace
from uuid import UUID, uuid4

from maxitor.core.plugins.actions.check_reference_change_action import (
    CheckReferenceChangeAction,
    CheckReferenceChangeParams,
)
from maxitor.core.plugins.actions.read_plugin_access_action import AccessParams, ReadPluginAccessAction
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.storage.plugin_runtime_storage import PluginRuntimeStorage
from maxitor.core.roles import AccountRole
from maxitor.plugin_installer.reference_backend import PRIVATE, ReferenceBackend
from maxitor_plugin_sdk.references import ReferenceDeclarations
from maxitor_plugin_sdk.references.actions.recover_reference_admission_action import (
    RecoverReferenceAdmissionAction,
    RecoverReferenceAdmissionParams,
)
from maxitor_plugin_sdk.references.reference_domain_inventory import ReferenceDomainInventoryParams
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant

from aoa.action_machine.context import Context, UserInfo

from . import reference_build
from .reference_case import checked
from .reference_server import machine

TASKS, CALENDAR, NOTES = "reference_tasks", "reference_calendar", "notes"
INSTALLER = Context(user=UserInfo(user_id="installer", roles=(InstallerRole,)))


async def _selected(runtime, host):
    actor = str(host.accounts["admin"])
    async with host.registry.read_period(host.organization_code) as org:
        access = await runtime.run(
            Context(user=UserInfo(user_id=actor, roles=(AccountRole,))), ReadPluginAccessAction(),
            AccessParams(organization=org, account=actor, administration=True),
            {REGISTRY: PluginRegistryStorageWrapper(host.registry)},
        )
    assert {row.name for row in access.selections} == host.installations.keys()
    return {row.name: row for row in access.selections}


async def _hold(host, name, operation):
    store, schema = host.installers[name], host.schemas[name]
    org, installation = host.organization_id, host.installations[name]
    async with store.transaction():
        await store.lock_reference_gate(org, installation)
        (old,) = await store.reference_gates(schema, org)
        await store.close_reference_gate(schema, old, operation)
        (held,) = await store.reference_gates(schema, org)
        assert held.admission_epoch > old.admission_epoch and held.maintenance_operation_id == operation
        return held


async def _resume(host, name, gate):
    store = host.installers[name]
    async with store.transaction():
        await store.lock_reference_gate(host.organization_id, host.installations[name])
        await store.open_reference_gate(host.schemas[name], gate)


def _participant(runtime, host, selected, gate, inventory=None):
    name = selected.name
    who = ReferenceParticipant(host.organization_id, host.installations[name], host.releases[name],
                               selected.digest, selected.period, host.reference_roles[name])
    scope = ReferenceDomainInventoryParams(
        participant=who, operation_id=gate.maintenance_operation_id, epoch=gate.admission_epoch,
    )
    backend = ReferenceBackend(
        runtime, PluginRuntimeStorage(host.runtime, host.installer_dsn), host.schemas[name], who.release_id, who.digest, inventory,
    )
    return backend, scope


async def _adopt(case):
    """An old writer commits a publication without SDK identity just before the exclusive fence."""
    from maxitor_notes.actions.inventory_published_notes_action import InventoryPublishedNotesAction
    from maxitor_notes.storage.notes_storage import NOTES_CONNECTION_KEY, NotesStorage

    runtime, host = machine(), case.host
    db, organization = case.db[NOTES], host.organization_id
    selected = (await _selected(runtime, host))[NOTES]
    note = await case.note()
    async with db.transaction():
        await db.execute("SELECT pg_advisory_xact_lock_shared(hashtextextended($1::text,0))",
                         f"admission:{organization}:{host.installations[NOTES]}")
        # Only the isolated fixture's new, unreferenced publication predates adoption.
        assert await db.execute(
            "DELETE FROM reference_targets WHERE organization_id=$1 AND id=$2", organization, UUID(note["lifetime"]),
        ) == "DELETE 1"
        drain = asyncio.create_task(_hold(host, NOTES, uuid4()))
        async with asyncio.timeout(10):
            while not await db.fetchval(
                "SELECT EXISTS(SELECT FROM pg_stat_activity WHERE pg_backend_pid()=ANY(pg_blocking_pids(pid)))"
            ):
                assert not drain.done()
                await asyncio.sleep(0.01)
    gate = await drain

    async def inventory(scope):
        store = NotesStorage(connection_params=host.dsn[NOTES])
        await store.open()
        try:
            return await runtime.run(PRIVATE, InventoryPublishedNotesAction(), scope, {NOTES_CONNECTION_KEY: store})
        finally:
            await store.close()

    backend, scope = _participant(runtime, host, selected, gate, inventory)
    before = await backend.inspect(scope)
    assert all(target.key != note["key"] for target in before.targets)
    await backend.adopt(scope, (), ())
    after = await backend.inspect(scope)
    assert len(after.targets) == len(before.targets) + 1 and any(t.key == note["key"] for t in after.targets)
    await backend.adopt(scope, (), ())
    assert after == await backend.inspect(scope)
    # Quarantine is per installation. The unrelated owner and consumer continue to work.
    task = await case.create(TASKS, "held-owner")
    calendar = await case.create(CALENDAR, "held-consumer")
    await case.attach(CALENDAR, calendar, task["source"], index=1)
    await case.drain(CALENDAR)
    linked = await case.item(CALENDAR, "held-consumer")
    assert linked["slots"][1]["target"] == task["source"]
    await case.detach(CALENDAR, linked, index=1)
    await case.drain(CALENDAR)
    assert gate.admission_epoch == await db.fetchval(
        "SELECT admission_epoch FROM reference_admissions WHERE organization_id=$1 AND reference_admission_state='held'",
        organization,
    )
    await _resume(host, NOTES, gate)
    assert (await case.resolve(note["key"]))["lifetime"] != note["lifetime"]


async def _review(case, operation, expected):
    record = await case.db[TASKS].fetchrow(
        "SELECT subject_reference_attachment_id FROM reference_operations WHERE organization_id=$1 AND id=$2",
        case.organization_id, UUID(operation),
    )
    detail = await case.operator("operations", operation_id=operation, generation=str(record["subject_reference_attachment_id"]))
    (row,) = checked(detail)["operations"]
    assert row["decision"] == expected and row["consumer"] == TASKS and row["observed"] == "reserved"
    return {key: row[key] for key in ("generation", "operation_id", "observed", "attempt_id", "review")}


async def _repair(case, review, expected):
    """Rejected attempts leave a trace in core. Only a verified cancellation writes the owner audit."""
    reason = "Verify cancelled reference"
    seen = []
    handler = logging.Handler()
    handler.emit = lambda record: seen.append(record.getMessage()) if review["attempt_id"] in record.getMessage() else None
    logger = logging.getLogger()
    logger.addHandler(handler)
    try:
        result = await case.operator("repair", method="POST", **review, reason=reason)
    finally:
        logger.removeHandler(handler)
    assert result.status_code == expected, result.text
    audit = await case.db[NOTES].fetch(
        """SELECT reason, actor_id, reference_outcome_code FROM reference_repair_attempts
           WHERE organization_id=$1 AND owner_organization_plugin_id=$2 AND attempt_id=$3""",
        case.organization_id, case.installations[NOTES], UUID(review["attempt_id"]),
    )
    if expected == 409:
        assert not audit
        (entry,) = seen
        refusal = json.loads(entry)
        assert refusal["outcome"] == "refused" and refusal["reason"] == "reference_review_stale"
        assert refusal["account"] == str(case.host.accounts["admin"])
        assert refusal["organization"] == str(case.organization_id) and refusal["installation"] == str(case.installations[NOTES])
        assert all(refusal[field] == review[field] for field in ("operation_id", "generation", "attempt_id", "observed"))
        assert refusal["recorded_at"] and review["review"] not in entry and reason not in entry
    else:
        assert result.json()["outcome"] == "repaired" and result.json()["audit"]["reason"] == reason
        assert len(audit) == 1 and tuple(audit[0]) == (reason, case.host.accounts["admin"], "cancelled")
    state = await case.db[NOTES].fetchval(
        """SELECT protected_reference_state FROM protected_references
           WHERE organization_id=$1 AND consumer_organization_plugin_id=$2 AND reference_attachment_id=$3""",
        case.organization_id, case.installations[TASKS], UUID(review["generation"]),
    )
    assert state == ("cancelled" if expected == 200 else "reserved")


async def _interventions(case):
    tasks = case.faults[TASKS]
    scope = case.installations[TASKS], case.releases[TASKS]
    note = await case.note()
    body = case.edit_request(await case.create(TASKS, "under-review"), note)
    tasks.arm(*scope, after="reserve", offline=("confirm",))
    attach = asyncio.create_task(case.request(TASKS, "POST", "/references/attach", json=body))
    try:
        await asyncio.wait_for(tasks.arrived.wait(), 12)
        # Reserved but not yet saved. Absence of a terminal decision is not permission to cancel.
        await _repair(case, await _review(case, body["operation_id"], "missing"), 409)
        tasks.resume.set()
        assert checked(await attach)["outcome"] == "saved"
        await _repair(case, await _review(case, body["operation_id"], "live"), 409)
    finally:
        tasks.clear()
        await attach
    await case.tick(TASKS, retry=True)
    failed = case.edit_request(await case.create(TASKS, "lost-reservation"), note)
    tasks.arm(*scope, drop=("reserve",), offline=("cancel",))
    try:
        lost = await case.request(TASKS, "POST", "/references/attach", json=failed)
        assert lost.status_code == 502, lost.text
        stale = await _review(case, failed["operation_id"], "cancelled")
        await case.active(TASKS, False)
        assert not (await case.request(TASKS, "GET", "/items")).is_success
        assert not (await case.operator("operations", actor="member")).is_success
        await case.active(TASKS, True)
        assert (await case.item(TASKS, "under-review"))["slots"][0]["target"] == note
        await _repair(case, stale, 409)
        current = await _review(case, failed["operation_id"], "cancelled")
        assert current["review"] != stale["review"]
        await _repair(case, current, 200)
    finally:
        tasks.clear()
    await case.tick(TASKS, retry=True)
    await case.drain(TASKS)
    return note


async def _inspect(runtime, host, selected, gates):
    results = {}
    for name, gate in gates.items():
        backend, scope = _participant(runtime, host, selected[name], gate)
        results[name] = await backend.inspect(scope)
    return results


async def _preflight(runtime, host, selected, proofs):
    """Check precisely the participants requested for this operation, with and without complete evidence."""
    for name in (*selected, None):
        params = CheckReferenceChangeParams(
            organization=host.organization_id, selections=tuple(selected.values()), candidate=selected.get(name),
            operation="remove" if name else "remove_organization", operation_id=proofs[TASKS].operation_id,
        )
        missing = await runtime.run(INSTALLER, CheckReferenceChangeAction(), params, {})
        assert missing.reason == "reference_unverified"
        affected = tuple(p for p in proofs.values() if str(p.participant.installation_id) in missing.participants)
        if name is None:
            assert len(affected) == len(selected)
        elif name == "reference_projects":
            assert set(missing.participants) == {selected[name].installation, selected[NOTES].installation}
        scoped = params.model_copy(update={
            "inventories": affected, "epochs": tuple((p.participant.installation_id, p.epoch) for p in affected),
        })
        result = await runtime.run(INSTALLER, CheckReferenceChangeAction(), scoped, {})
        assert not result.allowed and result.reason == "reference_in_use"


async def _switch(runtime, host, selected, gates, before):
    """Use separate local copies in both layouts, keeping the pair fenced across the two selection changes."""
    _, wheel = reference_build._candidate(host.wheels[TASKS].parent / "project", host.runtime / "upgrade", "valid")
    candidate = await host.candidate(TASKS, wheel)
    identity, org = host.installations[TASKS], host.organization_id
    original, alternate = host.releases[TASKS], candidate["releases"]
    registry, local = host.installers[NOTES], host.installers[TASKS]
    roles = host.reference_roles[TASKS]
    assert roles == candidate["reference_roles"]
    assert before.attachments and before.pending
    old = selected[TASKS]
    removed = replace(old, references=ReferenceDeclarations(), version_id=str(alternate))
    decision = await runtime.run(INSTALLER, CheckReferenceChangeAction(), CheckReferenceChangeParams(
        organization=org, selections=tuple(selected.values()), operation="switch", candidate=removed,
    ), {})
    assert not decision.allowed and (await _selected(runtime, host))[TASKS] == old

    for left, right in ((original, alternate), (alternate, original)):
        operation = gates[TASKS].maintenance_operation_id
        async with registry.transaction():
            source = await registry.handover_version(left, str(host.plugins[TASKS]))
            target = await registry.handover_version(right, str(host.plugins[TASKS]))
            (release,) = await registry.releases([str(right)])
        row = selected[TASKS]
        proposed = replace(
            type(row).from_release(release, str(org), False), installation=str(identity), period=row.period,
        )
        decision = await runtime.run(INSTALLER, CheckReferenceChangeAction(), CheckReferenceChangeParams(
            organization=org, selections=tuple(selected.values()), operation="switch", candidate=proposed,
        ), {})
        assert decision.allowed, decision.reason
        async with local.transaction():
            await local.lock_reference_gate(org, identity)
            await local.transfer_references(org, identity, operation, source, target, roles, roles)
            (held,) = await local.reference_gates(target.schema_name, org)
        backend = ReferenceBackend(
            runtime, PluginRuntimeStorage(host.runtime, host.installer_dsn), target.schema_name, right, target.sha256,
        )
        who = replace(before.participant, release_id=right, digest=target.sha256)
        observed = await backend.inspect(ReferenceDomainInventoryParams(
            participant=who, operation_id=operation, epoch=held.admission_epoch,
        ))
        assert observed == replace(before, participant=who, epoch=held.admission_epoch, operation_id=operation)
        async with local.transaction():
            await local.lock_reference_gate(org, identity)
            await local.transfer_references(org, identity, operation, source, target, roles, roles, verify_only=True)
        async with registry.transaction():
            await registry.deployment_guard(organization=str(org))
            stamp = await registry.organization_lock(str(org))
            current = await registry.handover_installation(org, identity)
            assert current.plugin_version_id == str(left)
            await registry.update(
                "organization_plugin", {"organization_id": str(org), "id": str(identity)},
                {"plugin_version_id": str(right), "updated_at": stamp}, stamp, None, "ReviewFixtureCopy",
            )
        selected = await _selected(runtime, host)
        assert selected[TASKS].version_id == str(right)
        gates[TASKS] = held
    assert await host.db[TASKS].fetchval(
        f"SELECT bool_and(organization_id=$1) FROM reference_backup_{operation.hex}.reference_operations", org,
    )
    return selected


async def _verify(runtime, previous, current, peers):
    result = await runtime.run(PRIVATE, RecoverReferenceAdmissionAction(), RecoverReferenceAdmissionParams(
        selected=current.participant, operation_id=current.operation_id, epoch=current.epoch,
        previous=previous, current=current, required=tuple((p.participant, p.epoch) for p in peers), peers=peers,
    ), {})
    return result.verified


async def _restore(runtime, host, selected, gates, before, generation):
    """Restore a lagging owner alone, then an exact copy. The pre-restore checkpoint lives outside its database."""
    operation = uuid4()
    for name in selected:
        gates[name] = await _hold(host, name, operation)
    owner, org = host.db[NOTES], host.organization_id
    key = (org, host.installations[TASKS], generation)
    update = """UPDATE protected_references SET protected_reference_state=$4
                WHERE organization_id=$1 AND consumer_organization_plugin_id=$2 AND reference_attachment_id=$3"""
    # Simulate the older snapshot in the isolated fixture while both writers are held.
    assert await owner.execute(update, *key, "cancelled") == "UPDATE 1"
    stale = await _inspect(runtime, host, selected, gates)
    for name in (NOTES, TASKS):
        peers = tuple(p for k, p in stale.items() if k != name)
        assert not await _verify(runtime, before[name], stale[name], peers)
    assert await owner.fetchval(
        "SELECT reference_admission_state FROM reference_admissions WHERE organization_id=$1", org,
    ) == "held"
    assert await owner.execute(update, *key, "reserved") == "UPDATE 1"
    exact = await _inspect(runtime, host, selected, gates)
    for name in selected:
        peers = tuple(p for k, p in exact.items() if k != name)
        assert await _verify(runtime, before[name], exact[name], peers), name
    for name, gate in gates.items():
        await _resume(host, name, gate)


async def _unaffected(host):
    """Capture another organization's complete reference rows without exposing them in the report."""
    snapshots = {}
    for name, db in host.db.items():
        tables = await db.fetch(
            """SELECT c.relname FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid
               WHERE c.relkind='r' AND c.relnamespace=current_schema()::regnamespace AND a.attname='organization_id'"""
        )
        for table in tables:
            snapshots[name, table[0]] = await db.fetch(
                f'SELECT to_jsonb(r) FROM "{table[0]}" r WHERE organization_id=$1 ORDER BY 1', host.other_organization_id,
            )
    return snapshots


async def check(case):
    host = case.host
    unaffected = await _unaffected(host)
    await _adopt(case)
    note = await _interventions(case)
    tasks = case.faults[TASKS]
    tasks.arm(host.installations[TASKS], host.releases[TASKS], offline=("confirm",))
    try:
        await case.attach(TASKS, await case.create(TASKS, "maintenance"), note)
        runtime = machine()
        selected = await _selected(runtime, host)
        operation = uuid4()
        gates = {name: await _hold(host, name, operation) for name in selected}
        before = await _inspect(runtime, host, selected, gates)
        generation = next(
            link.generation for link in before[TASKS].attachments if link.source.key == "maintenance"
        )
        assert generation in before[NOTES].pending
        await _preflight(runtime, host, selected, before)
        selected = await _switch(runtime, host, selected, gates, before[TASKS])
        await _restore(runtime, host, selected, gates, before, generation)
    finally:
        tasks.clear()
    await case.tick(TASKS, retry=True)
    await case.drain(TASKS)
    assert (await case.item(TASKS, "maintenance"))["slots"][0]["target"] == note
    assert await _unaffected(host) == unaffected
    return {
        "ddl": host.ddl, "roles": host.roles, "clusters": len(set(host.systems.values())),
        "adoption": "drained", "outage": "independent", "unchanged_organization": True,
        "repair": {"missing": 409, "live": 409, "stale": 409, "cancelled": 200},
        "preflights": len(selected) + 1, "switches": ["refused", "forward", "back"],
        "restore": ["one-sided held", "verified reopen"],
    }
