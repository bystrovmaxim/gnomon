import httpx
import pytest
from maxitor_plugin_sdk.availability import AvailabilityError, GatewayClient


@pytest.mark.asyncio
async def test_discovery_uses_only_the_request_bearer_and_never_treats_transport_failure_as_absence(monkeypatch):
    monkeypatch.setenv("MAXITOR_GATEWAY_URL", "https://gateway.test")

    def reply(request):
        assert str(request.url) == "https://gateway.test/api/v1/gateway/availability"
        assert request.headers["authorization"] == "Bearer own" and "cookie" not in request.headers
        import json

        assert json.loads(request.content) == {"organization": "atlas", "provider_id": "org.catalog"}
        return httpx.Response(status, json=payload)

    client = GatewayClient("atlas", "own", transport=httpx.MockTransport(reply))
    status, payload = 200, {"available": True, "attachments": {"item": False}}
    result = await client.availability("org.catalog")
    assert result.available and result.attachments == {"item": False}
    for code, body, retry in ((404, {}, False), (502, {}, True), (200, {"available": 1, "attachments": {}}, True)):
        status, payload = code, body
        with pytest.raises(AvailabilityError) as exc:
            await client.availability("org.catalog")
        assert exc.value.retryable == retry
