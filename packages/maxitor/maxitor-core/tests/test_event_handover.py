"""Pause only the affected organization and keep the live sender until confirmation."""

import asyncio
import hashlib
import json
import secrets
from uuid import UUID, uuid4

import httpx
import pytest
from maxitor.core.datamodel.plugins.organization_journal_grant import OrganizationJournalGrantCoreEntity
from maxitor.core.plugins.actions.controlled_handover_action import ControlledHandoverAction, HandoverParams
from maxitor.core.plugins.handover_controller import HandoverController
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.sender import Sender
from maxitor_plugin_sdk.events.writer_handover import WriterHandover

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.domain import AssociationOne
from tests.events_host.fixtures import BIRCH, ORG, VERSION, Worker, observer, offered, period, service, subscribe
from tests.events_host.fixtures import database as database
from tests.events_host.fixtures import packaged as packaged
from tests.events_host.handover import prepare


@pytest.mark.asyncio
async def test_last_write_and_stale_completion():
    sender = Sender("notes/1", None)
    control = WriterHandover(sender)
    atlas, birch = str(uuid4()), str(uuid4())
    async with control.operation(atlas):
        pausing = asyncio.create_task(control.pause(atlas, "attempt", 1))
        await asyncio.sleep(0)
        ticket = sender.submit({"id": str(uuid4()), "organization_id": atlas})
    await asyncio.sleep(0.01)
    assert not pausing.done()
    async with control.operation(birch):
        sender.submit({"id": str(uuid4()), "organization_id": birch})
    sender._confirm(1)
    assert ticket.done()
    proof = await pausing
    assert await control.valid(proof)
    with pytest.raises(RuntimeError):
        async with control.operation(atlas):
            pytest.fail("admitted a paused operation")
    assert not await WriterHandover(Sender("notes/1", None)).valid(proof)
    control.resume(proof)
    assert not await control.valid(proof)
    with pytest.raises(TimeoutError):
        await control.pause(birch, "partial", 0.03)
    async with control.operation(birch):
        assert sender.pending == 1


async def _check_switch_rollback(db, switch, control, installation, source):
    for table, stage, body in (
        ("effects", "INSERT", "RAISE EXCEPTION 'copy failure';"),
        ("effects", "INSERT", "NEW.total=999; RETURN NEW;"),
        ("organization_plugin", "UPDATE", "RAISE EXCEPTION 'activation failure';"),
    ):
        name = "app.organization_plugin" if table == "organization_plugin" else "reader_2_0_0.effects"
        await db.execute(f"""CREATE OR REPLACE FUNCTION app.interrupt() RETURNS trigger LANGUAGE plpgsql AS
                            $$BEGIN {body} END$$;
                            CREATE TRIGGER interrupt BEFORE {stage} ON {name} FOR EACH ROW EXECUTE FUNCTION app.interrupt();""")
        with pytest.raises(Exception, match=r"copy failure|differs|activation failure"):
            await switch()
        await db.execute(f"DROP TRIGGER interrupt ON {name}")
        assert await db.fetchval("SELECT count(*) FROM reader_2_0_0.effects WHERE organization_id=$1", ORG) == 0
        assert (
            await db.fetchval("SELECT plugin_version_id FROM organization_plugin WHERE id=$1", installation)
            == source
        )
        async with control.control.operation(ORG):
            assert not control.committed


async def test_compatible_switch_checks_every_backlogged_input_and_preserves_history(database):
    db = await observer(database)
    store = PluginRegistryStorage(connection_params=database["postgres"].replace("://postgres:", "://maxitor_installer:"))
    resources = {}

    async def receiver(request):
        return httpx.Response(200, json={"id": json.loads(request.content)["id"], "received": True})

    try:
        installation, source, target = await prepare(database, db)
        await store.open()
        params = HandoverParams(
            organization=ORG, installation=installation, source=source, target=target, digest="b" * 64
        )
        async with service(database, resources=resources) as client:
            events = [offered(name) for name in ("Renamed", "Renamed", "Added")]
            assert (await client.submit(events)).status_code == 200
            await db.execute("INSERT INTO reader_1_0_0.handled_events VALUES ($1,$2,2)", ORG, events[1]["id"])
            machine = EventMachine().machine
            sender = Sender("io.test.reader/1", client)
            pauses = []

            class Pauses(WriterHandover):
                async def pause(self, *args):
                    pauses.append(args[0])
                    return await super().pause(*args)

            control = HandoverController(params, sender.owner, Pauses(sender), 1)

            async def switch():
                return await machine.run(
                    Context(user=UserInfo(user_id="installer", roles=(InstallerRole,))),
                    ControlledHandoverAction(),
                    params,
                    {REGISTRY: store, "event_intake": resources["intake"], "handover": control},
                )

            with pytest.raises(ValueError, match="stale"):
                control.authorize(params.model_copy(update={"organization": UUID(BIRCH)}))
            assert (await switch()).blocked == {"Renamed": 2}
            assert not pauses
            assert not await db.fetchval("SELECT 1 FROM event_deliveries WHERE resolved_at IS NOT NULL")
            worker = Worker(database, receiver)
            assert (await worker.step()).status == "delivered"
            assert (await switch()).blocked == {"Renamed": 1}
            await subscribe(db, target, "Renamed", ordinal=1)
            await _check_switch_rollback(db, switch, control, installation, source)
            assert (await switch()).switched
            assert (await switch()).switched
            assert (
                await db.fetchval("SELECT plugin_version_id FROM organization_plugin WHERE id=$1", installation)
                == target
            )
            assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolved_at IS NULL") == 2
            assert (
                await db.fetchval(
                    "SELECT plugin_version_id FROM organization_plugin WHERE organization_id=$1 AND plugin_version_id=$2",
                    BIRCH,
                    source,
                )
                == source
            )
            for table in ("handled_events", "effects", "event_receipt_marks", "effects_versions"):
                assert await db.fetch(
                    f"SELECT * FROM reader_1_0_0.{table} WHERE organization_id=$1", ORG
                ) == await db.fetch(f"SELECT * FROM reader_2_0_0.{table} WHERE organization_id=$1", ORG)
            assert await db.fetchval("SELECT total FROM reader_2_0_0.effects WHERE organization_id=$1", BIRCH) == 99
            assert (
                await db.fetchval(
                    "SELECT saved_mark FROM reader_1_0_0.event_receipt_marks WHERE organization_id=$1", BIRCH
                )
                == 7
            )
            assert await db.fetchval("SELECT count(*) FROM reader_2_0_0.handled_events") == 1
            for _ in range(2):
                assert (await worker.step()).status == "delivered"
    finally:
        await store.close()
        await db.close()


@pytest.mark.parametrize("database", ["writer"], indirect=True)
async def test_writer_requires_a_core_confirmation_but_no_live_subscriber(database):
    db = await observer(database)
    store = PluginRegistryStorage(connection_params=database["postgres"].replace("://postgres:", "://maxitor_installer:"))
    resources = {}
    try:
        _, _, foreign = await prepare(database, db)
        # This test changes the source major version while the required reader stays compatible.
        await db.execute("UPDATE plugin_dependency SET version_range='>=1,<3' WHERE passport_id='io.test.notes'")
        await store.open()
        plugin = await db.fetchval("SELECT plugin_id FROM plugin_version WHERE id=$1", VERSION)
        current = await db.fetchval(
            "SELECT id FROM organization_plugin WHERE plugin_id=$1 AND organization_id=$2", plugin, ORG
        )
        target = uuid4()
        await db.execute("INSERT INTO plugin_version VALUES ($1,$2,'next','2.0.0',$3)", target, plugin, "c" * 64)
        with pytest.raises(ValueError, match="incompatible"):
            await store.handover_version(foreign, str(plugin))
        async with service(database, resources=resources) as client:

            class MissingReply:
                lost = False

                async def submit(self, records):
                    reply = await client.submit(records)
                    if not self.lost:
                        self.lost = True
                        raise httpx.ReadError("lost after acceptance")
                    return reply

            params = HandoverParams(
                organization=ORG, installation=current, source=VERSION, target=target, digest="c" * 64
            )
            sender = Sender("io.test.notes/1", MissingReply())
            control = HandoverController(params, sender.owner, WriterHandover(sender), 0.04)
            machine = EventMachine().machine

            async def switch():
                return await machine.run(
                    Context(user=UserInfo(user_id="installer", roles=(InstallerRole,))),
                    ControlledHandoverAction(),
                    params,
                    {REGISTRY: store, "event_intake": resources["intake"], "handover": control},
                )

            record = offered("Renamed")
            ticket = sender.submit(record)
            assert await sender.step() > 0
            with pytest.raises(TimeoutError):
                await switch()
            assert not ticket.done() and sender.pending == 1
            assert await db.fetchval("SELECT plugin_version_id FROM organization_plugin WHERE id=$1", current) == UUID(
                VERSION
            )
            control.timeout = 3
            async with control.control.operation(ORG):
                switching = asyncio.create_task(switch())
                await asyncio.sleep(0.02)
                assert not switching.done()
            assert await sender.step() == 0
            assert (await asyncio.wait_for(switching, 4)).switched
            assert ticket.done() and sender.pending == 0
            assert await db.fetchval("SELECT count(*) FROM event_acceptances WHERE id=$1", record["id"]) == 1
            assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolved_at IS NULL") == 1
            assert await db.fetchval("SELECT plugin_version_id FROM organization_plugin WHERE id=$1", current) == target
            async with control.control.operation(BIRCH):
                assert await db.fetchval(
                    "SELECT plugin_version_id FROM organization_plugin WHERE organization_id=$1 AND plugin_id=$2",
                    BIRCH,
                    plugin,
                ) == UUID(VERSION)
    finally:
        await store.close()
        await db.close()


async def test_controlled_renewal_requires_exact_org_installation_and_digest():
    params = HandoverParams(organization=uuid4(), installation=uuid4(), source=uuid4(), target=uuid4(), digest="a" * 64)
    approval = OrganizationJournalGrantCoreEntity.partial(
        organization_id=params.organization,
        organization_plugin=AssociationOne(id=str(params.installation)),
        plugin_version=AssociationOne(id=str(params.target)),
        generation=uuid4(),
        wheel_digest=params.digest,
        ended_at=None,
    )
    current = approval

    async def renew(scope):
        assert scope == params
        return current

    sender = Sender("journal/1", None)
    control = HandoverController(params, sender.owner, WriterHandover(sender), 1, renew)
    assert await control.approval(params) == approval.generation
    for mismatch in (
        {"wheel_digest": "b" * 64},
        {"organization_id": uuid4()},
        {"plugin_version": AssociationOne(id=str(uuid4()))},
        {"organization_plugin": AssociationOne(id=uuid4())},
    ):
        current = approval.model_copy(update=mismatch)
        assert await control.approval(params) is None


@pytest.mark.parametrize("database", ["stateless"], indirect=True)
async def test_stateless_replacements_and_returns_verify_both_sides(database):
    from tests.events_host.handover import exercise_stateless
    db = await observer(database)
    try:
        await exercise_stateless(database, db)
    finally:
        await db.close()



@pytest.mark.parametrize("database,into_optional", [("to-optional", True), ("to-required", False)], indirect=["database"])
async def test_kind_change_cannot_inherit_pending_inputs_at_the_same_path(database, into_optional):
    db = await observer(database)
    store = PluginRegistryStorage(connection_params=database["postgres"].replace("://postgres:", "://maxitor_installer:"))
    resources = {}

    async def receiver(request):
        return httpx.Response(200, json={"id": json.loads(request.content)["id"], "received": True})

    try:
        installation, source, target = await prepare(database, db)
        optional = target if into_optional else source
        await db.execute("DELETE FROM plugin_dependency WHERE plugin_version_id=$1", optional)
        await db.execute(
            """INSERT INTO plugin_optional_dependencies(plugin_version_id,passport_id,provider_name,version_range)
               VALUES ($1,'io.test.notes','notes','>=1,<2')""", optional,
        )
        if not into_optional:
            await period(db, installation, "Added")
            await period(db, installation, "Renamed")
        await subscribe(db, source, "any", ordinal=2, writer="core")
        await subscribe(db, target, "any", ordinal=1, writer="core")
        web = secrets.token_hex(24)
        async with service(database, credentials={"web": hashlib.sha256(web.encode()).hexdigest()}, service_key=web) as core:
            earlier = offered("InvitationAcceptedEvent", fields=dict(
                organization_id=ORG, invitation_id=str(uuid4()), user_id=str(uuid4()), account_id=str(uuid4()), is_admin=False
            ))
            assert (await core.submit([earlier])).status_code == 200
        await store.open()
        params = HandoverParams(organization=ORG, installation=installation, source=source, target=target, digest="b"*64)
        async with service(database, resources=resources) as client:
            assert (await client.submit([offered("Added")])).status_code == 200
            sender = Sender("io.test.reader/1", client)
            control = HandoverController(params, sender.owner, WriterHandover(sender), 1)
            machine = EventMachine().machine

            async def switch():
                return await machine.run(
                    Context(user=UserInfo(user_id="installer", roles=(InstallerRole,))),
                    ControlledHandoverAction(), params,
                    {REGISTRY: store, "event_intake": resources["intake"], "handover": control},
                )

            assert await db.fetchval("SELECT count(*) FROM event_deliveries") == 2
            assert (await switch()).blocked == {"Added": 1}
            assert not await db.fetchval("SELECT 1 FROM event_deliveries WHERE resolved_at IS NOT NULL")
            worker = Worker(database, receiver)
            assert (await worker.step()).status == "delivered"
            assert (await switch()).blocked == {"Added": 1}
            assert (await worker.step()).status == "delivered"
            assert (await switch()).switched
            assert await db.fetchval("SELECT count(*) FROM plugin_event_periods WHERE ended_at IS NULL") == int(into_optional)
            assert (await client.submit([offered("Added")])).status_code == 200
            assert await db.fetchval(
                "SELECT optional_period_id IS NOT NULL FROM event_deliveries WHERE position=3"
            ) is into_optional
    finally:
        await store.close()
        await db.close()
