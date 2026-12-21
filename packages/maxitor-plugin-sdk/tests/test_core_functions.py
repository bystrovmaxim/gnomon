# packages/maxitor-plugin-sdk/tests/test_core_functions.py
"""What a plugin asks of the core is SQL over the core's functions only, built from the plugin's own table names."""

from __future__ import annotations

import pytest
from maxitor_plugin_sdk.core_functions import MEMBER_ORGANIZATION_SQL, change_time_sql, member_name, watermark_sql

from tests.reference_consumer_fixture import contract as contract
from tests.reference_consumer_fixture import reference_database as reference_database
from tests.test_handled_events import dsn as dsn


def test_the_change_time_takes_the_cores_lock_and_follows_the_plugins_tables() -> None:
    sql = change_time_sql(["note_versions", "tag_versions"])
    assert sql.startswith("SELECT greatest(change_time($1::text::uuid),")
    assert "FROM note_versions WHERE organization_id = $1::text::uuid" in sql and "FROM tag_versions" in sql
    assert sql.endswith("+ interval '1 microsecond')")


def test_the_watermark_is_the_greatest_of_the_cores_and_the_plugins() -> None:
    assert watermark_sql(["note_versions"]).startswith("SELECT greatest(watermark($1::text::uuid), (SELECT max(t) FROM (")


def test_membership_and_names_come_from_functions() -> None:
    assert MEMBER_ORGANIZATION_SQL == "SELECT member_organization($1, $2::text::uuid)::text"
    assert member_name("n.organization_id", "n.writer_id", "$3") == "coalesce(member_name(n.organization_id, n.writer_id, $3), '')"


@pytest.mark.parametrize("table", ['note"; DROP', "organization.user", "Note", ""])
def test_a_table_name_that_is_not_bare_is_refused(table: str) -> None:
    with pytest.raises(ValueError):
        change_time_sql([table])


def test_only_the_four_signed_installation_claims_reach_a_writer() -> None:
    from uuid import uuid4

    from maxitor_plugin_sdk.installation_authority import InstallationAuthority

    claims = {
        "organization_id": str(uuid4()), "installation_id": str(uuid4()),
        "release": str(uuid4()), "enabled_since": "2026-11-18T12:15:16.000001Z",
    }
    assert InstallationAuthority.from_claims({**claims, "sid": "other"}).model_dump(mode="json") == claims
    for field in claims:
        with pytest.raises(ValueError):
            InstallationAuthority.from_claims({name: value for name, value in claims.items() if name != field})
    for invalid in ("2026-11-18T12:15:16", 1795004116, None):
        with pytest.raises(ValueError):
            InstallationAuthority.from_claims({**claims, "enabled_since": invalid})


def test_selection_is_read_only_through_the_deployment_scoped_function() -> None:
    from maxitor_plugin_sdk.core_functions import PLUGIN_WRITE_SELECTION_SQL

    assert "SELECT installation_id, release_id, state, enabled_since FROM plugin_write_selection($1::uuid)" in PLUGIN_WRITE_SELECTION_SQL
    assert "change_time" not in PLUGIN_WRITE_SELECTION_SQL
    assert "organization_plugin" not in PLUGIN_WRITE_SELECTION_SQL


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", ["owner", "consumer"])
async def test_stale_reference_writes_cannot_start_a_new_generation(contract, endpoint) -> None:
    from uuid import uuid4

    from maxitor_plugin_sdk.references import ReferenceRefusalError

    from aoa.action_machine.exceptions.access_denied import AccessDenied

    owner = contract.owner
    changed = owner.owner if endpoint == "owner" else owner.consumer
    await contract.db.execute(
        "UPDATE active_writers SET installation_id=$1 WHERE organization_id=$2 AND installation_id=$3",
        uuid4(), owner.org, changed,
    )
    with pytest.raises((AccessDenied, ReferenceRefusalError)):
        await contract.run(contract.params())
    assert not await contract.holds()
    assert not await contract.current()
    if endpoint == "consumer":
        assert not await contract.db.fetchval("SELECT id FROM reference_operations WHERE organization_id=$1", owner.org)
