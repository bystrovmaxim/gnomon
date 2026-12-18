# packages/maxitor/maxitor-core/tests/test_plugins_page.py
"""
The page Settings → Plugins over HTTP: install refused for each reason and asked otherwise; disable refused while an
enabled plugin needs it and enable refused while a needed plugin is disabled; a failed install retried or dropped;
one search over both tabs with their counts; another organization's private plugin nowhere; 404 for anyone but an
active administrator; the organization's tree showing the enabled plugins' sections.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from tests.fakes import World

CODE = "severny-veter"
NOTES, TASKS, CALENDAR, SECRET = "run.aoa.maxitor.notes", "run.aoa.maxitor.tasks", "run.aoa.maxitor.calendar", "ru.other.secret"


@pytest.fixture
def world() -> World:
    w = World()
    w.signed(w.sign_up())
    assert w.client.post("/api/v1/organizations", json={"name": "Severny Veter", "code": CODE}).status_code == 200
    w.plugins.offer(NOTES, "notes", "Notes", description="Notes of an organization", sections=(("All notes", "/"), ("Tags", "/tags")))
    w.plugins.offer(TASKS, "tasks", "Tasks", description="Tasks that can carry notes", needs=(NOTES,), sections=(("My tasks", "/"),))
    w.plugins.offer(CALENDAR, "calendar", "Calendar", core_range=">=5.0,<6")
    w.plugins.offer(SECRET, "secret", "Secret", owner=str(uuid.uuid4()))
    return w


def org_id(world: World) -> str:
    return str(next(o["id"] for o in world.storage.tables["organization"] if o["code"] == CODE))


def page(world: World, query: str = "") -> dict[str, Any]:
    answer = world.client.get(f"/api/v1/organizations/{CODE}/plugins", params={"query": query})
    assert answer.status_code == 200, answer.text
    return dict(answer.json())


def act(world: World, passport_id: str, verb: str) -> tuple[int, dict[str, Any]]:
    answer = world.client.post(f"/api/v1/plugins/{verb}", json={"code": CODE, "passport_id": passport_id})
    return answer.status_code, dict(answer.json())


def installed(world: World, passport_id: str) -> None:
    """Install and let the installer finish."""
    assert act(world, passport_id, "install") == (200, {"state": "installing"})
    world.plugins.set_state(org_id(world), passport_id, "enabled")


def test_the_marketplace_offers_what_the_organization_may_install(world: World) -> None:
    listed = page(world)
    assert [c["passport_id"] for c in listed["marketplace"]] == [CALENDAR, NOTES, TASKS]
    calendar, notes, tasks = listed["marketplace"]
    assert not calendar["fits_core"] and notes["fits_core"]
    assert tasks["dependencies"] == [{"passport_id": NOTES, "installed": False}]
    assert listed["installed"] == [] and listed["counts"] == {"installed": 0, "marketplace": 3}


def test_install_is_refused_for_each_reason(world: World) -> None:
    assert act(world, TASKS, "install") == (409, {"error": "missing_dependency", "missing": [NOTES]})
    assert act(world, CALENDAR, "install") == (409, {"error": "core_range", "range": ">=5.0,<6"})
    assert act(world, "io.nowhere", "install")[0] == 404
    assert act(world, SECRET, "install")[0] == 404
    assert act(world, NOTES, "install") == (200, {"state": "installing"})
    assert act(world, NOTES, "install") == (409, {"error": "already_installed", "state": "installing"})
    refused = [var for _m, var in world.logger.lines if type(var).__name__ == "InstallRefusedEvent"]
    assert [e.reason for e in refused] == ["missing_dependency", "core_range", "already_installed"]


def test_an_install_waits_for_the_installer_then_shows_in_the_tree(world: World) -> None:
    assert act(world, NOTES, "install") == (200, {"state": "installing"})
    rows = page(world)["installed"]
    assert [(r["passport_id"], r["state"], r["installed_by"]) for r in rows] == [(NOTES, "installing", "Anna")]
    assert NOTES not in [c["passport_id"] for c in page(world)["marketplace"]]
    def plugin_nodes() -> list[tuple[str, str, str | None]]:
        tree = world.client.get(f"/api/v1/organizations/{CODE}").json()["tree"]
        return [(n["name"], n["title"], n["page"]) for n in tree if n["owner"] != "core"]

    assert plugin_nodes() == []
    world.plugins.set_state(org_id(world), NOTES, "enabled")
    assert plugin_nodes() == [("notes:section-1", "All notes", "/"), ("notes:section-2", "Tags", "/tags")]
    assert world.client.get(f"/api/v1/organizations/{CODE}").json()["owners"] == ["notes"]


def test_disable_and_enable_keep_dependencies_whole(world: World) -> None:
    installed(world, NOTES)
    installed(world, TASKS)
    status, body = act(world, NOTES, "disable")
    assert (status, body) == (409, {"error": "needed_by", "dependents": [{"passport_id": TASKS, "title": "Tasks"}]})
    assert [v.dependents for _m, v in world.logger.lines if type(v).__name__ == "DisableRefusedEvent"] == [[TASKS]]
    assert act(world, TASKS, "disable") == (200, {"state": "disabled"})
    assert act(world, NOTES, "disable") == (200, {"state": "disabled"})
    assert act(world, TASKS, "enable") == (409, {"error": "dependency_disabled", "dependencies": [NOTES]})
    assert act(world, NOTES, "enable") == (200, {"state": "enabled"})
    assert act(world, TASKS, "enable") == (200, {"state": "enabled"})
    assert act(world, TASKS, "enable") == (409, {"error": "not_disabled", "state": "enabled"})


def test_a_disabled_dependency_still_counts_as_installed(world: World) -> None:
    installed(world, NOTES)
    assert act(world, NOTES, "disable") == (200, {"state": "disabled"})
    assert act(world, TASKS, "install") == (200, {"state": "installing"})


def test_a_failed_install_is_retried_or_dropped(world: World) -> None:
    assert act(world, NOTES, "install")[0] == 200
    world.plugins.set_state(org_id(world), NOTES, "failed", "the database refused")
    row = page(world)["installed"][0]
    assert (row["state"], row["reason"]) == ("failed", "the database refused")
    assert act(world, NOTES, "retry") == (200, {"state": "installing"})
    world.plugins.set_state(org_id(world), NOTES, "failed", "again")
    assert act(world, NOTES, "drop") == (200, {"state": "removed"})
    listed = page(world)
    assert listed["installed"] == [] and [r["state"] for r in listed["removed"]] == ["removed"]
    assert NOTES in [c["passport_id"] for c in listed["marketplace"]]
    assert act(world, NOTES, "retry")[0] == 404  # nothing live to retry any more


def test_one_search_over_both_tabs(world: World) -> None:
    installed(world, NOTES)
    found = page(world, "note")
    assert [r["passport_id"] for r in found["installed"]] == [NOTES]
    assert [c["passport_id"] for c in found["marketplace"]] == [TASKS]  # its description says notes
    assert found["counts"] == {"installed": 1, "marketplace": 1}
    assert page(world, "crm")["counts"] == {"installed": 0, "marketplace": 0}
    assert page(world, "%")["counts"] == {"installed": 0, "marketplace": 0}  # a wildcard is a character


def test_details_of_a_plugin(world: World) -> None:
    details = world.client.get(f"/api/v1/organizations/{CODE}/plugins/{TASKS}").json()
    assert details["dependencies"] == [{"passport_id": NOTES, "installed": False}]
    assert (details["schema_name"], details["database_user"], details["deployed"]) == ("tasks_1_0_0", "plg_tasks_1_0_0", False)
    assert details["sections"] == [{"title": "My tasks", "path": "/"}] and details["state"] is None
    assert world.client.get(f"/api/v1/organizations/{CODE}/plugins/{SECRET}").status_code == 404


def test_anyone_but_an_administrator_gets_404(world: World) -> None:
    admin = dict(world.client.cookies.items())
    world.client.cookies.clear()
    world.signed(world.sign_up(email="ilya@example.com", name="Ilya"))
    member = next(a["id"] for a in world.storage.tables["account"] if a["email"] == "ilya@example.com")
    for is_admin in (None, False):
        if is_admin is False:
            world.storage.tables['"user"'].append(
                {"organization_id": org_id(world), "id": str(uuid.uuid4()), "account_id": member, "name": "Ilya",
                 "is_admin": False, "status": "active", "created_at": None, "updated_at": None}
            )
        assert world.client.get(f"/api/v1/organizations/{CODE}/plugins").status_code == 404
        assert world.client.get(f"/api/v1/organizations/{CODE}/plugins/{NOTES}").status_code == 404
        for verb in ("install", "retry", "drop", "disable", "enable"):
            assert act(world, NOTES, verb)[0] == 404, verb
    world.client.cookies.clear()
    for name, value in admin.items():
        world.client.cookies.set(name, value)
    assert page(world)["counts"]["marketplace"] == 3

@pytest.mark.parametrize(
    ("active", "status"),
    [(None, "extension_missing"), ("1.0.0", "compatible"), ("1.1.0", "compatible"), ("2.0.0", "extension_range")],
)
def test_requirements_on_cards_and_details_are_scoped_and_batched(world, active, status):
    version = world.plugins.tables["plugin_version"][0]["id"]
    world.plugins.requirements[version] = [("probe", ">=1.0,<2")]
    if active:
        world.plugins.active["probe"] = active
    listed = page(world)["marketplace"]
    assert world.plugins.reads == 1 and world.plugins.guards == 0
    expected = [dict(extension="probe", version=">=1.0,<2", installed_version=active, status=status)]
    assert listed[1]["extension_requirements"] == expected
    assert listed[0]["extension_requirements"] == listed[2]["extension_requirements"] == []
    assert listed[1]["dependencies"] == []
    details = world.client.get(f"/api/v1/organizations/{CODE}/plugins/{NOTES}").json()
    assert details["extension_requirements"] == expected
    assert "source" not in str(expected) and "extensions" not in details
    assert world.plugins.reads == 2
    assert act(world, SECRET, "install")[0] == 404
    assert world.plugins.reads==2


def test_activating_a_provider_rechecks_existing_consumers_and_retry(world):
    first = world.plugins.offer("io.test.a", "a", "First")
    second = world.plugins.offer("io.test.b", "b", "Second")
    for version, name in ((first, "b"), (second, "a")):
        world.plugins.tables["plugin_optional_dependencies"].append(
            dict(plugin_version_id=version, passport_id=f"io.test.{name}", provider_name=name, version_range=">=1")
        )
    from tests.test_journal_grants import _bind

    def confirm(plugin, verb):
        tab = _bind(world)
        data = {"code": CODE, "passport_id": plugin}
        plan = world.client.post("/api/v1/plugins/preview", headers=tab, json=dict(data, operation=verb))
        response = world.client.post(f"/api/v1/plugins/{verb}", headers=tab, json=dict(data, review=plan.json()["review"]))
        return response.status_code, response.json()

    assert confirm("io.test.b", "install")[0] == 200
    world.plugins.set_state(org_id(world), "io.test.b", "failed")
    assert confirm("io.test.a", "install")[0] == 200
    world.plugins.set_state(org_id(world), "io.test.a", "enabled")
    assert confirm("io.test.b", "retry") == (
        409,
        {"error": "dependency_cycle", "chain": ["io.test.a", "io.test.b", "io.test.a"]},
    )
    assert confirm("io.test.a", "disable")[0] == 200
    assert confirm("io.test.b", "retry")[0] == 200
    world.plugins.set_state(org_id(world), "io.test.b", "enabled")
    assert confirm("io.test.a", "enable")[0] == 409
    assert confirm("io.test.b", "disable")[0] == 200
    assert confirm("io.test.a", "enable")[0] == 200


def test_another_organization_cannot_supply_a_provider_even_for_the_same_administrator(world):
    installed(world, NOTES)
    other = "second-workspace"
    assert world.client.post("/api/v1/organizations", json={"name": "Second", "code": other}).status_code == 200
    refused = world.client.post("/api/v1/plugins/install", json={"code": other, "passport_id": TASKS})
    assert refused.status_code == 409 and refused.json() == {"error": "missing_dependency", "missing": [NOTES]}
    assert len(world.plugins.tables["organization_plugin"]) == 1
    assert world.plugins.tables["organization_plugin"][0]["organization_id"] == org_id(world)
