"""Both the plugin menu and the presence service must verify the same Follow contract."""

import importlib
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor_plugin_sdk.installation_authority import InstallationAuthority

from tests.events_host import reference_build


@pytest.mark.parametrize("kind", reference_build.PACKAGES)
async def test_follow_is_a_member_read_and_host_authority_is_limited_to_the_contract(tmp_path, monkeypatch, kind):
    _, source = reference_build._project(tmp_path, kind, "0f0110aabb")
    monkeypatch.syspath_prepend(str(source.parent))
    fixture = importlib.import_module(source.name + ".app")
    signer = PluginTokensController(Ed25519PrivateKey.generate())
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _client: signer.jwks())
    app = fixture.create_app("postgresql://db.invalid/unused", "https://core.invalid/api/v1/jwks")
    prefix = fixture.PREFIX.format(organization="atlas")
    route = prefix + "/follow-contract"

    authority = InstallationAuthority(
        organization_id=uuid4(), installation_id=uuid4(), release=uuid4(), enabled_since=datetime.now(UTC),
    )

    def headers(*, organization="atlas", role="member", **claims):
        token = signer.issue(fixture.PASSPORT["id"], "reader", "session", organization, [role], datetime.now(UTC), **claims)
        return {"authorization": "Bearer " + token}

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://plugin") as client:
        for actor in (headers(binding="browser", authority=authority), headers()):
            response = await client.get(route, headers=actor)
            assert response.status_code == 200, response.text
            assert response.json() == {"version": 1}
        for denied in (
            {}, headers(binding="browser"), headers(organization="other"), headers(role="service"),
            headers(source="other", scope=route, authority=authority),
        ):
            assert (await client.get(route, headers=denied)).status_code in (401, 403, 404)
        assert (await client.get(prefix + "/items", headers=headers())).status_code in (401, 403, 404)
