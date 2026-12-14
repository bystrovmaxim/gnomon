"""A plugin requests today's decision for the verified bearer at each protected action."""

import httpx
import pytest
from maxitor_plugin_sdk.follow_guard import FollowGuard


@pytest.mark.asyncio
async def test_guard_preserves_user_and_audience_and_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = []
    answers = [
        (200, {}),
        (403, {"error": "following_read_only"}),
        (403, []),
        (200, {"error": "following_read_only"}),
        (503, {}),
    ]

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, json):
            attempts.append((url, json))
            if not answers:
                raise httpx.ConnectError("offline")
            status, body = answers.pop(0)
            return httpx.Response(status, json=body)

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    guard = FollowGuard("https://core.test/api/v1/jwks", "io.x.notes")
    assert [await guard.refusal("opaque", "acme") for _ in range(6)] == [
        None,
        "following_read_only",
        "tab_write_refused",
        "tab_write_refused",
        "tab_write_refused",
        "tab_write_refused",
    ]
    assert all(
        call
        == (
            "https://core.test/api/v1/presence/plugin-write",
            {"token": "opaque", "organization": "acme", "audience": "io.x.notes"},
        )
        for call in attempts
    )
