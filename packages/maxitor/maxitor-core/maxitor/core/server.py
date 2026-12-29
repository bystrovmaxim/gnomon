# packages/maxitor/maxitor-core/maxitor/core/server.py
"""
The core's backend: every address an action, declared by the chain of ``FastApiAdapter``.

Each action gets exactly the connections it declares, per call: the storage from one pool, the gateways and the
tokens as they were built from the settings. A refusal of the core becomes its HTTP answer.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import AsyncExitStack, asynccontextmanager
from functools import partial
from importlib.metadata import version
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qsl
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from maxitor.core.actions.account import (
    AcceptPolicyAction,
    CreateAccountAction,
    CurrentUserAction,
    KeepLastPlaceAction,
    RenewSessionAction,
    SignOutAction,
)
from maxitor.core.actions.administration import ReadAdministrationAction, ReadAdministrationHistoryAction
from maxitor.core.actions.delivery_token_action import DeliveryTokenAction
from maxitor.core.actions.email_sign_in import ConfirmEmailAction, SignInWithPasswordAction, StartSignUpAction
from maxitor.core.actions.event_status_action import EventStatusAction
from maxitor.core.actions.invitation_choice import (
    AcceptInvitationAction,
    DeclineInvitationAction,
    ListAccountInvitationsAction,
)
from maxitor.core.actions.invitations import (
    ListMyInvitationsAction,
    ResendInvitationAction,
    SendInvitationAction,
    WithdrawInvitationAction,
)
from maxitor.core.actions.operator_event_status_action import OperatorEventStatusAction
from maxitor.core.actions.organization_settings import ReadOrganizationSettingsAction, SetWhoMayInviteAction
from maxitor.core.actions.organizations import (
    CheckAddressCodeAction,
    OpenOrganizationAction,
    ReadWatermarkAction,
    RegisterOrganizationAction,
)
from maxitor.core.actions.passport import CorePassportAction
from maxitor.core.actions.password_reset import RequestPasswordResetAction, ResetPasswordAction
from maxitor.core.actions.provider_sign_in import FinishSignInAction, StartSignInAction
from maxitor.core.actions.region import SignInOptionsAction
from maxitor.core.actions.report_event_health_action import ReportEventHealthAction
from maxitor.core.actions.sign_ins import LinkEmailAction, LinkSignInAction, ListSignInsAction, UnlinkSignInAction
from maxitor.core.actions.submit_events_action import SubmitEventsAction
from maxitor.core.actions.users import (
    BlockUserAction,
    ListUsersAction,
    SetAdministratorAction,
    SetJobTitleAction,
    UnblockUserAction,
)
from maxitor.core.auth_coordinator import CoreAuthCoordinator
from maxitor.core.errors import CoreRefusalError
from maxitor.core.event_writer_auth import EventWriterAuthCoordinator
from maxitor.core.extensions.activate import startup
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController, process_hashes
from maxitor.core.extensions.extension_runtime import ExtensionRuntime
from maxitor.core.extensions.prepare_events_action import PrepareEventsAction, PrepareParams
from maxitor.core.gateways.geoip import GEOIP_CONNECTION_KEY, GeoIpGateway
from maxitor.core.gateways.mail import MAIL_CONNECTION_KEY, MailGateway, OutboxMailGateway, YandexCloudPostboxGateway
from maxitor.core.gateways.providers import GATEWAYS
from maxitor.core.plugins.actions.add_private_plugin_action import AddPrivatePluginAction
from maxitor.core.plugins.actions.check_delegation_action import CheckDelegationAction
from maxitor.core.plugins.actions.check_journal_action import CheckJournalAction
from maxitor.core.plugins.actions.core_jwks_action import CoreJwksAction
from maxitor.core.plugins.actions.disable_plugin_action import DisablePluginAction
from maxitor.core.plugins.actions.drop_failed_install_action import DropFailedInstallAction
from maxitor.core.plugins.actions.enable_plugin_action import EnablePluginAction
from maxitor.core.plugins.actions.exchange_token_action import ExchangeTokenAction
from maxitor.core.plugins.actions.grant_journal_action import GrantJournalAction
from maxitor.core.plugins.actions.inspect_reference_operations_action import InspectReferenceOperationsAction
from maxitor.core.plugins.actions.list_plugins_action import ListPluginsAction
from maxitor.core.plugins.actions.open_plugin_page_action import (
    MemberPageParams,
    OpenPluginPageAction,
    ReadMemberPageAction,
)
from maxitor.core.plugins.actions.pass_request_action import PassRequestAction
from maxitor.core.plugins.actions.plugin_availability_action import PluginAvailabilityAction
from maxitor.core.plugins.actions.plugin_details_action import PluginDetailsAction
from maxitor.core.plugins.actions.preview_plugin_change_action import PreviewPluginChangeAction
from maxitor.core.plugins.actions.read_reference_blockers_action import ReadReferenceBlockersAction
from maxitor.core.plugins.actions.reconcile_event_periods_action import ReconcileEventPeriodsAction, ReconcileParams
from maxitor.core.plugins.actions.reference_provider_action import ReferenceProviderAction
from maxitor.core.plugins.actions.remove_plugin_action import RemovePluginAction
from maxitor.core.plugins.actions.repair_reference_operation_action import RepairReferenceOperationAction
from maxitor.core.plugins.actions.request_install_action import RequestInstallAction
from maxitor.core.plugins.actions.retry_install_action import RetryInstallAction
from maxitor.core.plugins.actions.retry_reference_operation_action import RetryReferenceOperationAction
from maxitor.core.plugins.actions.revoke_journal_action import RevokeJournalAction
from maxitor.core.plugins.actions.service_token_action import ServiceTokenAction
from maxitor.core.plugins.actions.skip_delivery_action import SkipDeliveryAction
from maxitor.core.plugins.actions.upload_private_plugin_action import UploadPrivatePluginAction
from maxitor.core.plugins.event_authority_role import EventAuthorityRole
from maxitor.core.plugins.event_process import core_machine
from maxitor.core.plugins.gateway_auth import GatewayAuthCoordinator, PrivateGatewayResponses
from maxitor.core.plugins.gateways.reference_read_gateway import REFERENCE_READ, ReferenceReadGateway
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.removal_inspection_controller import REMOVAL_INSPECTION, RemovalInspectionController
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.core.plugins.tree_builder import core_nodes
from maxitor.core.presence.actions.attach_presence_action import AttachPresenceAction
from maxitor.core.presence.actions.close_presence_action import ClosePresenceAction
from maxitor.core.presence.actions.follow_action import FollowAction
from maxitor.core.presence.actions.issue_tab_binding_action import IssueTabBindingAction
from maxitor.core.presence.actions.move_pointer_action import MovePointerAction
from maxitor.core.presence.actions.open_presence_action import OpenPresenceAction
from maxitor.core.presence.actions.plugin_write_action import PluginWriteAction
from maxitor.core.presence.actions.preview_action import PreviewAction
from maxitor.core.presence.actions.read_presence_action import ReadPresenceAction
from maxitor.core.presence.actions.take_lead_action import TakeLeadAction
from maxitor.core.presence.auth_coordinator import PresenceAuthCoordinator, PresenceSocketAuthCoordinator
from maxitor.core.presence.pointer_access import pointer_readers
from maxitor.core.presence.pointers import Sample, Subscription
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.presence.write_auth import WriteAuthCoordinator
from maxitor.core.roles import AccountRole, EventWriterRole
from maxitor.core.schemas import CoreSchemas
from maxitor.core.settings import CoreSettings
from maxitor.core.storage.core_storage import CORE_CONNECTION_KEY, CoreStorage
from maxitor.core.storage.reference_operator_storage import REFERENCE_OPERATORS, ReferenceOperatorStorage
from maxitor.core.tokens import TOKENS_CONNECTION_KEY, SessionTokensController

from aoa.action_machine.context.context import Context
from aoa.action_machine.context.user_info import UserInfo
from aoa.action_machine.exceptions import AuthorizationError
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.intents.access_control import Gate
from aoa.action_machine.model import BaseAction
from aoa.action_machine.resources import BaseResource, PerCallConnection
from aoa.action_machine.resources.connection_scope import connection_scope
from aoa.action_machine.resources.postgres import PostgresPool
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from aoa.fastapi import FastApiAdapter

#: The routes of the core: method, address, action.
ROUTES: list[tuple[str, str, type[BaseAction[Any, Any]]]] = [
    ("get", "/api/v1/sign-in/options", SignInOptionsAction),
    ("post", "/api/v1/sign-up", StartSignUpAction),
    ("post", "/api/v1/sign-up/confirm", ConfirmEmailAction),
    ("post", "/api/v1/sign-in/password", SignInWithPasswordAction),
    ("post", "/api/v1/password-reset", RequestPasswordResetAction),
    ("post", "/api/v1/password-reset/confirm", ResetPasswordAction),
    ("post", "/api/v1/sign-in/start", StartSignInAction),
    ("post", "/api/v1/sign-in/finish", FinishSignInAction),
    ("post", "/api/v1/account", CreateAccountAction),
    ("post", "/api/v1/session/renew", RenewSessionAction),
    ("post", "/api/v1/session/accept-policy", AcceptPolicyAction),
    ("post", "/api/v1/sign-out", SignOutAction),
    ("get", "/api/v1/me", CurrentUserAction),
    ("post", "/api/v1/me/place", KeepLastPlaceAction),
    ("get", "/api/v1/sign-ins", ListSignInsAction),
    ("post", "/api/v1/sign-ins/link", LinkSignInAction),
    ("post", "/api/v1/sign-ins/email", LinkEmailAction),
    ("post", "/api/v1/sign-ins/unlink", UnlinkSignInAction),
    ("get", "/api/v1/organizations/code-check", CheckAddressCodeAction),
    ("post", "/api/v1/organizations", RegisterOrganizationAction),
    ("get", "/api/v1/organizations/{code}", OpenOrganizationAction),
    ("get", "/api/v1/organizations/{code}/watermark", ReadWatermarkAction),
    ("get", "/api/v1/organizations/{code}/administration", ReadAdministrationAction),
    ("get", "/api/v1/organizations/{code}/administration/history", ReadAdministrationHistoryAction),
    ("get", "/api/v1/organizations/{code}/settings", ReadOrganizationSettingsAction),
    ("get", "/api/v1/organizations/{code}/users", ListUsersAction),
    ("post", "/api/v1/organizations/users/block", BlockUserAction),
    ("post", "/api/v1/organizations/users/unblock", UnblockUserAction),
    ("post", "/api/v1/organizations/users/administrator", SetAdministratorAction),
    ("post", "/api/v1/organizations/users/job-title", SetJobTitleAction),
    ("post", "/api/v1/organizations/settings/who-may-invite", SetWhoMayInviteAction),
    ("post", "/api/v1/organizations/invitations", SendInvitationAction),
    ("get", "/api/v1/organizations/{code}/invitations/mine", ListMyInvitationsAction),
    ("post", "/api/v1/organizations/invitations/resend", ResendInvitationAction),
    ("post", "/api/v1/organizations/invitations/withdraw", WithdrawInvitationAction),
    ("get", "/api/v1/invitations", ListAccountInvitationsAction),
    ("post", "/api/v1/invitations/accept", AcceptInvitationAction),
    ("post", "/api/v1/invitations/decline", DeclineInvitationAction),
    ("get", "/api/v1/core/passport", CorePassportAction),
    ("get", "/api/v1/events/status", OperatorEventStatusAction),
    ("get", "/api/v1/organizations/{code}/plugins/events/status", EventStatusAction),
    ("post", "/api/v1/plugins/events/skip", SkipDeliveryAction),
    ("post", "/api/v1/plugins/events/journal/check", CheckJournalAction),
    ("post", "/api/v1/plugins/events/journal/grant", GrantJournalAction),
    ("post", "/api/v1/plugins/events/journal/revoke", RevokeJournalAction),
    ("get", "/api/v1/organizations/{code}/plugins", ListPluginsAction),
    ("get", "/api/v1/organizations/{code}/plugins/{passport_id}", PluginDetailsAction),
    ("get", "/api/v1/plugins/references/operations", InspectReferenceOperationsAction),
    ("post", "/api/v1/plugins/references/retry", RetryReferenceOperationAction),
    ("post", "/api/v1/plugins/references/repair", RepairReferenceOperationAction),
    ("get", "/api/v1/plugins/references/blockers", ReadReferenceBlockersAction),
    ("post", "/api/v1/plugins/preview", PreviewPluginChangeAction),
    ("post", "/api/v1/plugins/remove", RemovePluginAction),
    ("post", "/api/v1/plugins/install", RequestInstallAction),
    ("post", "/api/v1/plugins/retry", RetryInstallAction),
    ("post", "/api/v1/plugins/drop", DropFailedInstallAction),
    ("post", "/api/v1/plugins/disable", DisablePluginAction),
    ("post", "/api/v1/plugins/enable", EnablePluginAction),
    ("post", "/api/v1/plugins/private", AddPrivatePluginAction),
    ("post", "/api/v1/plugins/private/upload", UploadPrivatePluginAction),
    ("post", "/api/v1/gateway/pass", PassRequestAction),
    ("post", "/api/v1/gateway/panel-open", OpenPluginPageAction),
    ("post", "/api/v1/gateway/member-page", ReadMemberPageAction),
    ("post", "/api/v1/gateway/exchange", ExchangeTokenAction),
    ("post", "/api/v1/gateway/availability", PluginAvailabilityAction),
    ("post", "/api/v1/gateway/reference-provider", ReferenceProviderAction),
    ("post", "/api/v1/gateway/delegation/check", CheckDelegationAction),
    ("post", "/api/v1/gateway/service-token", ServiceTokenAction),
    ("post", "/api/v1/presence/plugin-write", PluginWriteAction),
    ("get", "/api/v1/jwks", CoreJwksAction),
]


def mail_gateway(settings: CoreSettings) -> MailGateway:
    """Postbox when its key is set, else the outbox folder."""
    if settings.postbox_key_id and settings.postbox_secret and not settings.mail_outbox:
        return YandexCloudPostboxGateway(settings.mail_from, settings.postbox_key_id, settings.postbox_secret)
    return OutboxMailGateway(settings.mail_from, settings.mail_outbox or Path(".core-stand/outbox"))


def declared_keys(action: type[BaseAction[Any, Any]]) -> list[str]:
    """The connection keys an action declares."""
    return [info.key for info in getattr(action, "_connection_info", [])]


def register_http(adapter: FastApiAdapter, settings: CoreSettings, shared: Mapping[str, Any]) -> None:
    """Bind browser, plugin and write routes to their own existing authentication paths."""
    write_auth = WriteAuthCoordinator(
        settings.session_secret, shared[PRESENCE_CONNECTION_KEY], shared[CORE_CONNECTION_KEY]
    )
    organization_writes = {
        BlockUserAction,
        UnblockUserAction,
        SetAdministratorAction,
        SetJobTitleAction,
        SetWhoMayInviteAction,
        SendInvitationAction,
        ResendInvitationAction,
        WithdrawInvitationAction,
        PreviewPluginChangeAction,
        RemovePluginAction,
        RequestInstallAction,
        RetryInstallAction,
        DropFailedInstallAction,
        DisablePluginAction,
        EnablePluginAction,
        AddPrivatePluginAction,
        UploadPrivatePluginAction,
        GrantJournalAction,
        RevokeJournalAction,
        SkipDeliveryAction,
        RetryReferenceOperationAction,
        RepairReferenceOperationAction,
    }
    for method, path, action in ROUTES:
        connections = {key: shared[key] for key in declared_keys(action)}
        register: Callable[..., Any] = getattr(adapter, method)
        auth = write_auth if action in organization_writes else None
        if action in (PluginAvailabilityAction, ReferenceProviderAction, CheckDelegationAction, ExchangeTokenAction):
            register(path, action, connections=connections, auth_coordinator=GatewayAuthCoordinator())
            continue
        register(path, action, connections=connections or None, auth_coordinator=auth)
    adapter.post(
        "/api/v1/events/health",
        ReportEventHealthAction,
        auth_coordinator=EventWriterAuthCoordinator(shared[PLUGIN_TOKENS_CONNECTION_KEY]),
        connections={key: shared[key] for key in declared_keys(ReportEventHealthAction)},
    )
    adapter.post(
        "/api/v1/events/delivery-token",
        DeliveryTokenAction,
        auth_coordinator=EventWriterAuthCoordinator(shared[PLUGIN_TOKENS_CONNECTION_KEY]),
        connections={key: shared[key] for key in declared_keys(DeliveryTokenAction)},
    )
    adapter.post(
        "/api/v1/events/accept",
        SubmitEventsAction,
        auth_coordinator=EventWriterAuthCoordinator(shared[PLUGIN_TOKENS_CONNECTION_KEY]),
        connections={key: shared[key] for key in declared_keys(SubmitEventsAction)},
    )
    adapter.post(
        "/api/v1/presence/bind",
        IssueTabBindingAction,
        auth_coordinator=PresenceAuthCoordinator(settings.session_secret, settings.public_url),
        connections={
            CORE_CONNECTION_KEY: shared[CORE_CONNECTION_KEY],
            PRESENCE_CONNECTION_KEY: shared[PRESENCE_CONNECTION_KEY],
        },
    )
    adapter.websocket(
        "/api/v1/organizations/{code}/presence",
        on_open=OpenPresenceAction,
        on_close=ClosePresenceAction,
        messages={
            "attach": AttachPresenceAction,
            "view": ReadPresenceAction,
            "follow": FollowAction,
            "take_lead": TakeLeadAction,
            "pointer": MovePointerAction,
            "preview": PreviewAction,
        },
        auth_coordinator=PresenceSocketAuthCoordinator(settings.session_secret, settings.public_url),
        max_messages_per_second=80,
        max_message_bytes=4096,
        connections={
            PRESENCE_CONNECTION_KEY: shared[PRESENCE_CONNECTION_KEY],
            CORE_CONNECTION_KEY: shared[CORE_CONNECTION_KEY],
            PLUGINS_CONNECTION_KEY: shared[PLUGINS_CONNECTION_KEY],
            PLUGIN_TOKENS_CONNECTION_KEY: shared[PLUGIN_TOKENS_CONNECTION_KEY],
        },
    )


async def _reconcile_losses(machine: ActionProductMachine, shared: Mapping[str, Any], *, activating: bool) -> bool:
    async with connection_scope({REGISTRY: shared[REGISTRY]}) as opened:
        assert opened is not None
        caller = Context(user=UserInfo(user_id="core", roles=(EventAuthorityRole,)))
        result = await machine.run(
            caller, ReconcileEventPeriodsAction(), ReconcileParams(activating=activating),
            {**opened, INTAKE: shared[INTAKE]},
        )
        return result.retry


async def _recover_losses(machine: ActionProductMachine, shared: Mapping[str, Any]) -> None:
    delay = 1
    while True:
        await asyncio.sleep(delay)
        try:
            retry = await _reconcile_losses(machine, shared, activating=False)
        except Exception:
            logging.getLogger(__name__).warning("Event closure acknowledgement deferred")
            retry = True
        delay = min(30, delay * 2) if retry else 1


@asynccontextmanager
async def _recovery_task(machine: ActionProductMachine, shared: Mapping[str, Any]) -> AsyncIterator[None]:
    """Finish retry shutdown before releasing either the writer or its private binding."""
    task = asyncio.create_task(_recover_losses(machine, shared)) if shared[INTAKE].delivery_active else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


async def _prepare_events(machine: ActionProductMachine, shared: Mapping[str, Any]) -> None:
    if shared[INTAKE].delivery_active:
        await _reconcile_losses(machine, shared, activating=True)
    async with connection_scope({PLUGINS_CONNECTION_KEY: shared[PLUGINS_CONNECTION_KEY]}) as opened:
        assert opened is not None
        caller = Context(user=UserInfo(user_id="core", roles=(EventWriterRole,)))
        await machine.run(caller, PrepareEventsAction(), PrepareParams(), {**opened, INTAKE: shared[INTAKE]})


def create_app(
    settings: CoreSettings | None = None,
    resources: Mapping[str, Any] | None = None,
    machine: ActionProductMachine | None = None,
    *,
    extensions: ExtensionRuntime | None = None,
) -> FastAPI:
    """
    AI-CORE-BEGIN
    ROLE: Build the core's backend.
    CONTRACT: ``settings`` default to the environment; ``resources`` replace any connection by its key and ``machine``
        the action machine (tests);
        without ``core`` in them the storage comes from a pool over ``settings.dsn``.
    INVARIANTS: Every route is an action of the chain. The gateway response policy sets cache headers only.
    AI-CORE-END
    """
    settings = settings or CoreSettings.from_environment()
    # The core's own navigation.yaml is checked before anything serves: a core whose tree does not hold never starts.
    core_nodes()
    pools: dict[str, PostgresPool] = {}
    given = dict(resources or {})
    writer = core_machine(settings.writer, machine=machine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as resources_in_use:
            if CORE_CONNECTION_KEY not in given and settings.dsn is not None:
                pools["core"] = await resources_in_use.enter_async_context(
                    PostgresPool(settings.dsn, min_size=1, max_size=10)
                )
                resources_in_use.callback(pools.pop, "core")
            runtime = extensions
            if runtime is None and settings.dsn is not None:
                runtime = ExtensionRuntime(settings.dsn, CoreSchemas.from_environment())
            async with (
                startup(
                    settings.selection, runtime, machines=writer, intake=shared[INTAKE],
                    prepare=partial(_prepare_events, writer.machine, shared),
                ),
                writer,
                _recovery_task(writer.machine, shared),
            ):
                yield

    def open_storage() -> BaseResource:
        return CoreStorage(pool=pools["core"])

    async def close_storage(storage: BaseResource) -> None:
        if isinstance(storage, (CoreStorage, PluginRegistryStorage)):
            await storage.close()

    def open_plugins() -> BaseResource:
        return PluginsStorage(pool=pools["core"], selection_link=settings.selection.link if settings.selection else None)

    shared: dict[str, Any] = {
        INTAKE: EventIntakeController(process_hashes(settings.writer), settings.event_operators),
        REMOVAL_INSPECTION: RemovalInspectionController(settings.removal_socket),
        CORE_CONNECTION_KEY: PerCallConnection(factory=open_storage, finalize=close_storage),
        REGISTRY: PerCallConnection(
            factory=lambda: PluginRegistryStorage(
                pool=pools["core"], selection_link=settings.selection.link if settings.selection else None,
                removal_dsn=settings.dsn, schemas=CoreSchemas.from_environment(),
            ),
            finalize=close_storage,
        ),
        PLUGINS_CONNECTION_KEY: PerCallConnection(factory=open_plugins, finalize=close_storage),
        WHEELS_CONNECTION_KEY: WheelStorage(settings.wheel_store, settings.wheel_max_bytes),
        REFERENCE_READ: ReferenceReadGateway(),
        REFERENCE_OPERATORS: ReferenceOperatorStorage(os.getenv("MAXITOR_REFERENCE_OPERATORS", "")),
        GEOIP_CONNECTION_KEY: GeoIpGateway(settings.geoip_database),
        MAIL_CONNECTION_KEY: mail_gateway(settings),
        TOKENS_CONNECTION_KEY: SessionTokensController(
            settings.session_secret, settings.policy_version, settings.invitation_days
        ),
    }
    if PLUGIN_TOKENS_CONNECTION_KEY not in given:
        if settings.gateway_key_file is None:
            raise ValueError("MAXITOR_GATEWAY_KEY_FILE is not set: the core signs plugin tokens with that key")
        shared[PLUGIN_TOKENS_CONNECTION_KEY] = PluginTokensController.from_file(settings.gateway_key_file)
    for name, gateway in GATEWAYS.items():
        keys = settings.providers.get(name)
        shared[name] = gateway(
            keys.client_id if keys else None, keys.client_secret if keys else None, settings.redirect_uri(name)
        )
    shared[PRESENCE_CONNECTION_KEY] = PresenceRegistryController(settings.presence_connections)
    shared.update(given)
    presence = shared[PRESENCE_CONNECTION_KEY]

    async def authorize_pointer(sample: Sample, members: list[Subscription]) -> set[Subscription]:
        # A pending movement outlives its inbound action. Borrow a read connection only at delivery.
        async with connection_scope({PLUGINS_CONNECTION_KEY: shared[PLUGINS_CONNECTION_KEY]}) as opened:
            assert opened is not None
            store = cast(PluginsStorage, opened[PLUGINS_CONNECTION_KEY])
            return await pointer_readers(presence, store, shared[PLUGIN_TOKENS_CONNECTION_KEY], sample, members)

    async def page_access(code: str, account: str, session: str, page: str, query: str) -> bool:
        """Reuse the member link decision for socket views and delayed pointer deliveries."""
        caller = Context(user=UserInfo(user_id=account, session_id=session, roles=(AccountRole,)))
        async with connection_scope({REGISTRY: shared[REGISTRY]}) as opened:
            assert opened is not None
            try:
                await writer.machine.run(
                    caller,
                    ReadMemberPageAction(),
                    MemberPageParams(
                        organization=code, destination=page,
                        installations={
                            key.removeprefix("_installation_"): UUID(value)
                            for key, value in parse_qsl(query) if key.startswith("_installation_")
                        },
                    ),
                    {**opened, PLUGIN_TOKENS_CONNECTION_KEY: shared[PLUGIN_TOKENS_CONNECTION_KEY]},
                )
            except (CoreRefusalError, AccessDenied, ValueError):
                return False
        return True

    presence.page_access = page_access
    presence.pointers.authorize = authorize_pointer

    adapter = FastApiAdapter(
        machine=writer.machine,
        auth_coordinator=CoreAuthCoordinator(settings.session_secret),
        title="Maxitor core",
        version=version("maxitor"),
    )
    register_http(adapter, settings, shared)
    app = adapter.build(lifespan=lifespan)
    app.add_middleware(PrivateGatewayResponses)

    @app.exception_handler(CoreRefusalError)
    async def refused(_request: Request, error: CoreRefusalError) -> JSONResponse:
        return JSONResponse(status_code=error.status, content=error.body)

    # A refusal by an action's own access decision is "no such organization": 404, the same as a code that does
    # not exist. The core's only role is the account, so any other refusal means "not signed in": 401.
    async def refused_access(_request: Request, error: Exception) -> JSONResponse:
        if isinstance(error, AccessDenied) and error.verdict.gate == Gate.ACCESS_DECIDE:
            return JSONResponse(status_code=404, content={"error": "not_found"})
        return JSONResponse(status_code=401, content={"error": "unauthorized"})

    app.add_exception_handler(AccessDenied, refused_access)
    app.add_exception_handler(AuthorizationError, refused_access)

    return app
