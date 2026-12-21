"""Disposable PostgreSQL for the real subscriber adapters, using the installer's schema compiler."""

import asyncio
import os
import secrets
import subprocess
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import asyncpg
import pytest
import yaml
from maxitor.core.plugins.ddl import build_statements
from maxitor_plugin_sdk.plugin_schema import read_plugin_schema, with_receipts, with_references

ATLAS = "00000000-0000-4000-8000-000000000001"
BIRCH = "00000000-0000-4000-8000-000000000002"
INSTALLATION, RELEASE, ENABLED_SINCE = uuid4(), uuid4(), datetime.now(UTC)


@pytest.fixture(scope="session")
def postgres():
    with isolated_server() as address:
        yield address


@contextmanager
def isolated_server():
    password = secrets.token_hex(16)
    container = subprocess.check_output(
        [
            "docker",
            "run",
            "--detach",
            "--rm",
            "--tmpfs",
            "/var/lib/postgresql/data",
            "-p",
            "127.0.0.1::5432",
            "--env",
            "POSTGRES_PASSWORD",
            "postgres:16",
        ],
        env={**os.environ, "POSTGRES_PASSWORD": password},
        text=True,
    ).strip()
    try:
        for _ in range(120):
            if (
                subprocess.run(
                    ["docker", "exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"],
                    capture_output=True,
                ).returncode
                == 0
            ):
                break
            time.sleep(0.2)
        port = subprocess.check_output(["docker", "port", container, "5432/tcp"], text=True).strip()
        yield f"postgresql://postgres:{password}@{port}"
    finally:
        subprocess.run(["docker", "rm", "-f", container], capture_output=True, check=True)


def sql(dsn, statement, *args):
    async def run():
        db = await asyncpg.connect(dsn)
        try:
            return (
                await db.fetchval(statement, *args)
                if args or statement.lstrip().startswith("SELECT")
                else await db.execute(statement)
            )
        finally:
            await db.close()

    return asyncio.run(run())


@pytest.fixture
def dsn(postgres, request):
    plugin = Path(request.path).parents[1] / "src"
    schema = packaged_schema(next(plugin.glob("*/schema.yaml")))
    return prepare_plugin(postgres, schema)


def packaged_schema(path):
    """Take SDK roles from the same reviewed package as the business schema."""
    schema = read_plugin_schema(path)
    passport = yaml.safe_load(path.with_name("maxitor-plugin.yaml").read_bytes())
    return with_references(schema, passport.get("references"))


def prepare_plugin(postgres, schema, *, receipts=True):
    database = "plugin_" + uuid4().hex
    sql(postgres + "/postgres", f'CREATE DATABASE "{database}"')
    target = postgres + "/" + database
    sql(
        target,
        f"""
        CREATE EXTENSION btree_gist;
        CREATE FUNCTION change_time(uuid) RETURNS timestamptz LANGUAGE sql AS $$SELECT clock_timestamp()$$;
        CREATE TABLE active_writers(organization_id uuid PRIMARY KEY, installation_id uuid, release_id uuid, enabled_since timestamptz);
        INSERT INTO active_writers VALUES
            ('{ATLAS}', '{INSTALLATION}', '{RELEASE}', '{ENABLED_SINCE.isoformat()}'),
            ('{BIRCH}', '{uuid4()}', '{RELEASE}', '{ENABLED_SINCE.isoformat()}');
        CREATE FUNCTION plugin_write_selection(uuid)
        RETURNS TABLE(installation_id uuid, release_id uuid, state text, enabled_since timestamptz)
        LANGUAGE sql STABLE AS $$
            SELECT installation_id, release_id, 'enabled', enabled_since FROM active_writers WHERE organization_id=$1
        $$;
        CREATE FUNCTION watermark(uuid) RETURNS timestamptz LANGUAGE sql AS $$SELECT NULL::timestamptz$$;
        CREATE FUNCTION member_name(uuid,uuid,timestamptz) RETURNS text LANGUAGE sql AS $$SELECT 'Admin'$$;
        CREATE FUNCTION member_organization(text,uuid) RETURNS uuid LANGUAGE sql AS $$
            SELECT CASE $1 WHEN 'atlas' THEN '{ATLAS}'::uuid WHEN 'birch' THEN '{BIRCH}'::uuid END$$;
    """
        + ";\n".join(build_statements(with_receipts(schema) if receipts else schema)),
    )
    if schema.reference_roles:
        for organization in (ATLAS, BIRCH):
            sql(target, """INSERT INTO reference_admissions
                (id,organization_id,organization_plugin_id,reference_admission_state,admission_epoch,created_at)
                SELECT $1,$2,installation_id,'open',1,clock_timestamp() FROM active_writers WHERE organization_id=$2""", uuid4(), organization)
    return target
