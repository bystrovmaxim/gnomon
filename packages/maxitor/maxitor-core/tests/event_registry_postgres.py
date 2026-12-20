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
        assert sql("""SELECT has_table_privilege('maxitor_installer','plugin_event_periods','SELECT')
           AND has_column_privilege('maxitor_installer','plugin_event_periods','started_at','INSERT')
           AND has_column_privilege('maxitor_installer','plugin_event_periods','ended_at','UPDATE')
           AND NOT has_column_privilege('maxitor_installer','plugin_event_periods','started_at','UPDATE')
           AND NOT has_column_privilege('maxitor_installer','plugin_event_periods','revoked_at','INSERT,UPDATE')
           AND NOT has_column_privilege('maxitor_installer','plugin_event_periods','reconciled_at','INSERT,UPDATE')
           AND NOT has_table_privilege('maxitor_installer','plugin_event_periods','DELETE')
           AND NOT has_table_privilege('maxitor_plugin','plugin_event_periods','SELECT')""") == "t"
        assert sql("SELECT count(*) FROM plugin_event_periods") == "0"
        # Exercise the real release query with both roles, including the legacy row.
        projection = f"SELECT count(*) FROM ({inventory_sql('plugins')}) reviewed;"
        assert sql(projection, "maxitor_installer") == sql(projection) == str(int(upgrade))
        # Run the deployed trigger against an isolated release and an installation.
        # No privileges on grants are required by an activation writer.
        sql("""
            CREATE TEMP TABLE plugin (id int, passport_id text);
            CREATE TEMP TABLE plugin_version (id int, plugin_id int, sha256 text);
            CREATE TEMP TABLE plugin_event_journals (plugin_version_id int, scope text);
            CREATE TEMP TABLE organization_plugin (id int, organization_id int, plugin_id int, plugin_version_id int, state text);
            CREATE TEMP TABLE organization_journal_grants (
                organization_id int, organization_plugin_id int, plugin_version_id int, wheel_digest text,
                started_at timestamptz, ended_at timestamptz);
            CREATE TRIGGER approval BEFORE INSERT OR UPDATE OF state, plugin_version_id ON organization_plugin
                FOR EACH ROW WHEN (NEW.state='enabled') EXECUTE FUNCTION plugins.require_journal_approval();
            INSERT INTO plugin VALUES (1, 'io.github.bystrovmaxim.event-log'), (2, 'test.other');
            INSERT INTO plugin_version VALUES (3,1,'first'),(4,1,'next'),(5,2,'ordinary');
            INSERT INTO plugin_event_journals VALUES (3,'organization'),(4,'organization');
            INSERT INTO organization_plugin VALUES (6,7,1,3,'installing'),(9,7,2,5,'enabled');
            DO $test$ BEGIN
                UPDATE organization_plugin SET state='enabled' WHERE id=6;
                RAISE EXCEPTION 'missing grant admitted';
            EXCEPTION WHEN check_violation THEN NULL;
            END $test$;
            INSERT INTO organization_journal_grants VALUES (7,6,3,'first',now(),NULL);
            UPDATE organization_plugin SET state='enabled' WHERE id=6;
            DO $test$ BEGIN
                UPDATE organization_plugin SET plugin_version_id=4 WHERE id=6;
                RAISE EXCEPTION 'old approval applied to a replacement';
            EXCEPTION WHEN check_violation THEN NULL;
            END $test$;
            UPDATE organization_journal_grants SET plugin_version_id=4,wheel_digest='next';
            UPDATE organization_plugin SET plugin_version_id=4 WHERE id=6;
            UPDATE organization_journal_grants SET ended_at=now();
            DO $test$ BEGIN
                UPDATE organization_plugin SET state='enabled' WHERE id=6;
                RAISE EXCEPTION 'closed approval admitted';
            EXCEPTION WHEN check_violation THEN NULL;
            END $test$;
        """)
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
