# packages/maxitor/maxitor-core/maxitor/core/plugins/actions/service_token_action.py
"""
Issue a short-lived service token for one organization or the events intake.

::

    POST /api/v1/gateway/service-token   {service_key, organization}
        the key of the version enabled in the organization ──► a token for the plugin: sub plugin:<id>, roles [service]
    POST /api/v1/gateway/service-token   {service_key, aud: "maxitor"}
        one writer registered with the active intake         ──► an event submission token

The key is written on deployment into the version's environment file only; the core keeps its SHA-256.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from importlib.metadata import version
from typing import Literal, Self, cast

from maxitor.core.errors import OrganizationNotFoundError, SignInRefusedError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.pass_request_action import ORGANIZATION_CODE
from maxitor.core.plugins.actions.read_plugin_access_action import AccessParams, ReadPluginAccessAction
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from pydantic import Field, SecretStr, model_validator

from aoa.action_machine.auth import GuestRole
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class ServiceParams(BaseParams):
    """The plugin's key and the organization it works for."""

    service_key: SecretStr = Field(min_length=1, max_length=200, description="The version's service key")
    organization: str | None = Field(default=None, pattern=ORGANIZATION_CODE, description="Organization address")
    aud: Literal["maxitor"] | None = Field(default=None, description="Core event service audience")

    @model_validator(mode="after")
    def one_audience(self) -> Self:
        if (self.organization is None) == (self.aud is None):
            raise ValueError("choose one service audience")
        return self


class ServiceResult(BaseResult):
    """The plugin's own token."""

    token: str = Field(description="A token for the plugin itself with the role service")


@meta(description="Give a plugin a token for itself by its service key", domain=PluginsDomain)
@check_roles(GuestRole)
@connection(EventIntakeController, key=INTAKE, description="Selected events service")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="The core's signing key")
@depends(ReadPluginAccessAction, mode=UseCase.extend, description="Check the exact keyed release")
@connection(PluginRegistryStorage, key=REGISTRY, description="Live authority for service credentials")
class ServiceTokenAction(BaseAction[ServiceParams, ServiceResult]):
    """
    AI-CORE-BEGIN
    ROLE: Let a plugin act with no person.
    CONTRACT: Verify one audience and one service identity before signing.
    INVARIANTS: The key is compared by its hash and never stored or shown.
    AI-CORE-END
    """

    @result_instance("writer", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("release", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("process", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve one enabled organization service or one registered event writer")
    async def identify_aspect(
        self, params: ServiceParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, str]:
        _ = state, box
        key_hash = hashlib.sha256(params.service_key.get_secret_value().encode("utf-8")).hexdigest()
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        if params.organization is not None:
            target = await store.service_target(key_hash, params.organization)
            if target is None:
                raise SignInRefusedError("unauthorized")
            return {"writer": target.passport_id, "release": "", "process": "plugin"}
        intake = cast(EventIntakeController, connections[INTAKE])
        process = intake.process(key_hash)
        writer = await store.event_writer(key_hash)
        if process and not writer:
            if process != "web":
                verifier = await store.event_process_key(process)
                if not verifier or verifier.revoked_at is not None or verifier.key_hash != key_hash:
                    raise SignInRefusedError("unauthorized")
            return {"writer": "core", "release": version("maxitor"), "process": process}
        if not writer or process or writer.plugin.entity is None or writer.plugin.entity.passport_id == "core":
            raise SignInRefusedError("unauthorized")
        return {"writer": writer.plugin.entity.passport_id, "release": writer.id, "process": "plugin"}

    @summary_aspect("Sign a token restricted to the requested audience")
    async def service_summary(
        self, params: ServiceParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ServiceResult:
        _ = box
        tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        writer = cast(str, state["writer"])
        if params.organization is None:
            digest = hashlib.sha256(params.service_key.get_secret_value().encode("utf-8")).hexdigest()
            tag = hashlib.sha256(digest.encode()).hexdigest()
            release, process = cast(str, state["release"]), cast(str, state["process"])
            return ServiceResult(token=tokens.issue_writer(writer, release, process, tag))
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        digest = hashlib.sha256(params.service_key.get_secret_value().encode("utf-8")).hexdigest()
        try:
            async with store.read_period(params.organization) as oid:
                access = await box.run(
                    ReadPluginAccessAction, AccessParams(organization=oid, account=None), {REGISTRY: store}
                )
                identity = access.by_id(writer)
                release_key = await store.keyed_release(digest)
                if not release_key or release_key.id != identity.version_id or identity.generation:
                    raise SignInRefusedError("unauthorized")
                token = tokens.issue(
                    writer,
                    f"plugin:{writer}",
                    None,
                    params.organization,
                    ["service"],
                    datetime.now(UTC),
                    authority=access.authorities[identity.installation],
                    binding=tokens.review_proof(access.identity(identity)),
                    edges=tokens.review_proof(access.direct_periods(identity)),
                )
        except OrganizationNotFoundError:
            raise SignInRefusedError("unauthorized") from None
        return ServiceResult(token=token)
