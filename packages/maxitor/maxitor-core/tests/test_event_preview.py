"""Installation review and a selected graph use the same channel and level pairs."""

from maxitor.core.plugins.event_preview import subscription_preview
from maxitor_plugin_sdk.events.subscription import select_input

from tests.events_host.fixtures import database as database
from tests.events_host.fixtures import packaged as packaged
from tests.test_plugins_page import world as world


def test_preview_uses_real_pairs_and_an_empty_future_filter():
    rule = {
        "from": "io.test.notes",
        "events": "any",
        "channels": ["security"],
        "levels": ["info"],
        "receiver": "/receive",
    }
    offers = [("Other", "business", "info"), ("Login", "security", "warning")]
    first = subscription_preview(rule, offers)
    assert first.matches == [] and first.future and first.sensitive
    updated = [*offers, ("Login", "security", "info")]
    second = subscription_preview(rule, updated)
    assert second.matches == ["/".join(row) for row in updated if select_input([rule], rule["from"], *row)]
    assert second.writer == "io.test.notes" and second.matches == ["Login/security/info"]


def test_named_subscription_is_closed():
    rule = {
        "from": "core",
        "events": ["InvitationAcceptedEvent"],
        "channels": ["business"],
        "levels": ["info"],
        "receiver": "/receive",
    }
    view = subscription_preview(rule, [("InvitationAcceptedEvent", "business", "info")])
    assert view.matches == ["InvitationAcceptedEvent/business/info"]
    assert not view.future and not view.sensitive


async def test_enabled_release_controls_the_preview_and_coverage(database):
    from uuid import uuid4

    from maxitor.core.plugins.event_preview import event_preview, source_coverage
    from maxitor.core.plugins.storage.plugins_storage import PluginsStorage

    from tests.events_host.fixtures import ORG, VERSION, WRITER, install, observer, publish, subscribe

    db = await observer(database)
    store = PluginsStorage(connection_params=database["app"])
    await store.open()
    try:
        _, version = await install(db, "io.test.reader")
        await subscribe(db, version, "any")
        await subscribe(db, version, "InvitationAcceptedEvent", ordinal=1, writer="core")
        await publish(db, "EditEvent")
        row = {"passport_id": "io.test.reader", "version_id": str(version), "row_id": None}

        async def inspect():
            return await event_preview(store, str(ORG), row, None, ("user", "session", "tab"), "1.3.0")

        first = await inspect()
        assert [item.matches for item in first.subscriptions] == [
            ["InvitationAcceptedEvent/business/info"],
            ["EditEvent/business/info"],
        ]
        coverage = {source.writer: source.capture for source in await source_coverage(store, str(ORG))}
        assert coverage == {"core": True, WRITER: True, "io.test.reader": False}
        replacement = uuid4()
        await db.execute(
            "INSERT INTO plugin_version SELECT $1,plugin_id,NULL,'2.0.0','def' FROM plugin_version WHERE id=$2",
            replacement,
            VERSION,
        )
        await db.execute(
            "UPDATE organization_plugin SET plugin_version_id=$1 WHERE plugin_version_id=$2 AND organization_id=$3",
            replacement,
            VERSION,
            ORG,
        )
        changed = await inspect()
        assert changed.subscriptions[1].future and not changed.subscriptions[1].matches
        await publish(db, "RenamedEvent", source=replacement)
        assert (await inspect()).subscriptions[1].matches == ["RenamedEvent/business/info"]
    finally:
        await store.close()
        await db.close()


def test_missing_events_still_allows_review_and_cancellation_without_a_grant(world, monkeypatch):
    from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID

    from tests.test_journal_grants import _bind, _installable
    from tests.test_plugins_page import CODE

    _installable(world, monkeypatch)
    world.plugins.active = {}
    answer = world.client.get(f"/api/v1/organizations/{CODE}/plugins/{JOURNAL_ID}", headers=_bind(world))
    assert answer.status_code == 200, answer.text
    assert answer.json()["extension_requirements"][0]["status"] == "extension_missing"
    assert answer.json()["event_access"]["generation"] is None
    assert not world.plugins.tables["organization_plugin"] and not world.plugins.tables["organization_journal_grants"]
