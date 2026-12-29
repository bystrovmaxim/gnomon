"""Notes writes must retain the installation that authorized the request."""

from datetime import datetime

import pytest
from maxitor_notes.actions.add_item_action import AddItemAction, AddItemParams
from maxitor_notes.storage.notes_storage import NOTES_CONNECTION_KEY
from maxitor_plugin_sdk.roles import MemberRole

from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from tests.test_items import NOW, SEEN, _storage, script
from tests.test_notes_actions import ACME, ANN


@pytest.mark.parametrize("change", ["current", "missing", "organization", "installation", "release", "period", "disabled"])
async def test_each_save_rechecks_the_verified_installation_after_the_lock(change):
    from datetime import timedelta
    from uuid import UUID, uuid4

    from maxitor_notes.organization_member import OrganizationMember
    from maxitor_plugin_sdk.installation_authority import InstallationAuthority

    from aoa.action_machine.context import Context

    authority = InstallationAuthority(
        organization_id=UUID(ACME), installation_id=uuid4(), release=uuid4(), enabled_since=datetime.fromisoformat(SEEN),
    )
    current = {
        "installation_id": authority.installation_id, "release_id": authority.release,
        "state": "enabled", "enabled_since": authority.enabled_since,
    }
    answers = script()

    def answer(query, params):
        if "member_organization(" in query:
            return ACME
        if "pg_advisory_xact_lock(" in query:
            if change == "installation":
                current["installation_id"] = uuid4()
            if change == "release":
                current["release_id"] = uuid4()
            if change == "period":
                current["enabled_since"] += timedelta(microseconds=1)
            if change == "disabled":
                current["state"] = "disabled"
        if "plugin_write_selection(" in query:
            assert params == (UUID(ACME),)
            return [current.copy()]
        return answers(query, params)

    if change == "organization":
        authority = authority.model_copy(update={"organization_id": uuid4()})
    context = Context(user=OrganizationMember(
        user_id=ANN, session_id="s1", roles=(MemberRole,), organization="acme",
        installation=None if change == "missing" else authority,
    ))
    storage, connection = await _storage(answer)
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    request = machine.run(context, AddItemAction(), AddItemParams(title="Release"), {NOTES_CONNECTION_KEY: storage})
    if change == "current":
        assert (await request).changed_at == NOW
        queries = connection.queries()
        lock = next(i for i, query in enumerate(queries) if "pg_advisory_xact_lock(" in query)
        selection = next(i for i, query in enumerate(queries) if "plugin_write_selection(" in query)
        write = next(i for i, query in enumerate(queries) if query.startswith("INSERT"))
        assert queries.index("BEGIN") < lock < selection < write < queries.index("COMMIT")
    else:
        with pytest.raises(AccessDenied):
            await request
        assert not any(q.startswith(("INSERT", "UPDATE", "DELETE", "COMMIT")) for q in connection.queries())
    await storage.close()


async def test_a_verified_request_waiting_on_the_writer_lock_cannot_reach_the_reinstalled_notes(dsn, issuer):
    import asyncio
    from uuid import uuid4

    import asyncpg
    from fastapi.testclient import TestClient
    from maxitor_notes.app import create_app
    from plugin_database import ATLAS
    from plugin_issuer import KEYS, NOTES

    url = "/p/notes/api/atlas/items"
    headers = issuer.reader(NOTES)
    replacement = uuid4()
    db = await asyncpg.connect(dsn)
    try:
        await db.execute("""
            CREATE OR REPLACE FUNCTION change_time(uuid) RETURNS timestamptz LANGUAGE plpgsql AS $$
            BEGIN PERFORM pg_advisory_xact_lock(hashtext('organization:' || $1::text)); RETURN clock_timestamp(); END $$;
        """)
        with TestClient(create_app(dsn, KEYS)) as client:
            async with db.transaction():
                await db.fetchval("SELECT change_time($1)", ATLAS)
                delayed = asyncio.create_task(asyncio.to_thread(client.post, url, json={"title": "Original"}, headers=headers))
                async with asyncio.timeout(5):
                    while not await db.fetchval(
                        "SELECT EXISTS(SELECT 1 FROM pg_locks WHERE locktype='advisory' AND NOT granted "
                        "AND pg_backend_pid()=ANY(pg_blocking_pids(pid)))"
                    ):
                        await asyncio.sleep(.01)
                await db.execute("UPDATE active_writers SET installation_id=$1 WHERE organization_id=$2", replacement, ATLAS)
            assert (await delayed).status_code in (403, 404)
            assert not await db.fetchval("SELECT id FROM item")
            assert not await db.fetchval("SELECT id FROM item_versions")
            issuer.installation = str(replacement)
            assert client.post(url, json={"title": "New"}, headers=issuer.reader(NOTES)).status_code == 200
            assert await db.fetchval("SELECT title FROM item") == "New"
    finally:
        await db.close()
