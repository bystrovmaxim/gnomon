"""A real Notes publication, its owner guard and the operator's two independent installations."""

import json
import os
import secrets
import subprocess
import time
from datetime import UTC, datetime
from uuid import UUID, uuid4

import asyncpg
import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from jwt.algorithms import OKPAlgorithm
from maxitor.core.plugins.ddl import build_statements
from maxitor_notes.actions.delete_note_action import DeleteNoteAction, DeleteNoteParams
from maxitor_notes.actions.publish_notes_action import PublishNotesAction, PublishNotesParams, PublishResolutionParams
from maxitor_notes.actions.rollback_publication_action import RollbackPublicationAction, RollbackPublicationParams
from maxitor_notes.app import create_app
from maxitor_notes.events import NotesPublishedEvent, PublicationRolledBackEvent
from maxitor_notes.notes_refusal_error import NotesRefusalError
from maxitor_notes.organization_member import OrganizationMember
from maxitor_notes.passport import PASSPORT
from maxitor_notes.storage.notes_storage import NOTES_CONNECTION_KEY, NotesStorage
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from maxitor_plugin_sdk.plugin_schema import read_plugin_schema, reference_statements
from maxitor_plugin_sdk.references import VerifiedReferenceScope
from maxitor_plugin_sdk.references.reference_request import ReferenceRequest
from maxitor_plugin_sdk.roles import MemberRole

from aoa.action_machine.context import Context
from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from aoa.action_machine.runtime.tools_box import ToolsBox

ORG, ACTOR, EDITOR, OWNER_ID, RELEASE = (uuid4() for _ in range(5))
CONSUMERS = {"task": (uuid4(), uuid4()), "project": (uuid4(), uuid4())}
PERIOD = datetime.now(UTC)
AUTHORITY = InstallationAuthority(organization_id=ORG, installation_id=OWNER_ID, release=RELEASE, enabled_since=PERIOD)
GATEWAY = Ed25519PrivateKey.generate()


@pytest.fixture(scope="module")
def dsn():
    """The test owns the only PostgreSQL instance it can reach."""
    password = secrets.token_hex(18)
    cid = subprocess.check_output(
        ["docker", "run", "--detach", "--rm", "--tmpfs", "/var/lib/postgresql/data", "-p", "127.0.0.1::5432",
         "--env", "POSTGRES_PASSWORD", "postgres:16"],
        env={**os.environ, "POSTGRES_PASSWORD": password}, text=True,
    ).strip()
    try:
        for _ in range(100):
            if not subprocess.run(["docker", "exec", cid, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"], capture_output=True).returncode:
                break
            time.sleep(0.2)
        address = subprocess.check_output(["docker", "port", cid, "5432/tcp"], text=True).strip()
        yield f"postgresql://postgres:{password}@{address}/postgres"
    finally:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True, check=True)


@pytest.fixture
async def notes(dsn, monkeypatch):
    db = await asyncpg.connect(dsn)
    store = NotesStorage(connection_params=dsn)
    await store.open()
    try:
        await db.execute("""
            DROP SCHEMA public CASCADE;
            CREATE SCHEMA public;
            CREATE EXTENSION btree_gist;
            CREATE TABLE member (id uuid PRIMARY KEY, organization_id uuid);
            CREATE FUNCTION change_time(uuid) RETURNS timestamptz LANGUAGE plpgsql AS $$
            BEGIN PERFORM pg_advisory_xact_lock(hashtext('organization:' || $1::text)); RETURN clock_timestamp(); END $$;
            CREATE FUNCTION watermark(uuid) RETURNS timestamptz LANGUAGE sql AS $$ SELECT clock_timestamp() $$;
            CREATE FUNCTION member_name(uuid,uuid,timestamptz) RETURNS text LANGUAGE sql AS $$ SELECT 'Anna'::text $$;
            CREATE FUNCTION member_organization(text,uuid) RETURNS uuid LANGUAGE sql AS
                $$ SELECT organization_id FROM member WHERE id=$2 AND $1='atlas' $$;
        """)
        await db.execute(f"""
            CREATE FUNCTION plugin_write_selection(uuid)
            RETURNS TABLE(installation_id uuid, release_id uuid, state text, enabled_since timestamptz)
            LANGUAGE sql AS $$
                SELECT '{OWNER_ID}'::uuid, '{RELEASE}'::uuid, 'enabled', '{PERIOD.isoformat()}'::timestamptz WHERE $1='{ORG}'::uuid
            $$;
        """)
        await db.execute("INSERT INTO member(id,organization_id) VALUES($1,$3),($2,$3)", ACTOR, EDITOR, ORG)
        for statement in build_statements(read_plugin_schema(PASSPORT.with_name("schema.yaml"))):
            await db.execute(statement)
        for statement in reference_statements(("owner",)):
            await db.execute(statement)
        await db.execute(
            "INSERT INTO reference_admissions (organization_id,id,organization_plugin_id,admission_epoch,"
            "reference_admission_state,maintenance_operation_id,created_at,updated_at) VALUES ($1,$2,$3,1,'open',NULL,now(),NULL)",
            ORG, uuid4(), OWNER_ID,
        )
        machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
        async with store.write_transaction():
            item, _ = await store.add_item(str(ORG), "December launch", str(ACTOR), "AddItemAction")
        key = json.loads(OKPAlgorithm.to_jwk(GATEWAY.public_key()))
        key.update(kid="core", use="sig", alg="EdDSA")
        monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _client: {"keys": [key]})
        monkeypatch.setenv("MAXITOR_REVIEWED_RELEASE", str(RELEASE))
        app = create_app(dsn=dsn, jwks_url="https://test.invalid/jwks", machine=machine)

        async def runner(scope, receive, send):
            # The runner admitted the local test process. The SDK still authenticates the entire request.
            scope.setdefault("state", {})["maxitor_reference_verified"] = True
            await app(scope, receive, send)

        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=runner), base_url="https://notes.test",
        ) as client:
            yield db, store, machine, item, client
    finally:
        await store.close()
        await db.close()


async def run(notes, action, params, actor=ACTOR):
    _, store, machine, _, _ = notes
    user = OrganizationMember(user_id=str(actor), session_id="tab", roles=(MemberRole,), organization="atlas", installation=AUTHORITY)
    return await machine.run(Context(user=user), action, params, {NOTES_CONNECTION_KEY: store})


async def publish(notes, actor=ACTOR, choice=None):
    return await run(notes, PublishNotesAction(), PublishNotesParams(
        item_id=notes[3], title="Launch", comment="Reviewed", resolutions=[choice] if choice else None,
    ), actor)


async def rollback(notes, revision):
    return await run(notes, RollbackPublicationAction(), RollbackPublicationParams(
        item_id=notes[3], to_revision=revision, title="Earlier plan", comment="Restore draft base",
    ))


async def add(notes, text):
    db, store, _, item, _ = notes
    async with store.write_transaction():
        await store.add_note_change(str(ORG), item, str(ACTOR), text, "AddNoteAction")
    return str(await db.fetchval("SELECT note_id FROM note_change WHERE body=$1", text))


async def remove(notes, key, revision):
    return await run(notes, DeleteNoteAction(), DeleteNoteParams(item_id=notes[3], note_id=key, base_revision=revision))


async def gateway(notes, source, suffix, data=None):
    """Send one short-lived, request-bound delegation from a controlled consumer through the Notes adapter."""
    root = "/p/notes/api/atlas"
    path = root + "/references/v1/" + suffix
    method, body = ("GET", b"") if data is None else ("POST", json.dumps(data).encode())
    parsed = ReferenceRequest.parse(method, path, body, root=root)
    service = parsed.purpose in ("confirm", "release", "cancel", "status")
    consumer, release_id = CONSUMERS[source]
    passport = "io.test." + source
    binding = VerifiedReferenceScope(
        purpose=parsed.purpose, organization_id=ORG, user_id=None if service else ACTOR, owner_organization_plugin_id=OWNER_ID,
        owner_release_id=RELEASE, owner_period=PERIOD, consumer_organization_plugin_id=consumer,
        consumer_release_id=release_id, consumer_period=PERIOD, request_digest=parsed.digest,
    )
    instant = int(time.time())
    token = jwt.encode({
        "iss": "maxitor", "aud": "io.github.bystrovmaxim.notes", "org": "atlas", "sid": "tab",
        "iat": instant, "exp": instant + 45, "purpose": "delegated", "source": passport,
        "roles": ["service"] if service else ["member"], "sub": "plugin:" + passport if service else str(ACTOR),
        "reference": binding.model_dump(mode="json"), **AUTHORITY.model_dump(mode="json"),
    }, GATEWAY, algorithm="EdDSA", headers={"kid": "core"})
    return await notes[4].request(method, path, content=body, headers={"authorization": "Bearer " + token, "content-type": "application/json"})


async def protect(notes, key, source, label):
    target = await gateway(notes, source, f"targets/note?key={key}&source={source}&relation=brief")
    assert target.status_code == 200, target.text
    operation = {
        "operation_id": str(uuid4()), "generation": str(uuid4()), "target": target.json(),
        "source": {"type": source, "key": label, "lifetime": str(uuid4())}, "relation": "brief",
        "slot": {"id": str(uuid4()), "key": "brief", "version": 0},
    }
    response = await gateway(notes, source, "reserve", operation)
    assert response.status_code == 200, response.text
    if source == "task":
        confirmation = {**operation, "originating_operation_id": operation["operation_id"], "outcome": "saved", "resulting_slot_version": 1}
        response = await gateway(notes, source, "confirm", confirmation)
        assert response.status_code == 200, response.text
    return operation


async def release(notes, operation):
    evidence = {
        **operation, "operation_id": str(uuid4()), "originating_operation_id": operation["operation_id"],
        "slot": {**operation["slot"], "version": 1}, "outcome": "removed", "resulting_slot_version": 2,
    }
    response = await gateway(notes, operation["source"]["type"], "release", evidence)
    assert response.status_code == 200, response.text


async def snapshot(db):
    return tuple([await db.fetch(f"SELECT to_jsonb(row_data) AS data FROM {table} row_data ORDER BY to_jsonb(row_data)")
                  for table in ("note", "note_versions", "note_change", "note_change_versions", "revision",
                                "revision_versions", "reference_targets", "protected_references")])


async def test_two_installations_protect_a_private_deletion_and_a_rollback(notes, monkeypatch):
    db, store, _, _, _ = notes
    await add(notes, "First note")
    await publish(notes)
    key = await add(notes, "Launch checklist")
    await publish(notes)
    await remove(notes, key, 2)
    await add(notes, "Second draft change")
    assert await db.fetchval("SELECT body FROM note WHERE id=$1", UUID(key)) == "Launch checklist"
    events = []

    async def capture(_box, _channel, _message, event, *args, **kwargs):
        if isinstance(event, NotesPublishedEvent | PublicationRolledBackEvent):
            events.append(event)

    monkeypatch.setattr(ToolsBox, "info", capture)
    task = await protect(notes, key, "task", "42")
    project = await protect(notes, key, "project", "15")
    for blocker in (task, project):
        before = await snapshot(db)
        for operation, args in ((publish, (notes,)), (rollback, (notes, 1))):
            with pytest.raises(NotesRefusalError) as blocked:
                await operation(*args)
            answer = blocked.value
            assert answer.status == 409 and answer.reason == "reference_in_use"
            assert answer.body == {
                "error": "reference_in_use", "message": "This note is still in use.",
                "target_locator": answer.body["target_locator"],
            }
            assert answer.body["target_locator"] and key not in answer.body["target_locator"]
            assert await snapshot(db) == before
            assert not events
        await release(notes, blocker)
    before = await snapshot(db)
    original = store.write_revision

    async def interrupt(*args, **kwargs):
        await original(*args, **kwargs)
        raise RuntimeError("before publication commit")

    monkeypatch.setattr(store, "write_revision", interrupt)
    with pytest.raises(RuntimeError, match="before publication commit"):
        await publish(notes)
    assert await snapshot(db) == before
    assert not events
    monkeypatch.setattr(store, "write_revision", original)
    assert (await publish(notes)).number == 3
    assert len(events) == 1
    assert not await db.fetchval("SELECT EXISTS (SELECT 1 FROM note WHERE id=$1)", UUID(key))
    assert not await db.fetchval("SELECT EXISTS (SELECT 1 FROM note_change)")
    assert await db.fetchval("SELECT closed_at FROM reference_targets WHERE target_key=$1", key)


async def test_an_overwrite_never_bypasses_the_guard_but_give_up_keeps_the_text_edit(notes):
    db, store, _, item, _ = notes
    key = await add(notes, "Original")
    await publish(notes)
    await remove(notes, key, 1)
    await add(notes, "Independent")
    blocker = await protect(notes, key, "task", "42")
    lifetime = await db.fetchval("SELECT id FROM reference_targets WHERE target_key=$1", key)
    async with store.write_transaction():
        await store.edit_note(str(ORG), item, key, "Edited", "Original", 1, str(EDITOR), "EditNoteAction")
    assert (await publish(notes, EDITOR)).number == 2
    assert await db.fetchval("SELECT id FROM reference_targets WHERE target_key=$1 AND closed_at IS NULL", key) == lifetime
    before = await snapshot(db)
    with pytest.raises(NotesRefusalError) as conflict:
        await publish(notes)
    assert conflict.value.reason == "conflicts"
    with pytest.raises(NotesRefusalError) as protected:
        await publish(notes, choice=PublishResolutionParams(note_id=key, choice="overwrite"))
    assert protected.value.reason == "reference_in_use"
    assert await snapshot(db) == before
    assert (await publish(notes, choice=PublishResolutionParams(note_id=key, choice="give_up"))).number == 3
    assert await db.fetchval("SELECT body FROM note WHERE id=$1", UUID(key)) == "Edited"
    assert await db.fetchval("SELECT EXISTS (SELECT 1 FROM note WHERE body='Independent')")
    await release(notes, blocker)

async def test_resolve_and_open_require_a_live_publication_original_lifetime_and_current_read_access(notes):
    db, _, _, item, _ = notes
    key = await add(notes, "Live text")
    query = f"key={key}&source=task&relation=brief"
    selection = "targets/note?" + query
    assert (await gateway(notes, "task", selection)).status_code == 404
    await publish(notes)
    first = (await gateway(notes, "task", selection)).json()
    opening = "targets/note/open?" + query + "&lifetime=" + first["lifetime"]
    answer = await gateway(notes, "task", opening)
    assert answer.status_code == 200 and answer.json() == {"panel": {"path": f"/items/{item}/published", "query": {"note": key}}}
    await db.execute("DELETE FROM member WHERE id=$1", ACTOR)
    revoked = await gateway(notes, "task", opening)
    assert revoked.status_code == 404 and item not in revoked.text
    await db.execute("INSERT INTO member(id,organization_id) VALUES ($1,$2)", ACTOR, ORG)
    await remove(notes, key, 1)
    await publish(notes)
    assert (await gateway(notes, "task", selection)).status_code == 404
    assert (await gateway(notes, "task", opening)).status_code == 404
    assert (await rollback(notes, 1)).number == 3
    second = (await gateway(notes, "task", selection)).json()
    assert second["key"] == key and second["lifetime"] != first["lifetime"]
    assert (await gateway(notes, "task", opening)).status_code == 404
    assert (await gateway(notes, "task", opening.replace(first["lifetime"], second["lifetime"]))).status_code == 200


async def test_an_absent_lifetime_is_an_integrity_failure_without_blocker_details(notes):
    db = notes[0]
    key = await add(notes, "Missing lifetime")
    await publish(notes)
    await remove(notes, key, 1)
    await db.execute("DELETE FROM reference_targets WHERE target_key=$1", key)
    before = await snapshot(db)
    with pytest.raises(NotesRefusalError) as missing:
        await publish(notes)
    assert missing.value.body == {"error": "reference_lifetime_mismatch"}
    assert await snapshot(db) == before
