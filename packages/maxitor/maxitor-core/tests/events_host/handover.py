"""Prepare two fixture releases and grant the installer only its normal version rights."""

from uuid import uuid4

from tests.events_host.fixtures import BEGIN, BIRCH, ORG, install, publish, subscribe


async def prepare(database, db):
    await publish(db, "Renamed")
    await publish(db, "Added")
    installation, source = await install(db, "io.test.reader")
    await subscribe(db, source, "Renamed")
    await subscribe(db, source, "Added", ordinal=1)
    plugin = await db.fetchval("SELECT plugin_id FROM plugin_version WHERE id=$1", source)
    target = uuid4()
    await db.execute("INSERT INTO plugin_version VALUES ($1,$2,'hash','2.0.0',$3)", target, plugin, "b" * 64)
    await db.execute("INSERT INTO plugin_dependency VALUES ($1,'io.test.notes')", target)
    await subscribe(db, target, "Added")
    pair = uuid4()
    await db.execute("INSERT INTO organization_plugin VALUES ($1,$2,$3,'enabled')", pair, BIRCH, source)
    await db.execute(
        "INSERT INTO organization_plugin_versions VALUES ($1,$2,$3,'enabled',$4,NULL)", pair, BIRCH, source, BEGIN
    )
    password = database["postgres"].split("@")[0].rsplit(":", 1)[1]
    await db.execute(f"""ALTER ROLE maxitor_installer LOGIN PASSWORD '{password}';
        ALTER ROLE maxitor_installer SET search_path=app;
        ALTER TABLE plugin ADD COLUMN title text DEFAULT 'Fixture';
        UPDATE plugin SET name='notes' WHERE passport_id='io.test.notes';
        ALTER TABLE plugin_dependency ADD COLUMN id uuid DEFAULT gen_random_uuid(),ADD COLUMN version_range text DEFAULT '>=0';
        CREATE TABLE plugin_optional_dependencies(id uuid DEFAULT gen_random_uuid(),plugin_version_id uuid,passport_id text,
            provider_name text,version_range text,created_at timestamptz DEFAULT now(),updated_at timestamptz);
        CREATE TABLE plugin_node(id uuid,plugin_version_id uuid,full_name text,parent text,position int,node_order int,
            title text,icon text,page text,each_source text,each_key text,roles text[],opens text);
        ALTER TABLE plugin_version ADD COLUMN core_range text DEFAULT '>=4,<5';
        ALTER TABLE plugin_version ADD COLUMN state text DEFAULT 'active',ADD COLUMN deployed_at timestamptz DEFAULT now(),
          ADD COLUMN schema_name text;
        UPDATE plugin_version SET service_key_hash='hash', schema_name='reader_'||replace(version,'.','_')
          WHERE plugin_id='{plugin}';
        ALTER TABLE organization_plugin ADD COLUMN plugin_id uuid,ADD COLUMN updated_at timestamptz,
          ADD COLUMN reason text,ADD COLUMN installed_by uuid,ADD COLUMN created_at timestamptz DEFAULT now();
        UPDATE organization_plugin op SET plugin_id=v.plugin_id FROM plugin_version v WHERE op.plugin_version_id=v.id;
        ALTER TABLE organization_plugin_versions ADD COLUMN plugin_id uuid,ADD COLUMN updated_at timestamptz,
          ADD COLUMN reason text,ADD COLUMN installed_by uuid,ADD COLUMN created_at timestamptz DEFAULT now(),
          ADD COLUMN author_id uuid,ADD COLUMN operation text, ADD COLUMN closed_by uuid, ADD COLUMN closed_operation text;
        UPDATE organization_plugin_versions h SET plugin_id=v.plugin_id FROM plugin_version v WHERE v.id=h.plugin_version_id;
        UPDATE organization_plugin_versions SET created_at=valid_from_at;
        CREATE TABLE organization_versions(organization_id uuid,valid_from_at timestamptz,valid_to_at timestamptz);
        CREATE TABLE user_versions(LIKE organization_versions);
        CREATE TABLE boundary_versions(LIKE organization_versions);
        CREATE TABLE boundary_user_versions(LIKE organization_versions);
        GRANT USAGE ON SCHEMA app TO maxitor_installer;
        GRANT SELECT ON organization_versions,user_versions,boundary_versions,boundary_user_versions,plugin,
          plugin_node,plugin_dependency,plugin_optional_dependencies,plugin_event_journals,
          plugin_event_names,plugin_event_channels,plugin_event_levels,plugin_event_subscriptions TO maxitor_installer;
        GRANT SELECT,INSERT,UPDATE ON plugin_version,organization_plugin,organization_plugin_versions TO maxitor_installer;
        GRANT CREATE ON DATABASE postgres TO maxitor_installer;
        SET ROLE maxitor_installer;
    """)
    for version in (1, 2):
        schema = f"reader_{version}_0_0"
        await db.execute(f"""CREATE SCHEMA {schema};
          CREATE TABLE {schema}.effects(organization_id uuid,id uuid,total int,PRIMARY KEY(organization_id,id));
          CREATE TABLE {schema}.effects_versions(organization_id uuid,id uuid,total int, valid_from_at timestamptz,valid_to_at timestamptz,
            valid_during tstzrange GENERATED ALWAYS AS (tstzrange(valid_from_at,valid_to_at,'[)')) STORED);
          CREATE TABLE {schema}.handled_events(organization_id uuid,id uuid,queue_position bigint);
          CREATE TABLE {schema}.event_receipt_marks(organization_id uuid,id uuid,saved_mark bigint);""")
    await db.execute("RESET ROLE")
    for org, count in ((ORG, 2), (BIRCH, 7)):
        await db.execute("INSERT INTO reader_1_0_0.effects VALUES($1,$2,$3)", org, uuid4(), count)
        await db.execute("INSERT INTO reader_1_0_0.event_receipt_marks VALUES($1,$1,$2)", org, count)
    await db.execute("""INSERT INTO reader_1_0_0.effects_versions
                        SELECT organization_id,id,total-1,'2025-01-01'::timestamptz,'2026-01-01'::timestamptz FROM reader_1_0_0.effects
                        UNION ALL SELECT organization_id,id,total,'2026-01-01'::timestamptz,NULL::timestamptz FROM reader_1_0_0.effects""")
    await db.execute("INSERT INTO reader_2_0_0.effects VALUES ($1,$2,99)", BIRCH, uuid4())
    return installation, source, target


async def exercise_stateless(database, db):
    """Change either side and compare the projected connections against a fresh selection read."""
    import pytest
    from maxitor.core.plugins.actions.controlled_handover_action import ControlledHandoverAction, HandoverParams
    from maxitor.core.plugins.actions.review_plugin_change_action import ReviewChangeParams, ReviewPluginChangeAction
    from maxitor.core.plugins.handover_controller import HandoverController
    from maxitor.core.plugins.installer_role import InstallerRole
    from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
    from maxitor_plugin_sdk.events.machine import EventMachine
    from maxitor_plugin_sdk.events.sender import Sender
    from maxitor_plugin_sdk.events.writer_handover import WriterHandover
    from tests.events_host.fixtures import service

    from aoa.action_machine.context import Context, UserInfo

    await prepare(database, db)
    ids = {}
    for name in ("catalog", "board"):
        plugin, installation, first, second = (uuid4() for _ in range(4))
        ids[name] = installation, first, second
        await db.execute("INSERT INTO plugin VALUES ($1,$2,$3)", plugin, f"io.test.{name}", name)
        for number, release in enumerate((first, second), 1):
            await db.execute(
                "INSERT INTO plugin_version VALUES ($1,$2,'hash',$3,$4)",
                release,
                plugin,
                f"{number}.0.0",
                str(number) * 64,
            )
        await db.execute(
            """INSERT INTO organization_plugin(id,organization_id,plugin_id,plugin_version_id,state)
                         VALUES ($1,$2,$3,$4,'enabled')""",
            installation,
            ORG,
            plugin,
            first,
        )
        await db.execute(
            """INSERT INTO organization_plugin_versions
            (id,organization_id,plugin_id,plugin_version_id,state,valid_from_at,created_at) VALUES ($1,$2,$3,$4,'enabled',$5,$5)""",
            installation,
            ORG,
            plugin,
            first,
            BEGIN,
        )
    await db.execute(
        """INSERT INTO plugin_optional_dependencies(plugin_version_id,passport_id,provider_name,version_range)
                     VALUES ($1,'io.test.catalog','catalog','>=1,<2'),($2,'io.test.catalog','catalog','>=2,<3')""",
        *ids["board"][1:],
    )
    store = PluginRegistryStorage(
        connection_params=database["postgres"].replace("://postgres:", "://maxitor_installer:")
    )
    await store.open()
    resources = {}
    machine = EventMachine().machine
    actor = Context(user=UserInfo(user_id="installer", roles=(InstallerRole,)))

    async def read(name, number, mode):
        installation = ids[name][0]
        plan = await machine.run(
            actor,
            ReviewPluginChangeAction(),
            ReviewChangeParams(
                organization=str(ORG), installation=str(installation), version=str(ids[name][number]), mode=mode
            ),
            {REGISTRY: store.get_wrapper_class()(store)},
        )
        return plan.effects[-1]

    try:
        async with service(database, resources=resources) as client:
            for name, start, end, reason in (
                ("catalog", 1, 2, "version"),
                ("board", 1, 2, "connected"),
                ("catalog", 2, 1, "version"),
                ("board", 2, 1, "connected"),
            ):
                installation, source, target = ids[name][0], ids[name][start], ids[name][end]
                params = HandoverParams(
                    organization=ORG, installation=installation, source=source, target=target, digest=str(end) * 64
                )
                sender = Sender(f"io.test.{name}/{start}", client)
                control = HandoverController(params, sender.owner, WriterHandover(sender), 2)
                projected = await read(name, end, "switch")
                assert [edge.reason for edge in projected.edges] == [reason]
                result = await machine.run(
                    actor,
                    ControlledHandoverAction(),
                    params,
                    {REGISTRY: store, "event_intake": resources["intake"], "handover": control},
                )
                assert result.switched
                actual = await read(name, end, "enable")
                assert actual.edges == projected.edges and actual.pages == projected.pages
                assert [(m.passport_id, m.version_id) for m in actual.members] == [
                    (m.passport_id, m.version_id) for m in projected.members
                ]
                old = next(m for m in projected.members if m.installation == str(installation))
                current = next(m for m in actual.members if m.installation == str(installation))
                assert current.period > old.period

            # A peer changes after review but before the sender confirms its pause.
            class ChangedPeer(WriterHandover):
                async def pause(self, *args):
                    proof = await super().pause(*args)
                    await db.execute("UPDATE organization_plugin SET state='removed' WHERE id=$1", ids["board"][0])
                    await db.execute(
                        "UPDATE organization_plugin_versions SET valid_to_at=clock_timestamp() WHERE id=$1 AND valid_to_at IS NULL",
                        ids["board"][0],
                    )
                    return proof

            row, left, right = ids["catalog"]
            params = HandoverParams(organization=ORG, installation=row, source=left, target=right, digest="2" * 64)
            sender = Sender("io.test.catalog/1", client)
            control = HandoverController(params, sender.owner, ChangedPeer(sender), 2)
            with pytest.raises(ValueError, match="stale handover effects"):
                await machine.run(
                    actor,
                    ControlledHandoverAction(),
                    params,
                    {REGISTRY: store, "event_intake": resources["intake"], "handover": control},
                )
            async with control.control.operation(ORG):
                assert not control.committed
            assert await db.fetchval("SELECT plugin_version_id FROM organization_plugin WHERE id=$1", row) == left
            assert not (await read("catalog", 1, "enable")).edges
    finally:
        await store.close()
