"""A writable administrator tab and the inspector shared by the removal HTTP tests."""

from contextlib import contextmanager

import pytest
from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeResult
from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController
from maxitor.core.plugins.verified_removal_release import VerifiedRemovalRelease

from tests import optional_fixture as f
from tests.test_presence import ORIGIN, attach, join, view

CONFIRM = "/test/consume-review"
PREVIEW = "/api/v1/plugins/preview"


def request(w, name="catalog", **changes):
    return {
        "code": "atlas", "passport_id": "org." + name, "installation_id": f.selected(w, name)["id"],
        "operation": "remove", **changes,
    }


@contextmanager
def live_tab(w):
    with w.client:
        binding = join(w, "atlas")
        with w.client.websocket_connect("/api/v1/organizations/atlas/presence", headers=ORIGIN) as socket:
            attach(socket, binding)
            assert view(socket, "/core/settings/plugins")["people"]
            yield {"x-maxitor-tab": binding, "x-maxitor-tab-revision": "0"}


@pytest.fixture
def inspected(monkeypatch):
    visits = []

    async def inspect(_controller, params):
        visits.append(params)
        return InspectRemovalScopeResult(
            operation_id=params.operation_id, verified=True, worker_ready=True,
            releases=(VerifiedRemovalRelease(
                release=params.release, wheel_digest="a" * 64, layout_digest="b" * 64, managed=True,
            ),),
        )

    monkeypatch.setattr(RemovalInspectionController, "inspect", inspect)
    return visits


def confirmation(w, headers, name="catalog"):
    body = request(w, name)
    reply = w.client.post(PREVIEW, headers=headers, json=body)
    assert reply.is_success and reply.json()["review"], reply.text
    del body["operation"]
    return dict(body, name=name, review=reply.json()["review"])
