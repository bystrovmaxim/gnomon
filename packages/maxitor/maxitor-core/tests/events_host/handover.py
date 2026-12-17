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
        ALTER TABLE plugin_version ADD COLUMN state text DEFAULT 'active',ADD COLUMN deployed_at timestamptz DEFAULT now(),
          ADD COLUMN schema_name text;
        UPDATE plugin_version SET service_key_hash='hash', schema_name='reader_'||replace(version,'.','_')
          WHERE plugin_id='{plugin}';
        ALTER TABLE organization_plugin ADD COLUMN plugin_id uuid,ADD COLUMN updated_at timestamptz;
        UPDATE organization_plugin op SET plugin_id=v.plugin_id FROM plugin_version v WHERE op.plugin_version_id=v.id;
        ALTER TABLE organization_plugin_versions ADD COLUMN plugin_id uuid,ADD COLUMN updated_at timestamptz,
          ADD COLUMN author_id uuid,ADD COLUMN operation text, ADD COLUMN closed_by uuid, ADD COLUMN closed_operation text;
        CREATE TABLE organization_versions(organization_id uuid,valid_from_at timestamptz,valid_to_at timestamptz);
        CREATE TABLE user_versions(LIKE organization_versions);
        CREATE TABLE boundary_versions(LIKE organization_versions);
        CREATE TABLE boundary_user_versions(LIKE organization_versions);
        GRANT USAGE ON SCHEMA app TO maxitor_installer;
        GRANT SELECT ON organization_versions,user_versions,boundary_versions,boundary_user_versions,plugin,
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
