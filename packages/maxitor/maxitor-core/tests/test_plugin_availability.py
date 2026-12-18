"""Discovery only exposes the current consumer's declared booleans."""

from uuid import uuid4

from tests.optional_fixture import BASE, ORG, exchange, issued, pair, replay, selected


def ask(w, token, provider="org.catalog", organization=ORG):
    return w.client.post(
        BASE + "availability",
        json=dict(organization=organization, provider_id=provider),
        headers={"Authorization": "Bearer " + token},
    )


def test_discovery_is_private_and_does_not_authorize_the_subsequent_operation():
    w = pair()
    token = issued(w)
    r = ask(w, token)
    assert r.status_code == 200 and r.json() == {"available": True, "attachments": {"summary": True, "other": False}}
    assert "no-store" in r.headers["cache-control"] and "private" in r.headers["cache-control"]
    delegated = exchange(w, token).json()["token"]
    for other in (delegated, "invalid"):
        assert ask(w, other).status_code == 401
    for code in ("other", "missing"):
        assert ask(w, token, organization=code).status_code == 401
        assert ask(w, "invalid", organization=code).status_code == 401
        assert replay(w, delegated, organization=code, scope=f"/p/catalog/api/{code}/items").status_code == 401
        assert exchange(w, token, organization=code, scope=f"/p/catalog/api/{code}/items").status_code == 401
    for name in ("org.unknown", "org.board"):
        assert ask(w, token, name).status_code == 404
    selected(w, "catalog")["state"] = "disabled"
    assert exchange(w, token).status_code in (401, 404)


def test_four_unavailable_states_give_identical_answers_and_api_only_has_no_attachments():
    w = pair()
    tables = w.plugins.tables
    row = selected(w, "catalog")
    version = w.plugins._version_of(row["plugin_version_id"])
    for state, version_text, protected in (
        ("removed", "1", False),
        ("disabled", "1", False),
        ("enabled", "2", False),
        ("enabled", "1", True),
    ):
        row["state"] = state
        version.update(version=version_text, protected=protected)
        reply = ask(w, issued(w))
        assert reply.status_code == 200 and reply.json() == {
            "available": False,
            "attachments": {"summary": False, "other": False},
        }
    version["protected"] = False
    root = next(n for n in tables["plugin_node"] if n["full_name"] == "catalog:items")
    root["each_key"] = "lost"
    fresh = issued(w)
    assert ask(w, fresh).json() == {"available": True, "attachments": {"summary": False, "other": False}}
    assert exchange(w, fresh).is_success
    tables["plugin_node"] = [
        n for n in tables["plugin_node"] if not n["full_name"].startswith("board:") or n["parent"] == "root"
    ]
    assert ask(w, issued(w)).json() == {"available": True, "attachments": {}}
    from maxitor.core.plugins.plugin_tokens import PluginTokensController

    keys = PluginTokensController(w.gateway_key)
    foreign = keys.issue_delivery(
        recipient="org.board", release="v", organization=uuid4(), code=ORG, generation="g", receiver="/receive"
    )
    assert ask(w, foreign).status_code == 401
    assert ask(w, keys.issue_writer("org.board", "v", "web", "tag")).status_code == 401
