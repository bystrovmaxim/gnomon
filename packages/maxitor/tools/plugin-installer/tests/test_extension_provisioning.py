# packages/maxitor/tools/plugin-installer/tests/test_extension_provisioning.py
"""Provision just the new logins and isolate their installer-owned ledgers."""

from contextlib import asynccontextmanager

import pytest
from maxitor.core.plugins.scram import scram_verifier
from maxitor.plugin_installer.extensions.provision import inspect_role, provision


class Recorder:
    def __init__(self) -> None:
        self.statements: list[str] = []
        self.role = "maxitor_installer"
        self.status = dict(has_role=False, has_schema=False, ledger=False, safe=False)
        self.fail = ""

    async def fetchval(self, sql, *args):
        assert "current_user" in sql
        return self.role

    async def fetchrow(self, sql, *args):
        assert args == ("ext_probe",)
        assert "pg_roles" in sql and "pg_namespace" in sql and "extension_migrations" in sql
        return self.status

    @asynccontextmanager
    async def transaction(self):
        self.statements.append("BEGIN")
        try:
            yield
        except BaseException:
            self.statements.append("ROLLBACK")
            raise
        self.statements.append("COMMIT")

    async def execute(self, sql, *args):
        self.statements.append(sql)
        if self.fail and self.fail in sql:
            raise RuntimeError("DDL fault")


async def test_new_role_gets_minimal_rights() -> None:
    db = Recorder()
    verifier = scram_verifier("generated-only-by-helper")
    await provision(db, {"probe": verifier})
    text = "\n".join(db.statements)
    assert text.startswith("BEGIN\n") and text.endswith("\nCOMMIT")
    assert 'CREATE ROLE "ext_probe" LOGIN' in text and verifier in text
    assert 'CREATE SCHEMA "ext_probe"' in text and 'SET LOCAL search_path TO "ext_probe"' in text
    assert 'GRANT USAGE, CREATE ON SCHEMA "ext_probe" TO "ext_probe"' in text
    assert 'GRANT SELECT, INSERT ON TABLE "ext_probe".extension_migrations TO "ext_probe"' in text
    assert 'SET search_path TO "ext_probe"' in text
    assert "CREATE TABLE extension_migrations" in text
    assert "maxitor_plugin" not in text and "generated-only" not in text and "GRANT ALL" not in text


async def test_rollback_and_privilege_boundary() -> None:
    db = Recorder()
    db.fail = "CREATE TABLE"
    with pytest.raises(RuntimeError):
        await provision(db, {"probe": scram_verifier("transient")})
    assert db.statements[-1] == "ROLLBACK"
    db.role = "maxitor_core"
    with pytest.raises(ValueError, match="maxitor_installer"):
        await provision(db, {"probe": scram_verifier("transient")})


@pytest.mark.parametrize("known", [True, False])
async def test_never_recreate_a_lost_ledger(known: bool) -> None:
    db = Recorder()
    db.status.update(has_role=True, has_schema=True)
    with pytest.raises(ValueError, match=r"probe.*extension_migrations"):
        await inspect_role(db, "probe", known)
    assert not db.statements


async def test_never_take_over_or_rotate() -> None:
    db = Recorder()
    db.status.update(has_role=True)
    with pytest.raises(ValueError):
        await inspect_role(db, "probe", False)
    db.status.update(has_schema=True, ledger=True)
    with pytest.raises(ValueError):
        await inspect_role(db, "probe", True)
    db.status.update(safe=True)
    assert await inspect_role(db, "probe", True)
    with pytest.raises(ValueError):
        await provision(db, {"probe": scram_verifier("replacement")})
    assert all("ALTER ROLE" not in item for item in db.statements)
