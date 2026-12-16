"""Only a short-lived service credential with the exact core audience enters the intake."""

from typing import Any

from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.roles import EventWriterRole

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.runtime.base_coordinator import BaseCoordinator


class EventWriter(UserInfo):
    release: str
    process: str
    credential_tag: str


class EventWriterAuthCoordinator(BaseCoordinator):
    def __init__(self, tokens: PluginTokensController) -> None:
        self._tokens = tokens

    async def process(self, request_data: Any) -> Context | None:
        scheme, _, value = request_data.headers.get("authorization", "").partition(" ")
        claims = self._tokens.read_writer(value) if scheme.lower() == "bearer" and value else None
        if claims is None:
            return None
        return Context(user=EventWriter(
            user_id=claims["sub"], session_id=claims["sid"], roles=(EventWriterRole,),
            release=claims["release"], process=claims["process"], credential_tag=claims["credential_tag"],
        ))
