"""A blocked edit is inspected through the selected owner and each verified source, never from the refusal."""

import base64
import json
from uuid import UUID, uuid4

import pytest
from maxitor.core.plugins.gateways.reference_read_gateway import ReferenceReadGateway

from tests.optional_fixture import advance, selected
from tests.test_reference_preview import _references


@pytest.mark.parametrize("fault", [None, "hidden", "owner", "offline", "wrong_lifetime", "unknown", "foreign", "revoked", "moved"])
def test_inspection_scopes_filters_and_checks_the_current_reader(monkeypatch, fault):
    site = _references(True)
    owner = selected(site, "catalog")
    consumer = selected(site, "board")
    lifetime = uuid4()
    tenant = uuid4() if fault == "foreign" else UUID(owner["organization_id"])
    locator = base64.urlsafe_b64encode(tenant.bytes + UUID(owner["id"]).bytes + lifetime.bytes).decode()
    candidate = dict(consumer_organization_plugin_id=consumer["id"], generation=str(uuid4()), relation="attachment",
                     slot_id=str(uuid4()), slot_key="brief", source=dict(type="card", key="42", lifetime=str(uuid4())))
    calls = []
    locked = False

    async def enter():
        nonlocal locked
        locked = True

    async def leave():
        nonlocal locked
        locked = False

    monkeypatch.setattr(site.plugins, "begin", enter)
    monkeypatch.setattr(site.plugins, "commit", leave)

    async def query(self, address, path, token, body):
        assert address.startswith("http://127.0.0.1:") and token
        calls.append(path)
        assert not locked
        if path.endswith("/candidates"):
            if fault == "owner":
                return None
            assert json.loads(body) == {"target_locator": locator}
            return json.dumps(dict(
                target=dict(type="item", key="7", lifetime=str(uuid4() if fault == "wrong_lifetime" else lifetime)),
                candidates=[candidate, dict(candidate, consumer_organization_plugin_id=str(uuid4()), generation=str(uuid4()))],
            )).encode()
        assert path.endswith("/sources")
        assert json.loads(body)["candidates"] == [candidate]
        if fault == "offline":
            return None
        if fault == "revoked":
            next(row for row in site.storage.tables['"user"'] if row["organization_id"] == str(tenant))["status"] = "removed"
        if fault == "moved":
            advance(consumer)
        visible = [] if fault == "hidden" else [
            dict(generation=str(uuid4()) if fault == "unknown" else candidate["generation"], title="Task 42")
        ]
        return json.dumps(dict(visible=visible)).encode()

    monkeypatch.setattr(ReferenceReadGateway, "query", query)
    response = site.client.get("/api/v1/plugins/references/blockers", params={"target_locator": locator})
    if fault in ("wrong_lifetime", "foreign", "revoked", "moved", "owner"):
        assert response.status_code == 404, response.text
    else:
        assert response.status_code == 200, response.text
        result = response.json()
        assert set(result) == {"visible"}
        if fault:
            assert result["visible"] == []
        else:
            assert len(result["visible"]) == 1 and result["visible"][0]["title"] == "Task 42"
            assert set(result["visible"][0]) == {"plugin", "title"}
    if fault == "foreign":
        assert not calls
    elif fault not in ("owner", "wrong_lifetime"):
        assert len(calls) == 2 and "/catalog/api/atlas/" in calls[0] and "/board/api/atlas/" in calls[1]
    assert candidate["slot_id"] not in response.text and str(lifetime) not in response.text
