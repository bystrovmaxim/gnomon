"""The installer publishes only the optional coverage of the exact attempt it claimed."""

import json
from datetime import timedelta
from uuid import uuid4

from tests.test_event_admission import WRITER, _observer, _registry, writer
from tests.test_plugins_deploy import MOMENT, ORG, ROW, VERSION, World


async def test_requeued_same_version_does_not_inherit_a_worker_from_an_earlier_attempt(tmp_path):
    site = World(tmp_path)

    def answer(sql, args):
        row = site.answer(sql, args)
        if "op.id = $2" in sql and site.connection.is_in_transaction():
            # A retry can select the same version and state after the installer read the original request.
            row["updated_at"] = MOMENT
        return row

    site.connection.answer = answer
    assert await site.run() == "gone"
    assert not site.env().exists()
    assert not any(q.startswith(("CREATE", "UPDATE", "INSERT")) for q in site.queries())


async def test_deploy_opens_only_the_reviewed_optional_match_in_the_selection_transaction(tmp_path):
    site = World(tmp_path)
    installed, provider = str(uuid4()), str(uuid4())
    reader = _registry(_observer(optional=True), installed)
    source = _registry(writer(), VERSION)
    source.update(plugin_id="p1", sha256=site.sha)
    declaration = json.loads(reader["declarations"])
    (rule,) = declaration["rules"]
    (need,) = declaration["optional"]
    before = MOMENT - timedelta(seconds=1)

    def answer(sql, args):
        if "AS declarations" in sql:
            return [reader, source]
        if "AS registry_period" in sql:
            return [
                *site.periods(),
                dict(
                    id=provider,
                    organization_id=ORG,
                    plugin_id=reader["plugin_id"],
                    plugin_version_id=installed,
                    state="enabled",
                    since=before,
                    created_at=before,
                    updated_at=None,
                ),
            ]
        if "AS protected" in sql:
            return [
                *site.releases(),
                dict(
                    id=installed,
                    plugin_id=reader["plugin_id"],
                    passport_id=reader["passport_id"],
                    title="Observer",
                    name=reader["name"],
                    version=reader["version"],
                    state="active",
                    core_range=">=4",
                    sha256=reader["sha256"],
                    protected=False,
                    subscription_ids=[rule["id"]],
                    subscription_writers=[WRITER],
                ),
            ]
        if "FROM plugin_optional_dependencies" in sql:
            return [
                dict(
                    id=uuid4(),
                    version_id=installed,
                    passport_id=WRITER,
                    provider_name=need["name"],
                    version_range=need["version"],
                    created_at=before,
                    updated_at=None,
                )
            ]
        return site.answer(sql, args)

    site.connection.answer = answer
    assert await site.run() == "enabled"
    writes = [(sql, args) for sql, args in site.connection.statements if "INSERT INTO plugin_event_periods" in sql]
    ((statement, args),) = writes
    assert args[2:5] == (provider, ROW, "ItemAddedEvent") and args[-1] == MOMENT
    queries = site.queries()
    assert queries.index("BEGIN") < queries.index(statement) < queries.index("COMMIT")
