# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/extensions/provision.py
"""The installer owns private namespaces and ledgers. Extension logins have no application memberships."""

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from maxitor.core.schemas import identifier

_LEDGER = Path(__file__).with_name("extension_migrations.sql")
_VERIFIER = re.compile(r"SCRAM-SHA-256\$4096:[A-Za-z0-9+/]+=*\$[A-Za-z0-9+/]+=*:[A-Za-z0-9+/]+=*")

# PostgreSQL 16 gives the creating CREATEROLE user ADMIN OPTION on the new login.
# Check explicit grantees too. Effective privileges alone would accept grants through PUBLIC.
_STATUS = """
SELECT r.oid IS NOT NULL AS has_role, n.oid IS NOT NULL AS has_schema,
       t.oid IS NOT NULL AS ledger,
       r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
       AND r.rolconfig = ARRAY['search_path=' || quote_ident($1)]
       AND NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member = r.oid)
       AND EXISTS (SELECT 1 FROM pg_auth_members WHERE roleid = r.oid AND member = current_user::regrole AND admin_option)
       AND n.nspowner = current_user::regrole AND t.relowner = n.nspowner AND t.relkind = 'r'
       AND has_schema_privilege(r.oid, n.oid, 'USAGE') AND has_schema_privilege(r.oid, n.oid, 'CREATE')
       AND NOT has_database_privilege(r.oid, current_database(), 'CREATE')
       AND NOT EXISTS (SELECT 1 FROM pg_namespace other WHERE other.oid <> n.oid
                       AND other.nspname !~ '^pg_' AND other.nspname <> 'information_schema'
                       AND has_schema_privilege(r.oid, other.oid, 'USAGE,CREATE'))
       AND NOT EXISTS (SELECT 1 FROM aclexplode(n.nspacl) a WHERE a.grantee <> n.nspowner
                       AND (a.grantee <> r.oid OR a.is_grantable))
       AND has_table_privilege(r.oid, t.oid, 'SELECT') AND has_table_privilege(r.oid, t.oid, 'INSERT')
       AND NOT EXISTS (SELECT 1 FROM aclexplode(t.relacl) a WHERE a.grantee <> t.relowner
                       AND (a.grantee <> r.oid OR a.is_grantable OR a.privilege_type NOT IN ('SELECT','INSERT')))
       AND NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = t.oid AND attacl IS NOT NULL)
       AND (SELECT array_agg(attname::text ORDER BY attnum) FROM pg_attribute
            WHERE attrelid = t.oid AND attnum > 0 AND NOT attisdropped)
           = ARRAY['id','ordinal','name','sha256','release_version','created_at','updated_at'] AS safe
FROM (VALUES ($1::text)) target(name)
LEFT JOIN pg_roles r ON r.rolname = target.name
LEFT JOIN pg_namespace n ON n.nspname = target.name
LEFT JOIN pg_class t ON t.relnamespace = n.oid AND t.relname = 'extension_migrations'
"""


async def inspect_role(connection: Any, identity: str, known: bool) -> bool:
    """Only total absence for a previously unknown identity permits provisioning."""
    if await connection.fetchval("SELECT current_user") != "maxitor_installer":
        raise ValueError("setup requires maxitor_installer")
    state = await connection.fetchrow(_STATUS, f"ext_{identity}")
    if state["has_schema"] and not state["ledger"]:
        raise ValueError(f"{identity}: missing ext_{identity}.extension_migrations in existing schema")
    if not state["has_role"] and not state["has_schema"] and not known:
        return False
    if not (state["has_role"] and state["has_schema"] and state["ledger"] and state["safe"]):
        raise ValueError(f"{identity}: missing or unrelated role, schema or ledger permissions")
    return True


async def provision(connection: Any, verifiers: Mapping[str, str]) -> None:
    """Commit all new roles together. Never alter an existing role, even on retry."""
    async with connection.transaction():
        if await connection.fetchval("SELECT current_user") != "maxitor_installer":
            raise ValueError("setup requires maxitor_installer")
        for identity, verifier in sorted(verifiers.items()):
            if not _VERIFIER.fullmatch(verifier) or await inspect_role(connection, identity, False):
                raise ValueError(f"{identity}: refusing to replace a login")
            name = identifier(f"ext_{identity}")
            await connection.execute(
                f"CREATE ROLE {name} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD '{verifier}'"
            )
            await connection.execute(f"CREATE SCHEMA {name}")
            await connection.execute(f"SET LOCAL search_path TO {name}")
            await connection.execute(_LEDGER.read_text(encoding="utf-8"))
            await connection.execute(f"REVOKE ALL ON SCHEMA {name} FROM PUBLIC")
            await connection.execute(f"REVOKE ALL ON TABLE {name}.extension_migrations FROM PUBLIC")
            await connection.execute(f"GRANT USAGE, CREATE ON SCHEMA {name} TO {name}")
            await connection.execute(f"GRANT SELECT, INSERT ON TABLE {name}.extension_migrations TO {name}")
            await connection.execute(f"ALTER ROLE {name} SET search_path TO {name}")
