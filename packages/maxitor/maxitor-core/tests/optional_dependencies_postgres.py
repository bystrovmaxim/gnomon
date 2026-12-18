"""Run the optional registry migration on fresh and upgraded disposable PostgreSQL 16 clusters."""

from __future__ import annotations

import secrets
import subprocess
import time
from pathlib import Path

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
        required = """SELECT to_jsonb(d), to_jsonb(h)
                      FROM plugin_dependency d JOIN plugin_dependency_versions h USING (id)"""
        before = ""
        for folder in ("platform", "organization", "plugins"):
            for path in sorted((CORE / "migrations" / folder).glob("*.sql")):
                if upgrade and path.name == "0013_plugin_optional_dependencies.sql":
                    sql("""
                    INSERT INTO plugin (id, passport_id, name, title, description, state, created_at)
                    VALUES (gen_random_uuid(), 'org.legacy', 'legacy', 'Legacy', 'Legacy', 'listed', now());
                    INSERT INTO plugin_version (id, plugin_id, version, purl, sha256, state, created_at)
                    SELECT gen_random_uuid(), id, '1.0.0', 'pkg:generic/legacy', repeat('a',64), 'active', now() FROM plugin;
                    INSERT INTO plugin_dependency (id, plugin_version_id, passport_id, version_range, created_at)
                    SELECT gen_random_uuid(), id, 'org.required', '>=1,<2', created_at FROM plugin_version;
                    INSERT INTO plugin_dependency_versions
                        (id, valid_from_at, operation, plugin_version_id, passport_id, version_range, created_at)
                    SELECT id, created_at, 'CheckVersion', plugin_version_id, passport_id, version_range, created_at
                    FROM plugin_dependency;
                    """)
                    before = sql(required)
                    assert "org.required" in before
                if path.name == "0013_plugin_optional_dependencies.sql":
                    sql("ALTER SCHEMA plugins RENAME TO catalog_142; CREATE ROLE extension_test;", "postgres")
                    sql(
                        "ALTER ROLE maxitor_core SET search_path=catalog_142,organization,platform,extensions;"
                        "ALTER ROLE maxitor_installer SET search_path=catalog_142,organization,extensions;",
                        "postgres",
                    )
                sql(
                    f"BEGIN; SET LOCAL search_path TO {CoreSchemas(plugins='catalog_142' if path.name.startswith('0013') else 'plugins').search_path(folder)};\n{path.read_text()}\nCOMMIT;"
                )
        assert sql("SELECT count(*) FROM plugin_version;") == str(int(upgrade))
        assert sql(required) == before
        assert sql("SELECT count(*) FROM plugin_optional_dependencies;") == "0"
        facts = "SELECT approved_at_review, approved_now, same_generation FROM installing_approvals_view;"
        assert not sql(facts, "maxitor_installer")
        assert (
            sql("""SELECT bool_and(has_table_privilege('maxitor_installer',relation,'SELECT')
             AND has_table_privilege('maxitor_installer',relation,'INSERT') = (relation <> 'installing_approvals_view')
             AND NOT has_table_privilege('maxitor_installer',relation,'UPDATE,DELETE')
             AND NOT has_table_privilege('maxitor_plugin',relation,'SELECT,INSERT,UPDATE,DELETE')
             AND NOT has_table_privilege('extension_test',relation,'SELECT,INSERT,UPDATE,DELETE')
             AND obj_description(relation::regclass,'pg_class') IS NOT NULL
             AND col_description(relation::regclass,ordinal_position) IS NOT NULL)
          FROM (SELECT table_name relation,ordinal_position FROM information_schema.columns
                WHERE table_schema='catalog_142' AND table_name IN ('plugin_optional_dependencies',
                   'plugin_optional_dependency_versions','installing_approvals_view')) c;""")
            == "t"
        )
        assert (
            sql("""SELECT has_table_privilege('maxitor_installer','organization_journal_grants','SELECT')
                     OR has_table_privilege('maxitor_installer','organization_journal_grant_versions','SELECT')""")
            == "f"
        )
        sql(
            """
          DO $test$ DECLARE owner uuid:=gen_random_uuid(); release uuid:=gen_random_uuid(); edge uuid:=gen_random_uuid();
          BEGIN
            BEGIN
              INSERT INTO plugin(id,passport_id,name,title,description,state,created_at)
                VALUES(owner,'io.test.temp','temp','Temp','Temp','listed',now());
              INSERT INTO plugin_version(id,plugin_id,version,purl,sha256,state,created_at)
                VALUES(release,owner,'1.0.0','pkg:generic/temp',repeat('a',64),'active',now());
              INSERT INTO plugin_optional_dependencies VALUES(edge,release,'io.test.peer','peer','>=1',now(),NULL);
              INSERT INTO plugin_optional_dependency_versions
                (id,valid_from_at,operation,plugin_version_id,passport_id,provider_name,version_range,created_at)
                VALUES(edge,now(),'Review',release,'io.test.peer','peer','>=1',now());
              BEGIN
                INSERT INTO plugin_optional_dependency_versions
                  (id,valid_from_at,valid_to_at,operation,plugin_version_id,passport_id,provider_name,version_range,created_at)
                  VALUES(edge,now()+interval '1 us',now()+interval '2 us','Review',release,'io.test.peer','peer','>=1',now());
                RAISE EXCEPTION 'overlap accepted';
              EXCEPTION WHEN exclusion_violation THEN NULL;
              END;
              INSERT INTO plugin_optional_dependencies VALUES(gen_random_uuid(),release,'io.test.other','peer','>=1',now(),NULL);
              RAISE EXCEPTION 'duplicate name accepted';
            EXCEPTION WHEN unique_violation THEN NULL;
            END;
            IF EXISTS(SELECT 1 FROM plugin_version WHERE id=release)
              OR EXISTS(SELECT 1 FROM plugin_optional_dependency_versions WHERE id=edge)
              OR EXISTS(SELECT 1 FROM plugin_optional_dependencies WHERE id=edge) THEN
                RAISE EXCEPTION 'partial release';
            END IF;
          END $test$;
        """,
            "maxitor_installer",
        )
        # Seed only the unrelated account and organization references outside the scope of this stand.
        sql(
            """
          SET search_path=catalog_142,organization,platform,extensions;
          INSERT INTO plugin(id,passport_id,name,title,description,state,created_at)
            SELECT gen_random_uuid(), 'io.test.'||n,n,n,n,'listed',now() FROM unnest(ARRAY['reader','writer','unused']) n;
          INSERT INTO plugin_version(id,plugin_id,version,purl,sha256,state,created_at)
            SELECT gen_random_uuid(),id,'1.0.0','pkg:generic/'||name,repeat('a',64),'active',now()
            FROM plugin WHERE passport_id LIKE 'io.test.%';
          INSERT INTO plugin_optional_dependencies
            SELECT gen_random_uuid(),v.id,'io.test.reader','reader','>=1',now(),NULL FROM plugin_version v
            JOIN plugin p ON p.id=v.plugin_id WHERE p.name='writer';
          INSERT INTO plugin_event_journals
            SELECT gen_random_uuid(),v.id,'organization','/api','{}',now(),NULL FROM plugin_version v
            JOIN plugin p ON p.id=v.plugin_id WHERE p.name IN ('reader','unused');
          SET session_replication_role=replica;
          INSERT INTO organization_plugin
            SELECT '00000000-0000-0000-0000-000000000001',gen_random_uuid(),p.id,v.id,
                   CASE WHEN name='writer' THEN 'installing' ELSE 'enabled' END,NULL,gen_random_uuid(),'2026-01-01',NULL
            FROM plugin p JOIN plugin_version v ON v.plugin_id=p.id WHERE passport_id LIKE 'io.test.%';
          -- The same protected release already has approval in an independent organization.
          INSERT INTO organization_plugin
            SELECT '00000000-0000-0000-0000-000000000002',gen_random_uuid(),p.id,v.id,
                   'enabled',NULL,gen_random_uuid(),'2026-01-01',NULL
            FROM plugin p JOIN plugin_version v ON v.plugin_id=p.id WHERE p.name='reader';
          INSERT INTO organization_journal_grants
            SELECT gen_random_uuid(),o.organization_id,o.id,o.plugin_version_id,o.installed_by,NULL,
                   v.sha256,gen_random_uuid(),o.created_at,NULL,o.created_at,NULL
            FROM organization_plugin o JOIN plugin_version v ON v.id=o.plugin_version_id
            WHERE o.organization_id='00000000-0000-0000-0000-000000000002';
          SET session_replication_role=origin;
          INSERT INTO organization_plugin_versions(organization_id,id,valid_from_at,operation,plugin_id,plugin_version_id,
             state,installed_by,created_at)
            SELECT organization_id,id,created_at,'Install',plugin_id,plugin_version_id,state,installed_by,created_at
            FROM organization_plugin;
        """,
            "postgres",
        )
        record_approval = """
          INSERT INTO organization_journal_grant_versions(id,valid_from_at,operation,organization_id,organization_plugin_id,
             plugin_version_id,approved_by,wheel_digest,generation,started_at,created_at)
            SELECT id,started_at,'Grant',organization_id,organization_plugin_id,plugin_version_id,
                   approved_by,wheel_digest,generation,started_at,created_at FROM organization_journal_grants
            WHERE organization_id = """
        sql(record_approval + "'00000000-0000-0000-0000-000000000002'")
        assert sql(facts, "maxitor_installer") == "f|f|t"
        sql(
            """
          SET search_path=catalog_142,organization,platform,extensions;
          SET session_replication_role=replica;
          INSERT INTO organization_journal_grants
            SELECT gen_random_uuid(),o.organization_id,o.id,o.plugin_version_id,o.installed_by,NULL,
                   v.sha256,gen_random_uuid(),o.created_at,NULL,o.created_at,NULL
            FROM organization_plugin o JOIN plugin_version v ON v.id=o.plugin_version_id JOIN plugin p ON p.id=o.plugin_id
            WHERE p.name='reader' AND o.organization_id='00000000-0000-0000-0000-000000000001';
          SET session_replication_role=origin;
        """,
            "postgres",
        )
        sql(record_approval + "'00000000-0000-0000-0000-000000000001'")
        assert sql(facts, "maxitor_installer") == "t|t|t"
        sql("""
          UPDATE organization_journal_grant_versions SET valid_to_at=started_at+interval '1 us'
            WHERE organization_id='00000000-0000-0000-0000-000000000001';
          UPDATE organization_journal_grants SET generation=gen_random_uuid(),started_at=started_at+interval '2 us'
            WHERE organization_id='00000000-0000-0000-0000-000000000001';
        """)
        assert sql(facts, "maxitor_installer") == "t|t|f"
        sql(
            "UPDATE organization_plugin_versions SET valid_to_at=valid_from_at+interval '3 us' WHERE state='installing';"
        )
        assert not sql(facts, "maxitor_installer")
        return sql("""SELECT table_name,column_name,data_type,is_nullable FROM information_schema.columns
          WHERE table_schema='catalog_142' AND table_name IN
            ('plugin_optional_dependencies','plugin_optional_dependency_versions','installing_approvals_view')
          ORDER BY table_name,ordinal_position""")
    finally:
        subprocess.run(["docker", "rm", "-f", container], check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    assert _run(False) == _run(True)
    print("PostgreSQL 16 optional registry, fresh and upgraded, passed.")
