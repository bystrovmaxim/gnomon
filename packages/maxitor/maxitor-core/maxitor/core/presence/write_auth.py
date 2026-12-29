"""Admission for core organization mutations originating in a browser tab."""

from typing import Any, cast

from maxitor.core.auth_coordinator import CoreAuthCoordinator
from maxitor.core.errors import NotAllowedError, OrganizationNotFoundError
from maxitor.core.presence.registry import PresenceRegistryController
from maxitor.core.storage.core_storage import CORE_CONNECTION_KEY, CoreStorage

from aoa.action_machine.context.context import Context
from aoa.action_machine.resources.connection_scope import connection_scope
from aoa.action_machine.resources.per_call_connection import ConnectionValue


class WriteAuthCoordinator(CoreAuthCoordinator):
    def __init__(self, secret: str, registry: PresenceRegistryController, storage: ConnectionValue) -> None:
        super().__init__(secret)
        self._presence = registry
        self._storage = storage

    async def process(self, request_data: Any) -> Context:
        context = await super().process(request_data)
        if not context.user.user_id:
            return context
        code = (await request_data.json()).get("code", "")
        async with connection_scope({CORE_CONNECTION_KEY: self._storage}) as opened:
            assert opened is not None
            member = await cast(CoreStorage, opened[CORE_CONNECTION_KEY]).organization_for(
                code, str(context.user.user_id)
            )
        if member is None:
            raise OrganizationNotFoundError("not_found")
        headers = request_data.headers
        revision = headers.get("x-maxitor-tab-revision", "")
        if not revision.isascii() or not revision.isdigit() or len(revision) > 18:
            raise NotAllowedError("tab_binding_required")
        self._presence.require_write(
            member["id"],
            str(context.user.user_id),
            str(context.user.session_id),
            headers.get("x-maxitor-tab", ""),
            int(revision),
        )
        verified = context.user.model_copy(update={"review_revision": int(revision)})
        return context.model_copy(update={"user": verified})
