"""Replay the same signed requests at the gateway and the runner's actual ASGI boundary."""

import hashlib
from uuid import uuid4

import pytest
from maxitor.core.plugins.delegation_guard import DelegationGuard
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.presence.following import Following
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from starlette.responses import JSONResponse
from starlette.testclient import TestClient

from tests import optional_fixture as f
from tests.test_plugin_availability import ask
from tests.test_presence import join

ITEM = "/p/catalog/api/atlas/items?id=7"
METHODS = ("GET", "POST")


@pytest.fixture
def access(monkeypatch):
    world = f.pair()
    keys = PluginTokensController(world.gateway_key)
    calls = []

    async def provider(scope, receive, send):
        bearer = dict(scope["headers"])[b"authorization"].decode().removeprefix("Bearer ")
        claims = keys.read(bearer)
        assert claims and claims["aud"] == "org.catalog" and claims["org"] == "atlas"
        calls.append((scope["method"], claims["sub"], claims["roles"]))
        await JSONResponse({"title": "Private item"})(scope, receive, send)

    # Keep both HTTP contracts. Only the loopback transport is replaced in this suite.
    def verify(guard, credential, payload):
        return world.client.post(
            f.BASE + "delegation/check", json=payload, headers={"authorization": credential}
        ).status_code

    monkeypatch.setattr(DelegationGuard, "verify", verify)
    release = f.selected(world, "catalog")["plugin_version_id"]
    client = TestClient(DelegationGuard(provider, "catalog", release, "http://verifier"))
    yield world, client, calls
    client.close()


def invoke(client, method, token):
    return client.request(method, ITEM, headers={"Authorization": "Bearer " + token})


def delegate(world, token, method):
    return f.exchange(world, token, method=method, write=method == "POST")


def capture(access, token):
    world, client, calls = access
    saved = {}
    for method in METHODS:
        result = delegate(world, token, method)
        assert result.status_code == 200
        saved[method] = result.json()["token"]
        assert invoke(client, method, saved[method]).json() == {"title": "Private item"}
    assert [call[0] for call in calls[-2:]] == list(METHODS)
    return saved


def deny_first_requests(access, original, delegated):
    world, client, calls = access
    count = len(calls)
    for method, bearer in delegated.items():
        # The recipient must reject even if no other caller has observed the change yet.
        refused = invoke(client, method, bearer)
        assert refused.status_code in (401, 403, 404)
        assert refused.content == b"" and "no-store" in refused.headers["cache-control"]
        refused = delegate(world, original, method)
        assert refused.status_code in (401, 403, 404)
        assert not {"address", "token", "title"} & refused.json().keys()
    assert len(calls) == count


def grant_journal(world):
    """Add an independently approved journal. The declared edge cannot delegate to it."""
    board = f.selected(world, "board")
    plugins = world.plugins
    release = plugins.offer(JOURNAL_ID, "journal", "Journal", deployed=True)
    row = dict(board, id=str(uuid4()), plugin_id=plugins._version_of(release)["plugin_id"], plugin_version_id=release)
    plugins.tables["organization_plugin"].append(row)
    plugins.tables["plugin_optional_dependencies"].append(
        dict(
            plugin_version_id=board["plugin_version_id"],
            passport_id=JOURNAL_ID,
            provider_name="journal",
            version_range=">=1",
        )
    )
    grant = dict(
        id=str(uuid4()),
        organization_id=row["organization_id"],
        organization_plugin_id=row["id"],
        plugin_version_id=release,
        generation=str(uuid4()),
        wheel_digest=plugins._version_of(release)["sha256"],
        started_at=plugins.clock,
        ended_at=None,
    )
    plugins.tables["organization_journal_grants"].append(grant)
    return grant


@pytest.mark.parametrize("reason", ["membership", "role", "approval", "logout", "follow"])
def test_cached_reads_and_writes_stop_at_both_boundaries(access, reason):
    world, _, calls = access
    grant = grant_journal(world) if reason == "approval" else None
    tab = join(world, f.ORG)
    original = f.issued(world, tab=tab, tab_revision=0)
    delegated = capture(access, original)
    actor = world.storage.tables['"user"'][0]
    assert calls[0][1] == actor["account_id"]
    if reason == "membership":
        actor["status"] = "blocked"
    elif reason == "role":
        actor["is_admin"] = False
    elif reason == "approval":
        assert f.exchange(world, original, plugin="journal", scope="/p/journal/api/atlas/log").status_code == 404
        grant["ended_at"] = world.plugins.clock
    elif reason == "logout":
        world.presence.revoked.add(PluginTokensController(world.gateway_key).read(original)["sid"])
    else:
        forest = world.presence.forests.setdefault(actor["organization_id"], Following())
        forest.follow(actor["account_id"], "leader", tab)
        world.presence.write_versions[tab] = 1
    deny_first_requests(access, original, delegated)
    if grant:
        grant.update(ended_at=None, generation=str(uuid4()))
        deny_first_requests(access, original, delegated)
    if reason == "follow":
        # A freshly bound read still works in Follow. Writes and unrelated tabs have separate decisions.
        following = f.issued(world, tab=tab, tab_revision=1)
        assert delegate(world, following, "GET").is_success
        assert delegate(world, following, "POST").status_code == 403
        capture(access, f.issued(world, tab=join(world, f.ORG), tab_revision=0))
        forest.unlink(actor["account_id"])
        deny_first_requests(access, original, delegated)


def replace_release(world, name):
    """Give the plugin a distinct compatible release, including its own nodes and processes."""
    plugins = world.plugins
    row = f.selected(world, name)
    old, new = row["plugin_version_id"], str(uuid4())
    plugins.tables["plugin_version"].append(dict(plugins._version_of(old), id=new, version="1.1.0", sha256="c" * 64))
    for table, column in (
        ("plugin_node", "plugin_version_id"),
        ("plugin_optional_dependencies", "plugin_version_id"),
        ("plugin_process", "version_id"),
    ):
        source = [r for r in plugins.tables[table] if r[column] == old]
        plugins.tables[table].extend({**r, column: new} for r in source)
    row["plugin_version_id"] = new
    f.advance(row)
    return old


@pytest.mark.parametrize("plugin", ["board", "catalog"])
@pytest.mark.parametrize("transition", ["disabled", "removed", "replaced"])
def test_stale_credentials_never_return_with_the_same_release(access, plugin, transition):
    world, _, _ = access
    tab = join(world, f.ORG)

    def current():
        return f.issued(world, tab=tab, tab_revision=0)

    row = f.selected(world, plugin)
    row["created_at"] = row["created_at"].replace(microsecond=0)
    original = current()
    saved = capture(access, original)
    if transition == "replaced":
        previous = replace_release(world, plugin)
        replacement = current()
        assert delegate(world, replacement, "GET").is_success
    else:
        row["state"] = transition
        f.advance(row)
    deny_first_requests(access, original, saved)
    if transition == "replaced":
        row["plugin_version_id"] = previous
    else:
        row["state"] = "enabled"
    f.advance(row)
    assert row["updated_at"].replace(microsecond=0) == row["created_at"]
    deny_first_requests(access, original, saved)
    if transition == "replaced":
        assert delegate(world, replacement, "GET").status_code == 401
    capture(access, current())


def test_service_calls_are_bound_to_the_selected_version_and_cannot_reuse_the_delegation(access):
    world, client, calls = access
    version = world.plugins._version_of(f.selected(world, "board")["plugin_version_id"])
    key = uuid4().hex
    version["service_key_hash"] = hashlib.sha256(key.encode()).hexdigest()
    data = {"service_key": key, "organization": f.ORG}
    service = world.client.post(f.BASE + "service-token", json=data).json()["token"]
    result = delegate(world, service, "GET")
    assert result.status_code == 200
    proof = result.json()["token"]
    assert invoke(client, "GET", proof).status_code == 200
    assert calls == [("GET", "plugin:org.board", ["service"])]
    assert ask(world, proof).status_code == 401
    assert f.exchange(world, proof, plugin="board", scope="/p/board/api/atlas/summary").status_code == 401
    replace_release(world, "board")
    assert world.client.post(f.BASE + "service-token", json=data).status_code == 401
    deny_first_requests(access, service, {"GET": proof})
