"""Run the event registry migration on fresh and upgraded disposable PostgreSQL 16 clusters."""

from __future__ import annotations

import secrets
import subprocess
import time
from pathlib import Path

from maxitor.core.plugins.event_inventory import inventory_sql
from maxitor.core.schemas import CoreSchemas

CORE = Path(__file__).resolve().parents[1] / "maxitor/core"


def _run(upgrade: bool) -> str:
    container = subprocess.check_output(
        [
            "docker",
            "run",
            "--rm",
            "-d",
            "--network",
            "none",
            "--tmpfs",
            "/var/lib/postgresql/data",
            "-e",
            "POSTGRES_HOST_AUTH_METHOD=trust",
            "postgres:16",
        ],
        text=True,
    ).strip()

    def sql(text: str, role: str = "maxitor_core", *args: str) -> str:
        return subprocess.run(
            [
                "docker",
                "exec",
                "-i",
                container,
                "psql",
                "-XqAt",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                role,
                "-d",
                "postgres",
                *args,
            ],
            input=text,
            stdout=subprocess.PIPE,
            text=True,
            check=True,
        ).stdout.strip()

    try:
        for _ in range(120):
            ready = subprocess.run(
                ["docker", "exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"], capture_output=True
            )
            if ready.returncode == 0:
                break
            time.sleep(0.25)
        sql(
            (CORE / "bootstrap.sql").read_text(),
            "postgres",
            "-v",
            "core_password=" + secrets.token_hex(),
            "-v",
            "installer_password=" + secrets.token_hex(),
        )
        for folder in ("platform", "organization", "plugins"):
            for path in sorted((CORE / "migrations" / folder).glob("*.sql")):
                if upgrade and path.name == "0011_event_registry.sql":
                    sql("""
                    INSERT INTO plugin (id, passport_id, name, title, description, state, created_at)
                    VALUES (gen_random_uuid(), 'org.legacy', 'legacy', 'Legacy', 'Legacy', 'listed', now());
                    INSERT INTO plugin_version (id, plugin_id, version, purl, sha256, state, created_at)
                    SELECT gen_random_uuid(), id, '1.0.0', 'pkg:generic/legacy', repeat('a',64), 'active', now() FROM plugin;
                    """)
                sql(
                    f"BEGIN; SET LOCAL search_path TO {CoreSchemas().search_path(folder)};\n{path.read_text()}\nCOMMIT;"
                )
        assert sql("SELECT count(*) FROM plugin_event_captures;") == "0"
        assert sql("""
            SELECT has_table_privilege('maxitor_core','event_service_keys','UPDATE')
               AND NOT has_table_privilege('maxitor_installer','event_service_keys','SELECT')
               AND NOT has_table_privilege('maxitor_plugin','event_service_keys','SELECT');
        """) == "t"
        assert sql("SELECT count(*) FROM plugin_version;") == str(int(upgrade))
        assert (
            sql("""
            SELECT has_table_privilege('maxitor_installer','plugin_event_types','INSERT')
               AND has_table_privilege('maxitor_installer','plugin_event_type_versions','SELECT')
               AND NOT has_table_privilege('maxitor_installer','plugin_event_types','UPDATE')
               AND NOT has_table_privilege('maxitor_installer','organization_journal_grants','INSERT')
               AND NOT has_table_privilege('maxitor_plugin','plugin_event_subscriptions','SELECT');
        """)
            == "t"
        )
        # Exercise the real release query with both roles, including the legacy row.
        projection = f"SELECT count(*) FROM ({inventory_sql('plugins')}) reviewed;"
        assert sql(projection, "maxitor_installer") == sql(projection) == str(int(upgrade))
        # Copy constraints and indexes without needing unrelated account records as FK targets.
        sql("""
            CREATE TEMP TABLE grants_test (LIKE organization_journal_grants INCLUDING ALL);
            INSERT INTO grants_test (id, organization_id, organization_plugin_id, plugin_version_id,
                approved_by, wheel_digest, generation, started_at, created_at)
            VALUES (gen_random_uuid(), gen_random_uuid(), gen_random_uuid(), gen_random_uuid(),
                    gen_random_uuid(), repeat('a',64), gen_random_uuid(), now(), now());
            DO $body$ BEGIN
                INSERT INTO grants_test (id, organization_id, organization_plugin_id, plugin_version_id,
                    approved_by, wheel_digest, generation, started_at, created_at)
                SELECT gen_random_uuid(), organization_id, gen_random_uuid(), gen_random_uuid(),
                    approved_by, repeat('b',64), gen_random_uuid(), now(), now() FROM grants_test;
                RAISE EXCEPTION 'duplicate open grants were admitted';
            EXCEPTION WHEN unique_violation THEN NULL;
            END $body$;
            UPDATE grants_test SET ended_by=approved_by, ended_at=now();
            INSERT INTO grants_test (id, organization_id, organization_plugin_id, plugin_version_id,
                approved_by, wheel_digest, generation, started_at, created_at)
            SELECT gen_random_uuid(), organization_id, organization_plugin_id, gen_random_uuid(),
                approved_by, repeat('b',64), gen_random_uuid(), now(), now() FROM grants_test;
        """)
        if upgrade:
            sql(
                """
                BEGIN;
                INSERT INTO plugin_event_types (id, plugin_version_id, name, payload_schema, schema_digest, created_at)
                SELECT gen_random_uuid(), id, 'CreatedEvent', '{}', repeat('a',64), now() FROM plugin_version;
                INSERT INTO plugin_event_type_versions (id, plugin_version_id, name, payload_schema, schema_digest,
                    created_at, valid_from_at, operation)
                SELECT id, plugin_version_id, name, payload_schema, schema_digest, created_at, created_at, 'Review'
                FROM plugin_event_types;
                ROLLBACK;
            """,
                "maxitor_installer",
            )
            assert sql("SELECT count(*) FROM plugin_event_type_versions;") == "0"
        return sql("""
            SELECT table_name, column_name, data_type, is_nullable FROM information_schema.columns
            WHERE table_schema='plugins' ORDER BY table_name, ordinal_position;
        """)
    finally:
        subprocess.run(["docker", "stop", "--time", "3", container], check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    assert _run(False) == _run(True)
    print("PostgreSQL 16 fresh and upgrade columns, legacy release, rollback and privileges verified.")
