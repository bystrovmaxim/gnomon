"""Test-only transport for the selected worker and separately installed format 6 observer."""

import hashlib
import json
import os
import sys
from contextlib import AsyncExitStack, asynccontextmanager, nullcontext
from pathlib import Path
from unittest.mock import AsyncMock, patch

GENERATION = "a" * 32


@asynccontextmanager
async def worker_service(db, worker_key, *, credentials=None, resources=None):
    """Keep production credential checks and pin recovery to the stand's explicit barriers."""
    from events_host import service
    from maxitor.core import server
    from maxitor.core.extension_api.delivery import TargetResult

    active = resources if resources is not None else {}
    verifiers = {**(credentials or {}), "worker": hashlib.sha256(worker_key.encode()).hexdigest()}
    async with AsyncExitStack() as stack:
        # Only this isolated host controls exactly when to finish interrupted revocations.
        with (
            patch.object(server, "_reconcile_losses", AsyncMock(return_value=False)),
            patch.object(server, "_recovery_task", return_value=nullcontext()),
        ):
            client = await stack.enter_async_context(
                service(db, credentials=verifiers, service_key=worker_key, resources=active)
            )
        active["app"] = client._http._transport.app

        async def resolve(target):
            response = await client.delivery(GENERATION, target.model_dump(mode="json"))
            response.raise_for_status()
            return TargetResult.model_validate(response.json())

        yield resolve


def observe(data):
    """Use the real wheel and original signed request, substituting only public key discovery."""
    import httpx
    import jwt
    from fastapi.testclient import TestClient
    from plugin_issuer import KEYS

    site = Path("optional", data["variant"], "unpacked").resolve()
    assert (site / "optional_observer/app.py").is_file()
    sys.path.insert(0, str(site))
    os.environ.update(MAXITOR_PLUGIN_RELEASE=data["release"], MAXITOR_EVENTS_GENERATION=GENERATION)
    from optional_observer.app import create_app

    async def keys(_client, url, **_options):
        assert url == KEYS
        return httpx.Response(200, json=data["jwks"])

    with (
        patch.object(jwt.PyJWKClient, "fetch_data", lambda _: data["jwks"]),
        patch.object(httpx.AsyncClient, "get", keys),
        TestClient(create_app(data["dsn"], KEYS)) as client,
    ):
        reply = client.request(
            data["method"],
            data["path"],
            headers={"authorization": data["authorization"], "content-type": "application/json"},
            content=data.get("content"),
        )
        return {"status": reply.status_code, "result": reply.json() if reply.is_success else {}}


if __name__ == "__main__":
    print(json.dumps(observe(json.loads(sys.stdin.readline()))))
