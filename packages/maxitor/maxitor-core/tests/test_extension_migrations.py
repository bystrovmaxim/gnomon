# packages/maxitor/maxitor-core/tests/test_extension_migrations.py
"""Check complete immutable prefixes before imports. Commit one SQL file and ledger entry at a time."""

from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest
from maxitor.core.datamodel.extensions.extension_migration import ExtensionMigrationCoreEntity
from maxitor.core.extensions.migrate import Script, apply_pending, pending
from maxitor.core.storage.extension_migrations_storage import ExtensionMigrationsStorage

from tests.recording_database import recording_pool


def script(name, sql=b"SELECT 1;\n"):
    return Script.read("probe", name, sql)


FIRST = script("0001.sql")
SECOND = script("0002.sql", b"SELECT 2;\n")


def entry(file=FIRST, ordinal=1, version="1.0.0"):
    return ExtensionMigrationCoreEntity(
        id=uuid4(),
        ordinal=ordinal,
        name=file.name,
        sha256=file.sha256,
        release_version=version,
        created_at=datetime.now(UTC),
        updated_at=None,
    )


def test_private_ledger_model_matches_the_installer_snapshot():
    from schema.extensions.extension_migrations import extension_migrations

    from tests.schema_parity import assert_parity

    assert_parity(ExtensionMigrationCoreEntity, extension_migrations)


def test_empty_ledger_and_unchanged_restart():
    assert FIRST.sha256 == sha256(b"SELECT 1;\n").hexdigest()
    assert pending("probe", "1.0.0", (FIRST,), ()) == (FIRST,)
    assert pending("probe", "1.0.0", (FIRST,), (entry(),)) == ()


@pytest.mark.parametrize(
    "files,rows",
    [
        ((), (entry(),)),
        ((script("0001.sql", b"SELECT 1;\r\n"),), (entry(),)),
        ((SECOND, FIRST), (entry(), entry(SECOND, 2))),
        ((script("0000.sql"), FIRST), (entry(),)),
        ((FIRST,), (entry(ordinal=2),)),
        ((FIRST,), (entry(version="invalid"),)),
    ],
)
def test_refuse_a_divergent_history(files, rows):
    with pytest.raises(ValueError, match="probe"):
        pending("probe", "1.0.0", files, rows)


def test_older_wheel_reports_both_versions_even_when_it_lacks_the_new_file():
    rows = (entry(), entry(SECOND, 2, "1.1.0"))
    with pytest.raises(ValueError, match=r"1\.0\.0.*1\.1\.0"):
        pending("probe", "1.0.0", (FIRST,), rows)


@pytest.mark.parametrize("enabled", [False, True])
def test_floor_comes_from_commits_even_before_activation(enabled):
    rows = (entry(version="1.12.0"), entry(SECOND, 2, "1.2.0"))
    with pytest.raises(ValueError, match=r"1\.3\.0.*1\.12\.0"):
        pending("probe", "1.3.0", (FIRST, SECOND), rows, enabled_version="1.0.0" if enabled else None)


@pytest.mark.parametrize(
    "command",
    [
        "COMMIT",
        "BEGIN",
        "END",
        "ROLLBACK",
        "START TRANSACTION",
        "VACUUM",
        "CREATE INDEX CONCURRENTLY idx ON t (x)",
        "DROP INDEX CONCURRENTLY idx",
        "CREATE DATABASE absent",
        "ALTER SYSTEM SET work_mem = '16MB'",
        "PREPARE TRANSACTION 'test'",
        "SAVEPOINT nested",
        "bad syntax",
    ],
)
def test_nontransactional_or_invalid_sql_is_refused(command):
    with pytest.raises(ValueError, match=r"probe.*0002.sql") as failure:
        script("0002.sql", f"SELECT 'private'; /* comment */ {command};".encode())
    assert "private" not in str(failure.value)


def test_sql_literals_comments_and_function_body_are_not_transaction_control():
    script("ok.sql", b"-- COMMIT\nSELECT 'rollback;'; DO $$ BEGIN PERFORM 1; END $$;")


@pytest.mark.parametrize("missing", ["role", "schema", "ledger", "permissions"])
async def test_no_repair_or_migration_when_access_is_missing(missing):
    facts = dict(role="ext_probe", schema="ext_probe", ledger=True, permissions=True)
    facts[missing] = None
    pool, db = recording_pool(lambda query, params: facts)
    storage = ExtensionMigrationsStorage(pool=pool)
    await storage.open()
    try:
        with pytest.raises(ValueError, match="ext_probe.extension_migrations" if missing == "ledger" else "probe"):
            await storage.ledger("probe")
        assert len(db.queries()) == 1 and all("CREATE " not in sql for sql in db.queries())
    finally:
        await storage.close()


async def test_committed_prefix_survives_second_file_failure_and_retry(monkeypatch):
    pool, db = recording_pool(
        lambda query, params: (
            []
            if "ORDER BY ordinal" in query
            else dict(role="ext_probe", schema="ext_probe", ledger=True, permissions=True)
        )
    )
    storage = ExtensionMigrationsStorage(pool=pool)
    await storage.open()
    original = db.execute

    async def fail_second(query, *values):
        if query == SECOND.sql:
            raise RuntimeError("sensitive SQL")
        return await original(query, *values)

    try:
        assert await storage.ledger("probe") == ()
        with monkeypatch.context() as patch:
            patch.setattr(db, "execute", fail_second)
            with pytest.raises(ValueError, match=r"probe.*0002.sql") as failure:
                await apply_pending(storage, "probe", "1.1.0", (FIRST, SECOND), 0)
            assert "sensitive" not in str(failure.value)
        queries = db.queries()
        assert queries[-1] == "ROLLBACK" and queries.count("COMMIT") == 1
        assert len([q for q in queries if q.startswith('INSERT INTO "ext_probe".extension_migrations')]) == 1
        rest = pending("probe", "1.1.0", (FIRST, SECOND), (entry(),))
        await apply_pending(storage, "probe", "1.1.0", rest, 1)
        assert db.queries().count(FIRST.sql) == db.queries().count(SECOND.sql) == 1
        assert db.queries().count("COMMIT") == 2
        assert db.statements[-2][1][1:5] == (2, SECOND.name, SECOND.sha256, "1.1.0")
    finally:
        await storage.close()
