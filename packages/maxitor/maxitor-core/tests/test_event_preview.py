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


def event_pair(reverse=False, *, grouped=False):
    """Use real reviewed receiver and provider schemas on the two selected marketplace releases."""
    import json
    from uuid import UUID, uuid4

    from maxitor.core.plugins.event_scope import EventScope
    from maxitor.core.plugins.storage.plugins_storage import PluginsStorage

    from tests.optional_fixture import pair, selected
    from tests.test_event_admission import WRITER, _observer, _registry, writer

    site = pair(reverse=reverse)
    store = site.plugins
    store.contracts = {}
    store.intervals = []
    store.active = store.pending = {"events": "1.5.0"}
    for key, payload in (("board", _observer(optional=True)), ("catalog", writer())):
        selected_row = selected(site, key)
        release = selected_row["plugin_version_id"]
        row = _registry(payload, release)
        row.update(
            plugin_id=selected_row["plugin_id"],
            passport_id="org." + key,
            name=key,
            sha256="a" * 64,
            version="1.0.0",
            core_range=">=4,<5",
        )
        data = json.loads(row["declarations"].replace(WRITER, "org.catalog").replace("observer", "board"))
        if key == "board":
            data["optional"][0].update(name="catalog", version=">=1,<2")
            (first,) = data["rules"]
            if grouped:
                first["events"].append("ItemRenamedEvent")
                first["name_ids"].append(str(uuid4()))
            else:
                data["rules"].append(
                    dict(first, ordinal=1, id=str(uuid4()), events=["ItemRenamedEvent"], name_ids=[str(uuid4())])
                )
        row["declarations"] = json.dumps(data)
        store.contracts[release] = PluginsStorage._inventory_release(row)
        store.requirements[release] = [("events", ">=1.5,<2")]
    board, catalog = selected(site, "board"), selected(site, "catalog")
    scope = EventScope(UUID(board["id"]), UUID(catalog["id"]), "ItemAddedEvent", "business", "info", False)
    if not grouped:
        store.intervals.append(scope.period(UUID(board["organization_id"]), uuid4(), store.clock))
    return site


def test_access_details_show_each_rule_and_provider_direction_without_page_dependency():
    for reverse in (False, True):
        site = event_pair(reverse)
        url = "/api/v1/organizations/atlas/plugins/"
        board = site.client.get(url + "org.board").json()
        first, second = board["event_access"]["subscriptions"]
        assert first["status"] == "active" and first["optional"] and first["ordinal"] == 0
        assert first["matches"] == ["ItemAddedEvent/business/info"]
        assert first["starts"][first["matches"][0]].startswith("2026-11-10T12:00:00")
        assert second["status"] == "incompatible" and "ItemRenamedEvent" in second["reason"]
        assert board["optional_dependencies"][0]["pages"][-1]["reason"] == "target"
        provider = site.client.get(url + "org.catalog").json()["event_access"]
        (effect,) = provider["event_effects"]
        assert effect["subscriber"] == "org.board" and effect["before"] == [first, second]


def test_private_uninstalled_source_is_indistinguishable_from_no_catalog_entry():
    from uuid import uuid4

    from tests.optional_fixture import selected

    site = event_pair()
    selected(site, "catalog")["state"] = "removed"
    site.plugins.intervals.clear()
    plugin = site.plugins._plugin_by("name", "catalog")
    url = "/api/v1/organizations/atlas/plugins/org.board"
    for owner, status in ((None, "inactive"), (str(uuid4()), "pending")):
        plugin["owner_organization_id"] = owner
        data = site.client.get(url).json()
        assert {r["status"] for r in data["event_access"]["subscriptions"]} == {status}
        assert all(not rule["matches"] for rule in data["event_access"]["subscriptions"])
    assert not site.plugins.intervals


def test_a_single_list_is_incompatible_as_a_whole_and_cannot_claim_partial_access():
    site = event_pair(grouped=True)
    details = site.client.get("/api/v1/organizations/atlas/plugins/org.board").json()
    (rule,) = details["event_access"]["subscriptions"]
    assert rule["events"] == ["ItemAddedEvent", "ItemRenamedEvent"]
    assert rule["status"] == "incompatible" and "ItemRenamedEvent" in rule["reason"]
    assert not rule["matches"] and not rule["starts"]


def test_critical_and_open_level_filters_warn_even_on_business_events():
    for levels in (["critical"], "any"):
        rule = dict(events="any", channels=["business"], levels=levels, receiver="/receive")
        rule["from"] = "org.catalog"
        assert subscription_preview(rule, []).sensitive
