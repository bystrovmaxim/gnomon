"""Only a verified service can submit organization facts to the selected extension."""

import json
from hashlib import sha256
from importlib.metadata import version
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from maxitor.core.datamodel.plugins.plugin_event_type import PluginEventTypeCoreEntity
from maxitor.core.entities import OrganizationCoreEntity
from maxitor.core.extension_api.events import IntakeResult
from maxitor.core.extensions.event_intake import EventIntakeController
from maxitor.core.plugins.entities import OrganizationPluginCoreEntity, PluginCoreEntity, PluginVersionCoreEntity
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.server import create_app
from maxitor.core.settings import CoreSettings
from maxitor_plugin_sdk.events.identity import identity

from aoa.action_machine.domain import AssociationOne, CompositeMany
from aoa.action_machine.intents.entities import entities
from tests.fake_storage import MemoryCoreStorage
from tests.plugin_fakes import MemoryPluginsStorage

TOKEN = "/api/v1/gateway/service-token"
ACCEPT = "/api/v1/events/accept"
ORG = str(uuid4())
RELEASE = str(uuid4())
SOURCE = "io.test.notes"
SERVICE = "test-service"
WEB = "fixture-web"
DIGEST = sha256(SERVICE.encode()).hexdigest()


@entities(PluginCoreEntity, PluginVersionCoreEntity, OrganizationCoreEntity, OrganizationPluginCoreEntity, PluginEventTypeCoreEntity)
class RegistryStorage(MemoryPluginsStorage):
    enabled = True
    current = DIGEST

    async def event_writer(self, key_hash, release_id=None):
        if self.current and (key_hash == self.current or release_id == RELEASE):
            plugin = PluginCoreEntity.partial(id=SOURCE, passport_id=SOURCE)
            return PluginVersionCoreEntity.partial(id=RELEASE, service_key_hash=self.current,
                                                    plugin=AssociationOne(id=SOURCE, entity=plugin))
        return None

    async def event_organization(self, organization):
        return OrganizationCoreEntity.partial(id=ORG) if organization == ORG else None

    async def enabled_event_writer(self, organization, release):
        return OrganizationPluginCoreEntity.partial(id=ORG) if self.enabled else None

    async def event_declaration(self, release, event, channel, level):
        if event not in ("NoteEvent", "PublicEvent"):
            return None
        return PluginEventTypeCoreEntity.partial(
            offers=CompositeMany(ids=(uuid4(),) if event == "PublicEvent" else ()),
            payload_schema=json.dumps({"type": "object", "required": ["value"], "additionalProperties": False,
                                       "properties": {"value": {"type": "string"}}}),
        )


def request_row():
    key, stamp = identity()
    return {"id": key, "organization_id": ORG, "event": "NoteEvent", "written_at": stamp,
            "channel": "business", "level": "info", "metadata_only": True}


def credentials(client, key=SERVICE):
    response = client.post(TOKEN, json={"aud": "maxitor", "service_key": key})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}


@pytest.fixture
def host():
    core = MemoryCoreStorage()
    plugins = RegistryStorage(core)
    tokens = PluginTokensController(Ed25519PrivateKey.generate())
    intake = EventIntakeController({"web": sha256(WEB.encode()).hexdigest()})
    app = create_app(CoreSettings(session_secret="test"), resources={
        "core": core, "plugins": plugins, "plugin_registry": plugins, "plugin_tokens": tokens, "event_intake": intake,
    })
    with TestClient(app) as client:
        yield client, plugins, intake


def test_only_authenticated_services_of_the_active_release_reach_the_queue(host):
    client, registry, intake = host
    saved = []

    async def save(request):
        saved.append(request)
        return IntakeResult(id=request.id, reason=request.reason)

    row = request_row()
    payload = {"records": [row]}
    assert client.post(ACCEPT, json=payload).status_code in (401, 403, 404, 503)
    assert client.post(TOKEN, json={"aud": "maxitor", "service_key": SERVICE}).status_code != 200
    with intake.connected(save):
        assert client.post(ACCEPT, json=payload).status_code in (401, 403)
        assert client.post(TOKEN, json={"aud": "maxitor", "service_key": "wrong"}).status_code == 401
        assert client.post(TOKEN, json={"aud": "maxitor", "organization": "atlas", "service_key": SERVICE}).status_code == 422
        headers = credentials(client)
        assert client.post(ACCEPT, headers=headers, json={**payload, "writer": "core"}).status_code == 422
        response = client.post(ACCEPT, headers=headers, json=payload)
        assert response.json() == {"results": [{"id": row["id"], "status": "accepted"}]}
        assert saved[0].writer == SOURCE and saved[0].release == RELEASE
        registry.current = None
        assert client.post(ACCEPT, headers=headers, json=payload).status_code == 401
    assert client.post(ACCEPT, headers=headers, json=payload).status_code != 200
    assert len(saved) == 1


def test_scope_pair_and_redaction_are_checked_again_at_intake(host):
    client, registry, intake = host
    queue = []

    async def save(request):
        queue.append(request)
        return IntakeResult(id=request.id, reason=request.reason)

    with intake.connected(save):
        headers = credentials(client)
        public = {**request_row(), "event": "PublicEvent"}
        valid = {**request_row(), "event": "PublicEvent", "fields": {"value": "a@example.org"}}
        del valid["metadata_only"]
        rows = [request_row(), {**request_row(), "organization_id": str(uuid4())},
                {**request_row(), "writer": "core"}, public, {**request_row(), "event": "UnknownEvent"}, valid]
        response = client.post(ACCEPT, headers=headers, json={"records": rows})
        results = response.json()["results"]
        assert [row.get("reason") for row in results] == [
            None, "unknown_organization", "invalid_record", "invalid_payload", "undeclared_event", None,
        ]
        assert all(row.record is None for row in queue[1:-1])
        assert "a@example.org" not in str(queue[-1])
        registry.enabled = False
        response = client.post(ACCEPT, headers=headers, json={"records": [request_row()]})
        assert response.json()["results"][0]["reason"] == "writer_disabled"


def test_core_credential_uses_the_core_catalog_and_commit_failure_is_retryable(host):
    client, _, intake = host
    submitted = []

    async def unavailable(request):
        submitted.append(request)
        raise OSError("private storage path")

    with intake.connected(unavailable):
        row = {**request_row(), "event": "InvitationAcceptedEvent"}
        del row["metadata_only"]
        row["fields"] = {"organization_id": ORG, "invitation_id": str(uuid4()), "user_id": str(uuid4()),
                         "account_id": str(uuid4()), "is_admin": False}
        response = client.post(ACCEPT, headers=credentials(client, WEB), json={"records": [row]})
        assert response.status_code == 503 and "private" not in response.text
        assert submitted[0].writer == "core" and submitted[0].release == version("maxitor")
        assert submitted[0].reason is None


def test_batch_limit_and_bad_identity_cannot_partially_persist(host):
    client, _, intake = host
    saved = []

    async def save(request):
        saved.append(request)
        return IntakeResult(id=request.id, reason=request.reason)

    with intake.connected(save):
        headers = credentials(client)
        rows = [request_row() for _ in range(101)]
        assert client.post(ACCEPT, headers=headers, json={"records": rows}).status_code == 429
        rows[1]["id"] = "bad"
        assert client.post(ACCEPT, headers=headers, json={"records": rows[:3]}).status_code == 400
        assert not saved


def test_wrong_binding_reply_cannot_confirm_a_different_event(host):
    client, _, intake = host

    async def mismatched(request):
        return IntakeResult(id=identity()[0], reason=None)

    with intake.connected(mismatched):
        reply = client.post(ACCEPT, headers=credentials(client), json={"records": [request_row()]})
        assert reply.status_code == 503


def test_service_credentials_do_not_grant_event_authority_or_select_periods(host):
    client, _, intake = host
    calls = []

    async def save(request):
        calls.append(request)
        return IntakeResult(id=request.id, reason=request.reason)

    with intake.connected(save):
        for claim in ({"roles": ["EventAuthorityRole"]}, {"period_id": str(uuid4())}, {"writer": "core"}):
            response = client.post(TOKEN, json={"aud": "maxitor", "service_key": SERVICE, **claim})
            assert response.status_code == 422
        headers = credentials(client)
        for name in ("optional_period_id", "coverage", "ordinals"):
            result = client.post(ACCEPT, headers=headers, json={"records": [request_row()], name: [1]})
            assert result.status_code == 422
    assert not calls


def test_verified_offer_and_lifecycle_guard_span_the_private_commit(host, monkeypatch):
    from contextlib import asynccontextmanager

    from maxitor.core.extension_api import Socket
    from maxitor.core.extension_api.events import EnabledResult, VersionResult
    from maxitor.core.extensions.event_read_scope import current

    client, registry, intake = host
    phases = []
    seen = []

    @asynccontextmanager
    async def period(self, organization):
        assert self is registry and organization == ORG
        phases.append("locked")
        yield
        assert current.get() is None
        phases.append("released")

    async def enabled(request):
        scope = current.get()
        assert scope.active and scope.organization == request.organization
        assert (scope.writer, scope.release, scope.offer) == (SOURCE, RELEASE, ("NoteEvent", "business", "info"))
        phases.append("participants")
        seen.append(scope)
        return EnabledResult(organization=request.organization, address="atlas", source=None, candidates=(), journal=None)

    async def version_read(request):
        assert current.get() is seen[0]
        phases.append("declaration")
        return VersionResult(owner=request.owner, release=request.release, rules=(), payload="{}", offered=False, capture=True)

    async def accept(request):
        assert current.get() is seen[0] and seen[0].active
        assert request.routing.enabled.candidates == ()
        phases.append("committed")
        return IntakeResult(id=request.id, reason=None)

    monkeypatch.setattr(RegistryStorage, "event_period", period, raising=False)
    socket = Socket(read_version=version_read, enabled_plugins=enabled, version_events=version_read)
    with intake.connected(accept, reads=socket):
        row = request_row()
        response = client.post(ACCEPT, headers=credentials(client), json={"records": [row]})
        assert response.json() == {"results": [{"id": row["id"], "status": "accepted"}]}
    assert phases == ["locked", "participants", "declaration", "committed", "released"]
    assert not seen[0].active
