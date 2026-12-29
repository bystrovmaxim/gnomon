# packages/maxitor/maxitor-core/tests/test_plugins_tokens.py
"""
Plugin tokens: signed with the core's Ed25519 key for one plugin and 60 seconds, checked by a plugin through the
core's JWKS with AOA's own coordinator; refused for another plugin, another key or once expired; a plugin calls a
direct dependency by exchanging its token and is refused for anything else; a version's service key gives the plugin
a token for itself and nothing else does; the core refuses to start without its key.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.server import create_app
from maxitor.core.settings import CoreSettings

from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator
from tests.fakes import World

CODE = "severny-veter"


def tokens() -> PluginTokensController:
    return PluginTokensController(Ed25519PrivateKey.generate())


# ── the controller ────────────────────────────────────────────────────────────


def test_a_token_names_its_plugin_person_organization_and_roles_for_a_minute() -> None:
    signer = tokens()
    claims = signer.read(signer.issue("io.x.notes", "a1", "s1", "acme", ["member"], datetime.now(UTC)))
    assert claims is not None
    assert {k: claims[k] for k in ("iss", "aud", "sub", "sid", "org", "roles")} == {
        "iss": "maxitor", "aud": "io.x.notes", "sub": "a1", "sid": "s1", "org": "acme", "roles": ["member"]
    }
    assert claims["exp"] - claims["iat"] == 60


def test_a_token_of_another_key_or_expired_is_not_read() -> None:
    assert tokens().read(tokens().issue("io.x.notes", "a1", "s1", "acme", ["member"], datetime.now(UTC))) is None
    signer = tokens()
    assert signer.read(signer.issue("io.x.notes", "a1", "s1", "acme", ["member"], datetime.now(UTC) - timedelta(minutes=2))) is None
    assert signer.read("not a token") is None


def test_the_key_never_shows() -> None:
    signer = tokens()
    assert "PRIVATE" not in repr(signer) and signer.kid in repr(signer)


class Request:
    """What AOA's coordinator reads of an HTTP request."""

    def __init__(self, token: str) -> None:
        self.headers = {"authorization": f"Bearer {token}"}
        self.url = type("U", (), {"path": "/p/notes/api/acme/notes"})()
        self.method = "GET"
        self.client = None
        self.path_params: dict[str, Any] = {}
        self.query_params: dict[str, Any] = {}


async def test_a_plugin_checks_its_token_by_the_jwks_and_refuses_another_plugins(monkeypatch: pytest.MonkeyPatch) -> None:
    signer = tokens()
    # The plugin fetches the JWKS from the core over HTTP; here the answer is the controller's own.
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _client: signer.jwks())
    coordinator = JwtAuthCoordinator(
        jwks_url="http://127.0.0.1:8020/api/v1/jwks", algorithm="EdDSA", audience="io.x.notes", issuer="maxitor",
        role_registry={}, session_id_claim="sid",
    )
    mine = await coordinator.process(Request(signer.issue("io.x.notes", "a1", "s1", "acme", ["member"], datetime.now(UTC))))
    assert mine is not None and mine.user.user_id == "a1"
    theirs = await coordinator.process(Request(signer.issue("io.x.tasks", "a1", "s1", "acme", ["member"], datetime.now(UTC))))
    assert theirs is None


def test_the_jwks_is_published_over_http() -> None:
    world = World()
    answer = world.client.get("/api/v1/jwks")
    assert answer.status_code == 200
    [key] = answer.json()["keys"]
    assert key["kty"] == "OKP" and key["crv"] == "Ed25519" and key["alg"] == "EdDSA" and set(key) == {"kty", "crv", "x", "kid", "use", "alg"}


def test_the_core_does_not_start_without_its_key() -> None:
    with pytest.raises(ValueError, match="MAXITOR_GATEWAY_KEY_FILE"):
        create_app(CoreSettings(session_secret="s"), resources={"core": object(), "plugins": object()})


# ── exchange and service tokens over HTTP ─────────────────────────────────────


@pytest.fixture
def world() -> World:
    w = World()
    w.signed(w.sign_up())
    assert w.client.post("/api/v1/organizations", json={"name": "Severny Veter", "code": CODE}).status_code == 200
    organization = next(o["id"] for o in w.storage.tables["organization"] if o["code"] == CODE)
    notes = w.plugins.offer("io.x.notes", "notes", "Notes", deployed=True)
    tasks = w.plugins.offer("io.x.tasks", "tasks", "Tasks", deployed=True, needs=("io.x.notes",))
    calendar = w.plugins.offer("io.x.calendar", "calendar", "Calendar", deployed=True)
    for version_id in (notes, tasks, calendar):
        plugin_id = next(v["plugin_id"] for v in w.plugins.tables["plugin_version"] if v["id"] == version_id)
        w.plugins.tables["organization_plugin"].append(
            {"organization_id": organization, "plugin_id": plugin_id, "plugin_version_id": version_id, "state": "enabled"}
        )
        w.plugins.tables["plugin_process"].append({"version_id": version_id, "kind": "backend", "address": "http://127.0.0.1:4100"})
    w.plugins.tables["plugin_version"][1]["service_key_hash"] = hashlib.sha256(b"the tasks key").hexdigest()
    return w


def signer_of(world: World) -> PluginTokensController:
    return PluginTokensController(world.gateway_key)


def exchange(world: World, token: str, plugin: str, organization: str = CODE) -> Any:
    return world.client.post(
        "/api/v1/gateway/exchange",
        json={
            "token": token,
            "plugin": plugin,
            "organization": organization,
            "kind": "backend",
            "method": "GET",
            "scope": f"/p/{plugin}/api/{organization}/items",
        },
    )


def original_for(world: World, name: str = "tasks") -> str:
    world.storage.tables['"user"'][0]["is_admin"] = False
    reply = world.client.post("/api/v1/gateway/pass", json={"plugin": name, "organization": CODE, "kind": "backend"})
    assert reply.is_success, reply.text
    return reply.json()["token"]


def test_a_plugin_calls_its_dependency_as_the_same_person(world: World) -> None:
    caller = original_for(world)
    answer = exchange(world, caller, "notes")
    assert answer.status_code == 200, answer.text
    claims = signer_of(world).read(answer.json()["token"])
    assert claims is not None and claims["aud"] == "io.x.notes"
    source = signer_of(world).read(caller)
    assert source and (claims["sub"], claims["sid"], claims["org"], claims["roles"]) == (
        source["sub"],
        source["sid"],
        CODE,
        ["member"],
    )
    assert answer.json()["address"] == "http://127.0.0.1:4100"


def test_a_plugin_that_is_not_a_dependency_is_out_of_reach(world: World) -> None:
    caller = original_for(world)
    assert exchange(world, caller, "calendar").status_code == 404
    notes = original_for(world, "notes")
    assert exchange(world, notes, "tasks").status_code == 404


def test_a_foreign_or_mismatched_token_is_unauthorized(world: World) -> None:
    assert exchange(world, tokens().issue("io.x.tasks", "a1", "s1", CODE, ["member"], datetime.now(UTC)), "notes").status_code == 401
    other = signer_of(world).issue("io.x.tasks", "a1", "s1", "beta", ["member"], datetime.now(UTC))
    assert exchange(world, other, "notes").status_code == 401


def service(world: World, key: str, organization: str = CODE) -> Any:
    return world.client.post("/api/v1/gateway/service-token", json={"service_key": key, "organization": organization})


def test_a_service_key_gives_the_plugin_a_token_for_itself(world: World) -> None:
    answer = service(world, "the tasks key")
    assert answer.status_code == 200, answer.text
    delegated = exchange(world, answer.json()["token"], "notes")
    assert delegated.is_success
    assert signer_of(world).read(delegated.json()["token"])["sub"] == "plugin:io.x.tasks"
    claims = signer_of(world).read(answer.json()["token"])
    assert claims is not None
    assert (claims["aud"], claims["sub"], claims["roles"], claims["org"]) == ("io.x.tasks", "plugin:io.x.tasks", ["service"], CODE)


def test_another_key_or_organization_gives_nothing(world: World) -> None:
    assert service(world, "a made-up key").status_code == 401
    assert service(world, "the tasks key", "beta").status_code == 401


def test_dependency_and_cached_tokens_keep_the_live_tab_restriction(world: World) -> None:
    from maxitor.core.presence.following import Following

    from tests.test_presence import join

    first, second = join(world, CODE), join(world, CODE)
    def token_for(binding: str | None) -> str:
        response = world.client.post("/api/v1/gateway/pass", json={
            "organization": CODE, "plugin": "tasks", "kind": "backend", "tab": binding, "tab_revision": 0,
        })
        assert response.is_success
        return response.json()["token"]

    incomplete = world.client.post("/api/v1/gateway/pass", json={
        "organization": CODE, "plugin": "tasks", "kind": "backend", "write": True, "tab": first,
    })
    assert incomplete.json() == {"error": "tab_binding_required"}
    original, independent, unbound = (token_for(binding) for binding in (first, second, None))
    delegated = exchange(world, original, "notes").json()["token"]
    signer = signer_of(world)
    claims = signer.read(original)
    assert claims and signer.read(delegated)["tab"] == first
    def decide(token: str, audience: str = "io.x.tasks"):
        return world.client.post("/api/v1/presence/plugin-write",
                                 json={"token": token, "organization": CODE, "audience": audience})

    for allowed in (decide(original), decide(delegated, "io.x.notes")):
        assert allowed.status_code == 200 and allowed.json() == {}
    assert decide(unbound).json() == {"error": "tab_binding_required"}
    assert decide(original, "io.x.notes").json() == {"error": "invalid_plugin_token"}
    org = world.storage.tables["organization"][0]["id"]
    forest = world.presence.forests.setdefault(org, Following())
    forest.follow(claims["sub"], "leader", first)
    world.presence.write_versions[first] = 1
    for token, aud in ((original, "io.x.tasks"), (delegated, "io.x.notes")):
        assert decide(token, aud).json() == {"error": "following_read_only"}
    assert decide(independent).is_success
    forest.unlink(claims["sub"])
    assert decide(original).json() == {"error": "stale_tab_revision"}
    world.storage.tables['"user"'][0]["is_admin"] = False
    assert decide(independent).json() == {"error": "membership_required"}

def test_extension_name_grants_no_plugin_token_or_route(world: World) -> None:
    version = world.plugins.tables["plugin_version"][1]["id"]
    world.plugins.requirements[version] = [("calendar", ">=1,<2")]
    world.plugins.active = {"calendar": "1.1.0"}
    assert service(world, "calendar").status_code == 401
    caller = original_for(world)
    assert exchange(world, caller, "calendar").status_code == 404


def test_exchange_cannot_forward_a_delivery_identity_or_internal_roles(world: World) -> None:
    signer = signer_of(world)
    delivery = signer.issue_delivery(recipient="io.x.tasks", release="v1", organization=uuid4(),
                                     code=CODE, generation="g", receiver="/receive")
    assert exchange(world, delivery, "notes").status_code == 401
    claims = signer.read(original_for(world))
    assert claims is not None
    import jwt
    for supplied in (["events"], ["core-extension"], []):
        token = jwt.encode({**claims, "roles":supplied},world.gateway_key,algorithm="EdDSA")
        assert exchange(world, token, "notes").status_code == 401
    token = jwt.encode({**claims,"roles":["events","member","core-extension"]},world.gateway_key,algorithm="EdDSA")
    assert signer.read(exchange(world,token,"notes").json()["token"])["roles"] == ["member"]


@pytest.mark.parametrize("change", ["consumer", "provider", "membership", "role", "disable", "version", "edge"])
def test_delegation_requires_both_current_periods_and_the_current_actor(change):
    from tests import optional_fixture as f

    w = f.pair()
    original = f.issued(w)
    response = f.exchange(w, original)
    assert response.is_success, response.text
    delegated = response.json()["token"]
    assert f.replay(w, delegated).is_success
    assert f.exchange(w, delegated, plugin="board", scope="/p/board/api/atlas/items").status_code == 401
    first, second = signer_of(w).read(original), signer_of(w).read(delegated)
    assert first and second and second["exp"] <= first["exp"] and second["sub"] == first["sub"]
    for params in (
        dict(method="POST"),
        dict(scope="/p/catalog/api/atlas/items?id=8"),
        dict(plugin="board"),
        dict(organization="other"),
        dict(release=str(uuid4())),
    ):
        assert f.replay(w, delegated, **params).status_code in (401, 403, 404)
    peer = f.selected(w, "catalog")
    user = w.storage.tables['"user"'][0]
    if change in ("consumer", "provider", "membership"):
        f.advance({"consumer": f.selected(w, "board"), "provider": peer, "membership": user}[change])
    elif change == "role":
        user["is_admin"] = False
    elif change == "disable":
        peer["state"] = "disabled"
    elif change == "version":
        w.plugins._version_of(peer["plugin_version_id"])["version"] = "2.0"
    else:
        w.plugins.tables["plugin_optional_dependencies"].clear()
    assert f.exchange(w, original).status_code in (401, 404)
    assert f.replay(w, delegated).status_code in (401, 404)


def test_no_direct_edge_or_stopped_provider_and_no_scope_downgrade():
    from tests import optional_fixture as f

    w = f.pair()
    original = f.issued(w)
    assert f.exchange(w, original, scope="/p/catalog/api/other/items").status_code in (401, 404)
    assert f.exchange(w, original, method="POST", write=True).status_code == 403
    assert f.exchange(w, original, method="POST", write=False).status_code in (403, 422)
    assert f.exchange(w, original, scope="").status_code in (401, 404, 422)
    w.plugins.tables["plugin_process"].clear()
    r = f.exchange(w, original)
    assert r.status_code == 502 and r.json() == {"error": "not_running"}


def test_a_live_write_is_rechecked_at_the_backend_after_follow_begins():
    from maxitor.core.presence.following import Following

    from tests import optional_fixture as f
    from tests.test_presence import join

    w = f.pair()
    tab = join(w, "atlas")
    source = f.issued(w, tab=tab, tab_revision=0)
    token = f.exchange(w, source, method="POST", write=True).json()["token"]
    assert f.replay(w, token, method="POST").is_success
    org = f.selected(w, "catalog")["organization_id"]
    forest = w.presence.forests.setdefault(org, Following())
    forest.follow(signer_of(w).read(source)["sub"], "leader", tab)
    w.presence.write_versions[tab] = 1
    assert f.replay(w, token, method="POST").status_code == 403
    assert f.exchange(w, source, method="POST", write=True).status_code == 403
    forest.unlink(signer_of(w).read(source)["sub"])
    assert f.replay(w, token, method="POST").status_code == 403
    assert f.exchange(w, f.issued(w, tab=tab, tab_revision=1), method="POST", write=True).is_success


def test_removal_binding_changes_only_with_authority_or_reviewed_consequences():
    from dataclasses import replace

    from maxitor.core.plugins.plugin_tokens import RemovalReviewFacts

    signer = tokens()
    facts = RemovalReviewFacts(
        account="actor", session="login", tab="binding", revision=3, membership="user/2026",
        organization="org", installation="copy", passport="org.example", name="example",
        release="build", state="disabled", selection="authority", scope=(("build", "digest", "layout", True),),
        consequences="lost optional calls", references=("reference proof",), deliveries=(("target", "positions 4,6", 2, 1),),
    )
    sealed = signer.removal_proof("fresh", facts)
    assert len(sealed) == 64 and signer.removal_proof("another", facts) != sealed
    for field, change in {
        "account": "other", "session": "expired", "tab": "tab2", "revision": 4,
        "membership": "user/2027", "organization": "elsewhere", "installation": "reinstalled",
        "passport": "other.example", "name": "other", "release": "next", "state": "enabled",
        "selection": "new-period", "scope": (("build", "digest", "other layout", True),),
        "consequences": "new optional call", "references": ("other proof",),
        "deliveries": (("target", "positions 5,6", 2, 1),),
    }.items():
        current = signer.removal_proof("fresh", replace(facts, **{field: change}))
        assert not signer.matches_removal_proof(current, sealed), field
    assert signer.matches_removal_proof(sealed, sealed)
    assert not signer.matches_removal_proof(sealed, "")
    assert not signer.matches_removal_proof(sealed, "invalid–proof")
    assert signer.removal_proof("fresh", replace(facts)) == sealed


def test_removal_facts_ignore_unrelated_queue_boundaries(monkeypatch):
    from datetime import timedelta

    from maxitor.core.extension_api.delivery import PendingResult
    from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeResult
    from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController
    from maxitor.core.plugins.verified_removal_release import VerifiedRemovalRelease

    from tests.test_event_preview import event_pair
    from tests.test_plugin_removal_admission import PREVIEW, live_tab, request

    w = event_pair()
    facts = []
    seal = PluginTokensController.removal_proof
    boundary, digest = 45, "c" * 64
    original = w.plugins.active_period

    async def later_period(organization, installation):
        event = await original(organization, installation)
        return event.model_copy(update={"since": event.since + timedelta(seconds=1)})

    async def storage(controller, params):
        return InspectRemovalScopeResult(
            operation_id=params.operation_id, verified=True, worker_ready=True,
            releases=(VerifiedRemovalRelease(
                release=params.release, wheel_digest="a" * 64, layout_digest="b" * 64, managed=True,
            ),),
        )

    async def pending(params):
        return PendingResult(
            blocked={"ItemAddedEvent": 1}, by_writer={"org.catalog": 1}, boundary=boundary, digest=digest,
        )

    def capture(controller, identity, evidence):
        facts.append(evidence)
        return seal(controller, identity, evidence)

    monkeypatch.setattr(RemovalInspectionController, "inspect", storage)
    monkeypatch.setattr(PluginTokensController, "removal_proof", capture)
    monkeypatch.setattr(w.intake, "pending", pending)
    with live_tab(w) as headers:
        for i in range(4):
            if i == 1:
                boundary += 1
            elif i == 2:
                digest = "d" * 64
            elif i == 3:
                monkeypatch.setattr(w.plugins, "active_period", later_period)
            response = w.client.post(PREVIEW, headers=headers, json=request(w, "board"))
            assert response.is_success and response.json()["review"]
    assert facts[0] == facts[1] and facts[1] != facts[2]
    assert facts[2].deliveries == facts[3].deliveries and facts[2].consequences != facts[3].consequences
