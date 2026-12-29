"""Only replace the core transport. Use real issuer signatures and independent subscriber checks."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID, PATH
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from plugin_database import ATLAS, ENABLED_SINCE, INSTALLATION, RELEASE, sql

KEYS = "http://127.0.0.1:3000/api/v1/jwks"
NOTES = "io.github.bystrovmaxim.notes"
INVITE = "/events/invitation-accepted"


class Issuer:
    def __init__(self):
        self.tokens = PluginTokensController(Ed25519PrivateKey.generate())
        self.release = str(RELEASE)
        self.generation = "a" * 32
        self.grant = uuid4()
        self.installation = str(INSTALLATION)
        self.enabled_since = ENABLED_SINCE
        self.account = str(uuid4())
        self.organization = ATLAS
        self.active = True
        self.checks = []
        self.gaps = []

    def authority(self, org):
        return InstallationAuthority(
            organization_id=UUID(org), installation_id=UUID(self.installation), release=UUID(self.release), enabled_since=self.enabled_since,
        )

    def worker(self, recipient=JOURNAL_ID, code="atlas", org=None):
        org = org or self.organization
        journal = recipient == JOURNAL_ID
        token = self.tokens.issue_delivery(
            recipient=recipient,
            release=self.release,
            organization=UUID(org),
            code=code,
            generation=self.generation,
            receiver=PATH if journal else INVITE,
            grant=self.grant if journal else None, authority=self.authority(org),
        )
        return {"authorization": "Bearer " + token}

    def reader(self, recipient=JOURNAL_ID, roles=None, code="atlas", org=None):
        org = org or self.organization
        proof = {
            "grant": str(self.grant),
            "organization": org,
            "release": self.release,
            "installation": self.installation,
        }
        token = self.tokens.issue(
            recipient,
            self.account,
            str(uuid4()),
            code,
            roles or ["member", "administrator"],
            datetime.now(UTC),
            tab="tab-1",
            tab_revision=1,
            journal=proof if recipient == JOURNAL_ID else None, authority=self.authority(org),
        )
        return {"authorization": "Bearer " + token}


@pytest.fixture
def issuer(monkeypatch):
    return private_issuer(monkeypatch)


def private_issuer(monkeypatch, *, dsn=None):
    server = Issuer()
    if dsn:
        # A child process uses the selection created by the parent fixture.
        installation, release, server.enabled_since = sql(
            dsn, "SELECT ROW(installation_id,release_id,enabled_since) FROM active_writers WHERE organization_id=$1",
            UUID(ATLAS),
        )
        server.installation, server.release = str(installation), str(release)
    monkeypatch.setenv("MAXITOR_PLUGIN_RELEASE", server.release)
    monkeypatch.setenv("MAXITOR_EVENTS_GENERATION", server.generation)
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _: server.tokens.jwks())

    async def get(_client, url, **kw):
        assert url == KEYS
        return httpx.Response(200, json=server.tokens.jwks())

    async def post(_client, url, json, **kw):
        server.checks.append(url)
        if url.endswith("/presence/plugin-write"):
            verified = server.tokens.read(json["token"])
            assert verified["tab"] == "tab-1" and verified["tab_revision"] == 1
            return httpx.Response(200, json={})
        assert url.endswith("/plugins/events/journal/check")
        claims = server.tokens.read(json["proof"])
        if not claims or claims["org"] != json["code"] or not server.active:
            return httpx.Response(404)
        proof = claims.get("journal", claims)
        if proof.get("grant") != str(server.grant) or proof["release"] != server.release:
            return httpx.Response(404)
        return httpx.Response(
            200,
            json={
                "organization": proof.get("organization", claims.get("organization_id")),
                "generation": str(server.grant),
                "installation": server.installation,
                "gaps": server.gaps,
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    return server
