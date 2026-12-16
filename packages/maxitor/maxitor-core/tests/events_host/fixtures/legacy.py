"""Run the unmodified baseline release in a process with only the older plugin SDK."""

import json
import sys
from importlib.metadata import version

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from maxitor_notes.app import create_app

data = json.loads(sys.stdin.readline())
assert version("maxitor-plugin-sdk") == "1.11.0"
assert version("maxitor-plugin-template") == "0.18.0"
keys = "http://127.0.0.1:3000/api/v1/jwks"


async def check(_client, url, json, **kwargs):
    assert url.endswith("/presence/plugin-write")
    assert "Bearer " + json["token"] == data["headers"]["authorization"]
    return httpx.Response(200, json={})


with pytest.MonkeyPatch.context() as patch:
    patch.setattr(jwt.PyJWKClient, "fetch_data", lambda _: data["jwks"])
    patch.setattr(httpx.AsyncClient, "post", check)
    with TestClient(create_app(data["dsn"], keys)) as client:
        client.headers.update(data["headers"])
        path = "/p/notes/api/atlas/items"
        made = client.post(path, json={"title": "Payments"})
        assert made.status_code == 200
        item = made.json()
        rename = client.patch(
            path, json={"title": "Billing", "item_id": item["item_id"], "base_moment": item["changed_at"]}
        )
        assert rename.status_code == 200 and rename.json()["changed_at"] != item["changed_at"]
        print(json.dumps(dict(sdk=version("maxitor-plugin-sdk"), item=item["item_id"])))
