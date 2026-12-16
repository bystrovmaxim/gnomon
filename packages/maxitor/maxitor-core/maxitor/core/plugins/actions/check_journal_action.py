"""Revalidate a signed journal proof against the current grant before a protected read."""

from typing import cast
from uuid import UUID

from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.administrator import plugins
from maxitor.core.plugins.event_preview import source_coverage
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID, PATH
from pydantic import Field

from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT, Allowed, Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

type JournalScope = tuple[str, str, str, str | None, str | None]


class CheckJournalParams(BaseParams):
    proof: str = Field(min_length=1, max_length=8192, repr=False, description="Short-lived core proof for the journal")
    code: str = Field(min_length=1, max_length=200, description="Addressed organization")


class CheckJournalResult(BaseResult):
    gaps: list[str] = Field(default_factory=list, description="Active writers without event capture")
    generation: UUID = Field(description="Verified active generation")
    installation: str = Field(description="Verified installation")
    organization: UUID = Field(description="Organization of this grant")


@meta(description="Check the current authorization of one journal request", domain=PluginsDomain)
@check_roles(GuestRole)
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Current organization and verified releases")
@connection(EventIntakeController, key=INTAKE, description="Selected events extension")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Core signing identity")
class CheckJournalAction(BaseAction[CheckJournalParams, CheckJournalResult]):
    @access_decide("Accept only a signed Event Log proof for this address")
    async def signed_access_decide(
        self, params: CheckJournalParams, box: ToolsBox, connections: Connections
    ) -> Verdict:
        _ = box
        claims = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]).read(params.proof)
        if claims and claims["aud"] == JOURNAL_ID and claims["org"] == params.code:
            return Allowed()
        return FORBIDDEN_OBJECT

    @result_instance("scope", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind the worker generation or administrator to the signed journal scope")
    async def scope_aspect(
        self, params: CheckJournalParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, JournalScope]:
        _ = box, state
        intake = cast(EventIntakeController, connections[INTAKE])
        claims = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]).read(params.proof)
        if not claims or not intake.delivery_active:
            raise AccessDenied(FORBIDDEN_OBJECT)
        delivery = claims["sub"] == "core:events"
        proof = claims if delivery else claims.get("journal", {})
        org = proof.get("organization_id" if delivery else "organization")
        if not org or not proof.get("grant") or not proof.get("release"):
            raise AccessDenied(FORBIDDEN_OBJECT)
        if delivery:
            intake.verify_generation(claims["generation"])
            if claims["roles"] != ["events"] or claims.get("receiver") != PATH:
                raise AccessDenied(FORBIDDEN_OBJECT)
        elif "administrator" not in claims["roles"]:
            raise AccessDenied(FORBIDDEN_OBJECT)
        return {
            "scope": (
                org,
                proof["grant"],
                proof["release"],
                None if delivery else claims["sub"],
                proof.get("installation"),
            )
        }

    @summary_aspect("Recheck current approval and membership before disclosing capture gaps")
    async def check_summary(
        self, params: CheckJournalParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> CheckJournalResult:
        _ = box
        store = plugins(connections)
        org, generation, release, account, installation = cast(JournalScope, state["scope"])
        async with store.event_period(org):
            grant = await store.journal_access(org)
            if not grant or str(grant.generation) != generation or str(grant.plugin_version.id) != release:
                raise AccessDenied(FORBIDDEN_OBJECT)
            gaps = []
            if account is not None:
                member = await store.organization_for(params.code, account)
                if (
                    not member
                    or member["id"] != org
                    or not member["is_admin"]
                    or str(grant.organization_plugin.id) != installation
                ):
                    raise AccessDenied(FORBIDDEN_OBJECT)
                gaps = [source.writer for source in await source_coverage(store, org) if not source.capture]
            return CheckJournalResult(
                generation=grant.generation,
                installation=str(grant.organization_plugin.id),
                organization=grant.organization_id,
                gaps=gaps,
            )
