"""Build two reviewed versions with colliding tenant keys for both batch and worker checks."""

import json
import secrets
from uuid import uuid4

from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeParams
from maxitor.core.plugins.core_keys import core_keys
from maxitor.core.plugins.scram import scram_verifier
from maxitor.plugin_installer.loop import INSTALLER
from maxitor_plugin_sdk.events.projection import project

from tests.plugin_wheels import PASSPORT, wheel

BATCH_SCHEMA = """schema: 1
tables:
  note:
    description: One current note.
    columns:
      body: {type: text, nullable: false, description: Note text.}
  note_tag:
    description: A child kept under a live composite foreign key.
    columns:
      note_id: {type: uuid, nullable: false, description: Parent note.}
    indexes: [[note_id]]
    keys:
      - {columns: [note_id], table: note, references: [id]}
"""
BATCH_NAMES = ("notes_0_4_0", "notes_0_4_1")


async def batch_releases(core, store, wheels, alpha, beta):
    """Deploy two reviewed wheels and keep Alpha's uninterrupted handover in the registry."""
    from maxitor.core.plugins.removal_target import RemovalTarget

    actor, requester = await core.fetchrow('SELECT id,account_id FROM "user" WHERE organization_id=$1', alpha)
    plugin, installation = uuid4(), uuid4()
    old, current = sorted((uuid4(), uuid4()))
    target = RemovalTarget(alpha, plugin, installation, current, "run.aoa.maxitor.notes")
    await core.execute(
        """INSERT INTO plugin(id,passport_id,name,title,description,state,created_at)
           VALUES($1,$2,'notes','Notes','Fixture','listed',now())""", plugin, target.passport_id,
    )
    for namespace, release, version in zip(BATCH_NAMES, (old, current), ("0.4.0", "0.4.1"), strict=True):
        passport = PASSPORT.replace("0.4.0", version)
        passport = passport.replace("sdk: 1", "sdk: 2").replace("passport: 3", "passport: 7").replace("4.0,<5", "4.27,<5")
        graph = {"schema_version": "2.1", "event_source": {"writer": target.passport_id, "capture": False},
                 "nodes": [], "edges": []}
        dist = f"maxitor_notes-{version}.dist-info/"
        digest = wheels.put(wheel({
            "maxitor_notes-0.4.0.dist-info/METADATA": None,
            "maxitor_notes/event-contract.json": json.dumps(project(graph, version)),
            dist + "METADATA": (
                f"Metadata-Version: 2.1\nName: maxitor-notes\nVersion: {version}\nRequires-Dist: maxitor-plugin-sdk>=2.4,<3\n"
            ),
            dist + "entry_points.txt": (
                "[maxitor.plugins]\nnotes = maxitor_notes\n[maxitor.installation_writes]\n"
                "notes = maxitor_plugin_sdk.check_installation_write_action:CheckInstallationWriteAction\n"
            ),
            "maxitor_notes/maxitor-plugin.yaml": passport,
            "maxitor_notes/schema.yaml": BATCH_SCHEMA,
            "maxitor_notes/foreign-keys.yaml": """foreign_keys:
  - from: {table: note, columns: [organization_id]}
    to: {schema: core, table: organization, columns: [id]}
""",
        }))
        contents = wheels.contents(digest)
        assert contents.guarded_writes
        password = secrets.token_hex(24)
        async with store.transaction():
            schema = contents.plugin_schema()
            keys = core_keys(contents.file(contents.passport["database"]["foreign_keys"]), schema)
            await store.build_version(namespace, "plg_" + namespace, scram_verifier(password), schema, keys)
        await core.execute(
            """INSERT INTO plugin_version(id,plugin_id,version,purl,sha256,state,created_at,schema_name,database_user,deployed_at)
               VALUES($1,$2,$3,'pkg:generic/notes',$4,'active',now(),$5,$6,now())""",
            release, plugin, version, digest, namespace, "plg_" + namespace,
        )
    async with core.transaction():
        for org, installed in ((alpha, installation), (beta, uuid4())):
            await core.execute(
                """INSERT INTO organization_plugin
                   (organization_id,id,plugin_id,plugin_version_id,state,installed_by,created_at,updated_at)
                   VALUES($1,$2,$3,$4,'enabled',$5,now(),now()+interval '2 us')""",
                org, installed, plugin, current, actor,
            )
            await core.execute(
                """INSERT INTO organization_plugin_versions
                   (organization_id,id,plugin_id,plugin_version_id,operation,state,installed_by,
                    valid_from_at,valid_to_at,created_at,updated_at)
                   VALUES($1,$2,$3,$4,'RequestInstallAction','installing',$6,now(),now()+interval '1 us',now(),NULL),
                         ($1,$2,$3,$4,'DeployAndInstallAction','enabled',$6,now()+interval '1 us',now()+interval '2 us',
                          now(),now()+interval '1 us'),
                         ($1,$2,$3,$5,'ControlledHandoverAction','enabled',$6,now()+interval '2 us',NULL,now(),now()+interval '2 us')""",
                org, installed, plugin, old, current, actor,
            )
    return target, requester, password


async def accept_batches(core, store, machine, connections, target, requester):
    """Freeze the actual reviewed layouts and the exact installation transition as one fixture transaction."""
    from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeAction

    org, installed = target.organization, target.installation
    async with store.removal_snapshot():
        periods = await store.access_periods(org)
        enabled = next(row for row in periods if row.id == str(installed))
        assert enabled.valid_from_at == (await store.active_period(org, installed)).since
        review = await machine.run(INSTALLER, InspectRemovalScopeAction(), InspectRemovalScopeParams(
            organization=org, installation=installed, release=target.release, operation_id=uuid4(),
        ), connections)
    assert review.verified and review.guarded_writes and len(review.releases) == 2
    assert [(t.namespace, t.id) for t in review.tables] == [
        (namespace, table) for namespace in BATCH_NAMES for table in ("note_tag_versions", "note_tag", "note_versions", "note")
    ]
    async with core.transaction():
        for release in review.releases:
            await core.execute(
                """INSERT INTO plugin_removal_scopes
                   (id,organization_id,organization_plugin_id,plugin_version_id,wheel_digest,layout_digest,created_at)
                   VALUES(gen_random_uuid(),$1,$2,$3,$4,$5,now())""",
                org, installed, release.release, release.wheel_digest, release.layout_digest,
            )
        await core.execute(
            """UPDATE organization_plugin_versions SET valid_to_at=now()
               WHERE organization_id=$1 AND id=$2 AND valid_to_at IS NULL""", org, installed,
        )
        await core.execute(
            """UPDATE organization_plugin SET state='removing', updated_at=now() WHERE organization_id=$1 AND id=$2""",
            org, installed,
        )
        await core.execute(
            """INSERT INTO organization_plugin_versions
               (organization_id,id,plugin_id,plugin_version_id,operation,state,installed_by,valid_from_at,created_at,updated_at,author_id)
               SELECT organization_id,id,plugin_id,plugin_version_id,'RemovePluginAction',state,installed_by,now(),created_at,now(),$3
               FROM organization_plugin WHERE organization_id=$1 AND id=$2""", org, installed, requester,
        )
    return review.tables


async def batch_rows(installer, alpha, beta, *, revisions=2501, sizes=(80000, 2501)):
    """Beta reuses the same id, adjacent revision times and complete child key."""
    for namespace, size in zip(BATCH_NAMES, sizes, strict=True):
        for org, count in ((beta, size), (alpha, 1)):
            await installer.execute(
                f"""INSERT INTO {namespace}.note(organization_id,id,body,created_at)
                    SELECT $1,md5(i::text)::uuid,'fixture',now() FROM generate_series(1,$2::integer) i""", org, count,
            )
            await installer.execute(
                f"""INSERT INTO {namespace}.note_tag(organization_id,id,note_id,created_at)
                    SELECT organization_id,id,id,created_at FROM {namespace}.note WHERE organization_id=$1""", org,
            )
            await installer.execute(
                f"""INSERT INTO {namespace}.note_versions(organization_id,id,valid_from_at,valid_to_at,operation,body,created_at)
                    SELECT $1,md5((CASE WHEN i<=$3 THEN 1 ELSE i END)::text)::uuid,t,t+interval '1 second','edit','v',t
                    FROM (SELECT i,timestamptz '2023-01-01 UTC'+i*interval '1 second' t FROM generate_series(1,$2::integer) i) s""",
                org, max(revisions, count), revisions,
            )
        for name in ("note", "note_tag", "note_versions"):
            await installer.execute(f"VACUUM ANALYZE {namespace}.{name}")
    await installer.execute(
        """CREATE TEMP TABLE saved_copy AS SELECT * FROM notes_0_4_0.note_versions WHERE organization_id=$1""", alpha,
    )
