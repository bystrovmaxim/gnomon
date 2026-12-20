"""An organization grant is separate from installation and cannot travel with an old digest."""

from uuid import uuid4

from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID

from tests.test_plugins_page import CODE
from tests.test_plugins_page import world as world

BASE = "/api/v1/plugins/events/journal/"


def test_forged_consent_and_stale_head_do_not_change_installation(world):
    version = world.plugins.offer(JOURNAL_ID, "event_log", "Event Log", sections=(("Event Log", "/"),))
    draft = {
        "code": CODE,
        "installation": str(uuid4()),
        "digest": "a" * 64,
        "version_id": version,
        "confirmed": True,
        "review": "0" * 64,
    }
    assert world.client.post(BASE + "grant", json=draft).status_code == 409
    for invalid in (False, 1, "true"):
        assert world.client.post(BASE + "grant", json={**draft, "confirmed": invalid}).status_code == 422
    assert (
        world.client.post(
            BASE + "revoke",
            json={"code": CODE, "installation": draft["installation"], "generation": str(uuid4()), "digest": "b" * 64},
        ).status_code
        == 409
    )
    assert not world.plugins.tables["organization_plugin"]
    assert world.client.post(BASE + "grant", json={**draft, "code": "foreign"}).status_code == 404


def _bind(world):
    request = world.client.post(
        "/api/v1/presence/bind", json={"code": CODE}, headers={"Origin": "http://localhost:3000"}
    )
    return {"x-maxitor-tab": request.json()["binding"], "x-maxitor-tab-revision": "0"}


def _installable(world, monkeypatch):
    import json

    from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
    from maxitor_plugin_sdk.events.envelope import EVENTS_ROLE
    from maxitor_plugin_sdk.events.journal_event import JournalEvent
    from maxitor_plugin_sdk.events.journal_policy import PATH

    version = world.plugins.offer(JOURNAL_ID, "event_log", "Event Log", sections=(("Event Log", "/"),))
    world.plugins.requirements[version] = [("events", ">=1,<2")]
    world.plugins.active = {"events": "1.4.0"}
    world.plugins.pending = world.plugins.active

    async def inventory():
        receiver = {
            "roles": [EVENTS_ROLE],
            "path": PATH,
            "route": "/p/event_log/api/{organization}" + PATH,
            "action": "Journal",
            "envelope": JournalEvent.model_json_schema(),
        }
        journal = {"id": str(uuid4()), "receiver": PATH, "scope": "organization", "schema": json.dumps(receiver)}
        return [
            PluginsStorage._inventory_release(dict(
                version_id=version,
                plugin_id=str(uuid4()),
                passport_id=JOURNAL_ID,
                name="event_log",
                version="1.0.0",
                core_range=">=4,<5",
                sha256="a" * 64,
                declarations=json.dumps(dict(
                    journal=journal, catalog=[], dependencies=[], optional=[], rules=[], capture=str(uuid4())
                )),
            ))
        ]

    monkeypatch.setattr(world.plugins, "event_inventory", inventory)
    return version


def _reject_other_reviews(world, request, first, other):
    for wrong in ({"digest": "c" * 64}, {"installation": str(uuid4())}, {"version_id": str(uuid4())}):
        assert world.client.post(BASE + "grant", json={**request, **wrong}, headers=first).status_code == 409
    assert world.client.post(BASE + "grant", json=request, headers=other).status_code == 409
    assert (
        world.client.post(
            "/api/v1/plugins/install", json={"code": CODE, "passport_id": JOURNAL_ID}, headers=first
        ).status_code
        == 409
    )
    assert not world.plugins.tables["organization_plugin"]


def _check_coverage(world, monkeypatch, token, org):
    checked = world.client.post(BASE + "check", json={"proof": token, "code": CODE})
    assert checked.status_code == 200 and "gaps" in checked.json()
    with monkeypatch.context() as m:
        from maxitor.core.plugins.actions import check_journal_action
        from maxitor.core.plugins.event_preview import EventSourceSchema

        async def sources(_store, organization):
            assert organization == org
            return [
                EventSourceSchema(writer="io.test.legacy", version="1.0.0", capture=False),
                EventSourceSchema(writer="core", version="4.23.0", capture=True),
            ]

        m.setattr(check_journal_action, "source_coverage", sources)
        current = world.client.post(BASE + "check", json={"proof": token, "code": CODE})
        assert current.json()["gaps"] == ["io.test.legacy"]


def _check_failed_revocation(world, monkeypatch, stop, first, changes, closed, org, token):
    assert (
        world.client.post(BASE + "revoke", json={**stop, "generation": str(uuid4())}, headers=first).status_code == 409
    )
    assert changes == [(org, False)]
    from maxitor.core.errors import ConflictError

    async def refuse(*args):
        raise ConflictError("rollback")

    with monkeypatch.context() as m:
        m.setattr(world.plugins, "end_journal_grant", refuse)
        assert world.client.post(BASE + "revoke", json=stop, headers=first).status_code == 409
    assert changes == [(org, False)] and not closed
    assert world.client.post(BASE + "check", json={"proof": token, "code": CODE}).status_code == 200


def test_grant_is_bound_to_review_tab_and_current_release_then_invalidates_after_commit(world, monkeypatch):
    from maxitor.core.extension_api.delivery import EndPeriodResult

    from tests.test_plugins_page import org_id

    org = org_id(world)
    version = _installable(world, monkeypatch)
    first, other = _bind(world), _bind(world)
    changes = []
    closed = []

    async def reconcile(params):
        closed.append(params)
        return EndPeriodResult(resolved=2)

    def invalidated(key):
        changes.append((key, world.plugins.tables["organization_journal_grants"][-1]["ended_at"] is not None))

    monkeypatch.setattr(world.presence, "invalidate", invalidated)
    with world.intake.connected(reconcile, operations={"reconcile": reconcile}):
        url = f"/api/v1/organizations/{CODE}/plugins/{JOURNAL_ID}"
        detail = world.client.get(url, headers=first).json()
        plan = detail["event_access"]
        assert plan["journal"] and plan["generation"] is None and not changes
        request = {
            "code": CODE,
            "version_id": version,
            "digest": detail["sha256"],
            "installation": plan["installation"],
            "review": plan["review"],
            "confirmed": True,
        }
        _reject_other_reviews(world, request, first, other)
        result = world.client.post(BASE + "grant", json=request, headers=first)
        assert result.status_code == 200, result.text
        assert changes == [(org, False)]
        world.plugins.set_state(org, JOURNAL_ID, "enabled")
        world.plugins.tables["plugin_process"].append(
            {"version_id": version, "kind": "backend", "address": "http://127.0.0.1:8050"}
        )
        call = {"plugin": "event_log", "organization": CODE, "kind": "backend"}
        passed = world.client.post("/api/v1/gateway/pass", json=call)
        assert passed.status_code == 200, passed.text
        token = passed.json()["token"]
        _check_coverage(world, monkeypatch, token, org)
        tree = f"/api/v1/organizations/{CODE}"
        assert "event_log" in world.client.get(tree).json()["owners"]
        with monkeypatch.context() as m:
            m.setitem(world.storage.tables['"user"'][0], "is_admin", False)
            assert world.client.get(url, headers=first).status_code == 404
            assert world.client.post(BASE + "check", json={"proof": token, "code": CODE}).status_code in (403, 404)
            assert all(n["owner"] != "event_log" for n in world.client.get(tree).json()["tree"])
        stop = {
            "code": CODE,
            "generation": result.json()["generation"],
            "installation": plan["installation"],
            "digest": detail["sha256"],
        }
        _check_failed_revocation(world, monkeypatch, stop, first, changes, closed, org, token)
        assert world.client.post(BASE + "revoke", json=stop, headers=first).status_code == 200
        assert "event_log" not in world.client.get(tree).json()["owners"]
        assert changes == [(org, False), (org, True)]
        assert len(closed) == 1 and str(closed[0].grant) == stop["generation"]
        assert world.client.post("/api/v1/gateway/pass", json=call).status_code in (403, 404)
        assert world.client.post(BASE + "check", json={"proof": token, "code": CODE}).status_code in (403, 404)
        assert world.client.post(BASE + "grant", json=request, headers=first).status_code == 409
        new = world.client.get(url, headers=first).json()["event_access"]
        ok = world.client.post(BASE + "grant", json={**request, "review": new["review"]}, headers=first)
        assert ok.status_code == 200 and ok.json()["generation"] != stop["generation"]
        assert world.client.post(BASE + "check", json={"proof": token, "code": CODE}).status_code in (403, 404)


def test_approval_rechecks_optional_effects_and_disallows_a_regular_proof(world, monkeypatch):
    from tests.test_plugins_page import NOTES, installed, org_id

    installed(world, NOTES)
    version = _installable(world, monkeypatch)
    world.plugins.tables["plugin_optional_dependencies"].append(
        dict(plugin_version_id=version, passport_id=NOTES, provider_name="notes", version_range=">=0")
    )
    tab = _bind(world)
    url = f"/api/v1/organizations/{CODE}/plugins/{JOURNAL_ID}"
    with world.intake.connected(lambda _: None, operations={"reconcile": lambda _: None}):
        detail = world.client.get(url, headers=tab).json()
        scope = detail["event_access"]
        assert scope["effects"][0]["after"]["reason"] == "connected"
        form = dict(
            code=CODE,
            version_id=version,
            digest=detail["sha256"],
            confirmed=True,
            review=scope["review"],
            installation=scope["installation"],
        )
        regular = world.client.post(
            "/api/v1/plugins/preview", headers=tab, json={"code": CODE, "operation": "disable", "passport_id": NOTES}
        ).json()
        assert (
            world.client.post(BASE + "grant", json=dict(form, review=regular["review"]), headers=tab).status_code == 409
        )
        world.plugins.set_state(org_id(world), NOTES, "disabled")
        assert world.client.post(BASE + "grant", json=form, headers=tab).status_code == 409
        assert (
            len(world.plugins.tables["organization_plugin"]) == 1
            and not world.plugins.tables["organization_journal_grants"]
        )
        fresh = world.client.get(url, headers=tab).json()["event_access"]
        form.update(review=fresh["review"], installation=fresh["installation"])
        accepted = world.client.post(BASE + "grant", json=form, headers=tab)
        assert accepted.status_code == 200, accepted.text
        world.plugins.set_state(org_id(world), JOURNAL_ID, "disabled")
        renewed = world.client.get(url, headers=tab).json()["event_access"]
        assert renewed["generation"] == accepted.json()["generation"]
        again = world.client.post(BASE + "grant", json=dict(form, review=renewed["review"]), headers=tab)
        assert again.status_code == 200, again.text
        old = dict(
            code=CODE, generation=renewed["generation"], installation=form["installation"], digest=form["digest"]
        )
        assert world.client.post(BASE + "revoke", json=old, headers=tab).status_code == 409
