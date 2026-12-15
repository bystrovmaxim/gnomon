# packages/maxitor/maxitor-core/tests/test_extension_races.py
"""The installer makes a fresh decision after queueing, including when another tenant built the version."""

import pytest

from tests.extension_host.deployment import Deployment
from tests.test_plugins_deploy import VERSION, World


def assert_claim_order(queries):
    assert queries.count("COMMIT") == 1 and "ROLLBACK" not in queries
    guard = next(i for i, q in enumerate(queries) if "pg_advisory_xact_lock_shared" in q)
    claim = next(i for i, q in enumerate(queries) if "pg_try_advisory_xact_lock" in q)
    check = next(i for i, q in enumerate(queries) if "FROM plugin_extension_requirements" in q)
    assert queries.index("BEGIN") < guard < claim < check < queries.index("COMMIT")


@pytest.mark.parametrize("deployed", [None, "notes_0_4_0"])
@pytest.mark.parametrize(
    ("active", "selected", "expected"),
    [
        ("1.1.0", "2.0.0", "selected"),
        ("2.0.0", "2.0.0", "active"),
        ("1.1.0", "1.2.0", None),
        (None, "1.1.0", "active"),
        ("1.1.0", None, "selected"),
        ("1.1.0", "broken", "selected"),
    ],
)
async def test_worker_rechecks_under_claim(tmp_path, active, selected, expected, deployed):
    site = World(tmp_path, deployed=deployed)
    release = Deployment(tmp_path)
    site.selection_link = release.link
    if selected == "broken":
        (release.folder / "extensions.lock").write_text("private-value")
    elif selected:
        release.add(version=selected)
    else:
        release.link.unlink()

    def answer(sql, args):
        if "FROM plugin_extension_requirements" in sql:
            assert args == ([VERSION],)
            return [dict(version_id=VERSION, extension_key="probe", version_range=">=1.0,<2")]
        if "enabled_extensions_view" in sql:
            return [dict(extension_key="probe", version=active)] if active else []
        return site.answer(sql, args)

    site.connection.answer = answer
    assert await site.run() == ("failed" if expected else "enabled")
    queries = site.queries()
    assert_claim_order(queries)
    if expected:
        (change,) = [p for q, p in site.connection.statements if q.startswith("UPDATE organization_plugin SET")]
        assert change[0] == "failed" and expected in change[1] and "probe >=1.0,<2" in change[1]
        if active == "2.0.0" or selected == "2.0.0":
            assert "2.0.0" in change[1]
        assert "private-value" not in change[1]
        assert not site.env().exists()
        assert not any(q.startswith(("CREATE", "UPDATE plugin_version")) for q in queries)


@pytest.mark.parametrize(
    ("versions", "reason"),
    [
        ({"probe": "1.1.0", "probe_aux": "2.1.0"}, None),
        ({"probe": "1.1.0"}, "extension_missing"),
        ({"probe": "2.0.0", "probe_aux": "2.1.0"}, "extension_range"),
    ],
)
async def test_worker_matches_both_offline_checks(tmp_path, versions, reason):
    site = World(tmp_path, deployed="notes_0_4_0")
    release = Deployment(tmp_path)
    site.selection_link = release.link
    for name, version in versions.items():
        release.add(name, version=version)

    def answer(sql, args):
        if "FROM plugin_extension_requirements" in sql:
            return [
                dict(version_id=VERSION, extension_key="probe", version_range=">=1.0,<2"),
                dict(version_id=VERSION, extension_key="probe_aux", version_range=">=2.0,<3"),
            ]
        if "enabled_extensions_view" in sql:
            return [dict(extension_key=name, version=v) for name, v in versions.items()]
        return site.answer(sql, args)

    site.connection.answer = answer
    assert await site.run() == ("failed" if reason else "enabled")
    if reason:
        (change,) = [p for q, p in site.connection.statements if q.startswith("UPDATE organization_plugin SET")]
        assert reason in change[1]
        if reason == "extension_missing":
            assert "probe_aux >=2.0,<3" in change[1] and "missing" in change[1]
        else:
            assert "probe >=1.0,<2" in change[1] and "2.0.0" in change[1]
