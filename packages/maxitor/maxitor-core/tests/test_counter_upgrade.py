"""Exercise the installer's real, organization-scoped copy between two compatible Notes versions."""

from pathlib import Path
from uuid import UUID

import asyncpg
import pytest
from maxitor.core.plugins.ddl import build_statements
from maxitor.core.plugins.entities import PluginVersionCoreEntity
from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
from maxitor_plugin_sdk.plugin_schema import read_plugin_schema, with_receipts

from tests.events_host.plugin_database import ATLAS, BIRCH
from tests.events_host.plugin_database import postgres as postgres


@pytest.mark.asyncio
async def test_counter_and_receipts_survive_switch(postgres):
    dsn = postgres + "/postgres"
    tables = read_plugin_schema(
        Path(__file__).resolve().parents[3] / "maxitor-plugin-template/src/maxitor_notes/schema.yaml"
    )
    db = await asyncpg.connect(dsn)
    try:
        await db.execute("CREATE EXTENSION btree_gist; CREATE ROLE maxitor_installer")
        versions = []
        for schema in ("notes_0_19_0", "notes_0_19_1"):
            versions.append(PluginVersionCoreEntity.partial(schema_name=schema))
            await db.execute(
                f"CREATE SCHEMA {schema} AUTHORIZATION maxitor_installer; SET ROLE maxitor_installer; SET search_path TO {schema},public"
            )
            for sql in build_statements(with_receipts(tables)):
                await db.execute(sql)
            await db.execute("RESET ROLE")
        for org in (ATLAS, BIRCH):
            for table, field in (
                ("accepted_invitation_counts", "accepted_count"),
                ("event_receipt_marks", "saved_mark"),
                ("handled_events", "queue_position"),
            ):
                await db.execute(
                    f"INSERT INTO notes_0_19_0.{table} (id,organization_id,{field},created_at) VALUES ($1,$1,2,now())",
                    UUID(org),
                )
        store = PluginRegistryStorage(connection_params=dsn)
        await store.open()
        try:
            await store.copy_organization(UUID(ATLAS), *versions)
        finally:
            await store.close()
        for table, field in (
            ("accepted_invitation_counts", "accepted_count"),
            ("event_receipt_marks", "saved_mark"),
            ("handled_events", "queue_position"),
        ):
            rows = await db.fetch(f"SELECT organization_id,{field} FROM notes_0_19_1.{table}")
            assert [tuple(r) for r in rows] == [(UUID(ATLAS), 2)]
    finally:
        await db.close()
