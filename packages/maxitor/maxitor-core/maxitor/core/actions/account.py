# packages/maxitor/maxitor-core/maxitor/core/actions/account.py
"""
The account and its session: CreateAccountAction, AcceptPolicyAction, RenewSessionAction, SignOutAction,
CurrentUserAction, KeepLastPlaceAction.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import cast
from urllib.parse import parse_qsl, urlencode

from maxitor.core.actions.common import client_ip, country_word, now, region_of, storage, tokens
from maxitor.core.domains import PlatformDomain
from maxitor.core.errors import ConflictError, CoreRefusalError, SignInRefusedError
from maxitor.core.events import AccountCreatedEvent, PolicyAcceptedAgainEvent, SignedOutEvent
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.gateways.geoip import GEOIP_CONNECTION_KEY, GeoIpGateway
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
from maxitor.core.storage.core_storage import CORE_CONNECTION_KEY, CoreStorage
from maxitor.core.tokens import TOKENS_CONNECTION_KEY, SessionTokensController
from pydantic import Field

from aoa.action_machine.auth import GuestRole
from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.emits import emits
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging import Channel
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class ConsentRequiredError(CoreRefusalError):
    """The consent box was not ticked."""

    status = 422


class CreateAccountParams(BaseParams):
    """The consent step's answer."""

    consent_token: str = Field(min_length=1, description="The token ConfirmEmailAction or FinishSignInAction answered")
    name: str = Field(min_length=1, max_length=200, description="The person's name, editable on the consent step")
    accepted: bool = Field(description="The consent box: true only when ticked")


class SessionOnlyResult(BaseResult):
    """A new session."""

    session_token: str = Field(description="The session token the frontend's server puts into the cookie")


@meta(description="Create the account once the person accepted the privacy policy", domain=PlatformDomain)
@check_roles(GuestRole)
@connection(CoreStorage, key=CORE_CONNECTION_KEY, description="The core's database")
@connection(GeoIpGateway, key=GEOIP_CONNECTION_KEY, description="The country database")
@connection(SessionTokensController, key=TOKENS_CONNECTION_KEY, description="The core's tokens and policy version")
class CreateAccountAction(BaseAction[CreateAccountParams, SessionOnlyResult]):
    """
    AI-CORE-BEGIN
    ROLE: The only way an account comes to exist.
    CONTRACT: Refuses without the tick (422) and with an expired token (401); a sign-in taken meanwhile is a
        conflict (409); otherwise the account and its first sign-in are created in one change with the policy's
        version, time and IP, and a session is signed.
    AI-CORE-END
    """

    @summary_aspect("Check the consent and the token, then create the account and its first sign-in")
    @context_requires(Ctx.Request.client_ip)
    @emits(AccountCreatedEvent)
    async def create_summary(
        self, params: CreateAccountParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> SessionOnlyResult:
        """One change: the account, its sign-in, both versions."""
        _ = state
        if not params.accepted:
            raise ConsentRequiredError("consent_required")
        store, keys, ip, at = storage(connections), tokens(connections), client_ip(ctx), now()
        references = keys.read_consent(params.consent_token)
        if references is None:
            raise SignInRefusedError("expired")
        _region, country = await region_of(box, connections)
        if references.get("kind") == "email":
            code = await store.code_by_id(str(references["code_id"]))
            if code is None or code["purpose"] != "confirm_email" or code["password_hash"] is None:
                raise SignInRefusedError("expired")
            way, subject, email, password_hash = (
                "email",
                str(code["email"]),
                str(code["email"]),
                str(code["password_hash"]),
            )
        else:
            way, subject, email, password_hash = (
                str(references["provider"]),
                str(references["subject"]),
                str(references["email"]),
                None,
            )
        account_id, sign_in_id = str(uuid.uuid4()), str(uuid.uuid4())

        async def work() -> None:
            if await store.sign_in_of(way, subject) is not None:
                raise ConflictError("taken")
            changed_at = await store.account_lock(account_id)
            await store.insert(
                "account",
                {
                    "id": account_id,
                    "name": params.name.strip(),
                    "email": email.lower(),
                    "policy_version": keys.policy_version,
                    "policy_accepted_at": changed_at,
                    "policy_accepted_ip": ip,
                    "created_at": changed_at,
                    "updated_at": None,
                },
                changed_at,
                account_id,
                type(self).__name__,
            )
            await store.insert(
                "sign_in",
                {
                    "id": sign_in_id,
                    "account_id": account_id,
                    "provider": way,
                    "provider_subject": subject.lower() if way == "email" else subject,
                    "email": email.lower(),
                    "password_hash": password_hash,
                    "password_changed_at": changed_at if password_hash else None,
                    "added_country": country,
                    "added_ip": ip,
                    "added_at": changed_at,
                    "last_used_at": changed_at,
                },
                changed_at,
                account_id,
                type(self).__name__,
            )

        await store.in_transaction(work)
        await box.info(
            Channel.security,
            "Account {%var.account_id} created by {%var.provider}",
            AccountCreatedEvent(
                account_id=account_id, provider=way, country=country_word(country), policy_version=keys.policy_version
            ),
        )
        return SessionOnlyResult(session_token=keys.session(account_id, at))


class AcceptPolicyParams(BaseParams):
    """The consent step's answer for an existing account."""

    accepted: bool = Field(description="The consent box: true only when ticked")


class AcceptedResult(BaseResult):
    """The policy now accepted."""

    policy_version: int = Field(description="The version the account accepted")


@meta(description="Accept the current privacy policy for a signed-in account", domain=PlatformDomain)
@check_roles(AccountRole)
@connection(CoreStorage, key=CORE_CONNECTION_KEY, description="The core's database")
@connection(SessionTokensController, key=TOKENS_CONNECTION_KEY, description="The current policy version")
class AcceptPolicyAction(BaseAction[AcceptPolicyParams, AcceptedResult]):
    """
    AI-CORE-BEGIN
    ROLE: Record that an existing account accepted a new policy version.
    CONTRACT: Refuses without the tick; records the version, time and IP in one change.
    AI-CORE-END
    """

    @summary_aspect("Record the acceptance")
    @context_requires(Ctx.User.user_id, Ctx.Request.client_ip)
    @emits(PolicyAcceptedAgainEvent)
    async def accept_summary(
        self, params: AcceptPolicyParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> AcceptedResult:
        """One change of the account."""
        _ = state
        if not params.accepted:
            raise ConsentRequiredError("consent_required")
        store, keys, account_id, ip = (
            storage(connections),
            tokens(connections),
            str(ctx.get(Ctx.User.user_id)),
            client_ip(ctx),
        )

        async def work() -> None:
            changed_at = await store.account_lock(account_id)
            await store.update(
                "account",
                {"id": account_id},
                {
                    "policy_version": keys.policy_version,
                    "policy_accepted_at": changed_at,
                    "policy_accepted_ip": ip,
                    "updated_at": changed_at,
                },
                changed_at,
                account_id,
                type(self).__name__,
            )

        await store.in_transaction(work)
        await box.info(
            Channel.security,
            "Account {%var.account_id} accepted policy {%var.policy_version}",
            PolicyAcceptedAgainEvent(account_id=account_id, policy_version=keys.policy_version),
        )
        return AcceptedResult(policy_version=keys.policy_version)


class RenewParams(BaseParams):
    """The session token the frontend's server holds."""

    session_token: str = Field(min_length=1, description="The current session token")


@meta(
    description="Renew a session token while the person is active, up to 30 days from signing in", domain=PlatformDomain
)
@check_roles(GuestRole)
@connection(CoreStorage, key=CORE_CONNECTION_KEY, description="The core's database")
@connection(SessionTokensController, key=TOKENS_CONNECTION_KEY, description="The core's tokens")
class RenewSessionAction(BaseAction[RenewParams, SessionOnlyResult]):
    """
    AI-CORE-BEGIN
    ROLE: Keep an active session alive.
    CONTRACT: Refuses (401) a token that is invalid, older than 30 days from signing in, or issued before the
        account's password changed; otherwise signs a new token with the same session id.
    AI-CORE-END
    """

    @summary_aspect("Check the token and the password's change, then renew")
    async def renew_summary(
        self, params: RenewParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> SessionOnlyResult:
        """A renewal is an action: it may read the account, which the token check never does."""
        _ = (state, box)
        store, keys, at = storage(connections), tokens(connections), now()
        claims = keys.read_session(params.session_token)
        if claims is None:
            raise SignInRefusedError("expired")
        changed = await store.password_changed_at(str(claims["sub"]))
        if changed is not None and changed > datetime.fromtimestamp(int(claims["iat"]), UTC):
            raise SignInRefusedError("password_changed")
        token = keys.renewed(claims, at)
        if token is None:
            raise SignInRefusedError("expired")
        return SessionOnlyResult(session_token=token)


class EmptyParams(BaseParams):
    """Nothing: the account comes from the session."""


class EmptyResult(BaseResult):
    """Nothing to answer."""


@meta(description="Sign the account out", domain=PlatformDomain)
@check_roles(AccountRole)
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="The login's live presence bindings")
class SignOutAction(BaseAction[EmptyParams, EmptyResult]):
    """
    AI-CORE-BEGIN
    ROLE: Record that the person signed out; the frontend's server clears the cookie.
    AI-CORE-END
    """

    @summary_aspect("Record the sign-out")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    @emits(SignedOutEvent)
    async def sign_out_summary(
        self, params: EmptyParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> EmptyResult:
        """The session ends at the cookie; the event says when."""
        cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY]).revoke_session(str(ctx.get(Ctx.User.session_id)))
        await box.info(
            Channel.security,
            "Account {%var.account_id} signed out",
            SignedOutEvent(account_id=str(ctx.get(Ctx.User.user_id))),
        )
        return EmptyResult()


class OrganizationEntryResult(BaseResult):
    """One organization the account works in."""

    code: str = Field(description="The address code")
    name: str = Field(description="The organization's name")
    is_admin: bool = Field(description="Whether the account administers it")


class MeResult(BaseResult):
    """The signed-in account and its organizations."""

    event_operator: bool = Field(description="Offer the installation's read-only delivery diagnostics")

    account_id: str = Field(description="The account")
    name: str = Field(description="The person's name")
    email: str = Field(description="The account's email")
    policy_current: bool = Field(description="False when the current privacy policy is not yet accepted")
    organizations: list[OrganizationEntryResult] = Field(
        description="The organizations the account has an active user in"
    )
    invitations_waiting: int = Field(description="How many invitations wait for the account's confirmed emails")
    last_place: str | None = Field(description="The address of Maxitor the account had open last, under /w/; empty if none")


@meta(description="Answer the signed-in account and its organizations", domain=PlatformDomain)
@check_roles(AccountRole)
@connection(CoreStorage, key=CORE_CONNECTION_KEY, description="The core's database")
@connection(SessionTokensController, key=TOKENS_CONNECTION_KEY, description="The current policy version")
@connection(EventIntakeController, key=INTAKE, description="Installation operator allowlist")
class CurrentUserAction(BaseAction[EmptyParams, MeResult]):
    """
    AI-CORE-BEGIN
    ROLE: Tell the frontend who is signed in.
    AI-CORE-END
    """

    @summary_aspect("Read the account and its organizations")
    @context_requires(Ctx.User.user_id)
    async def me_summary(
        self, params: EmptyParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> MeResult:
        """The account, its organizations by name."""
        _ = (params, state, box)
        store, keys, account_id = storage(connections), tokens(connections), str(ctx.get(Ctx.User.user_id))
        account = await store.account(account_id)
        if account is None:
            raise SignInRefusedError("expired")
        organizations = [
            OrganizationEntryResult(code=o["code"], name=o["name"], is_admin=o["is_admin"])
            for o in await store.organizations_of(account_id)
        ]
        from maxitor.core.actions.invitation_choice import waiting_for  # pylint: disable=import-outside-toplevel

        return MeResult(
            event_operator=account_id in cast(EventIntakeController, connections[INTAKE]).operators,
            account_id=account_id,
            name=account["name"],
            email=account["email"],
            policy_current=account["policy_version"] >= keys.policy_version,
            organizations=organizations,
            invitations_waiting=len(await waiting_for(store, account_id, now())),
            last_place=await store.last_place(account_id),
        )


class PlaceParams(BaseParams):
    """Where the account is now."""

    address: str = Field(max_length=2000, description="The window's address: /w/<organization>/<owner>/<path>?<parameters>")


class PlaceResult(BaseResult):
    """The place as it is kept."""

    address: str = Field(description="The address kept: without at, mode and from")


class NotAPlaceError(CoreRefusalError):
    """An address that is not a page of Maxitor under /w/."""

    status = 422


#: The parameters of the time scale, which a place never keeps: the page opens at Now (spec 086, FR-022).
TIME_SCALE = frozenset({"at", "mode", "from"})


def clean_place(address: str) -> str | None:
    """``address`` as a place: a path under ``/w/<organization>`` with its own parameters, or ``None``."""
    path, _, query = address.partition("?")
    if not re.fullmatch(r"/w/[a-z0-9][a-z0-9-]{0,62}(?:/[^?#]*)?", path):
        return None
    kept = [(k, v) for k, v in parse_qsl(query, keep_blank_values=True) if k not in TIME_SCALE]
    return path + (f"?{urlencode(kept)}" if kept else "")


@meta(description="Remember where the account is, so signing in opens there", domain=PlatformDomain)
@check_roles(AccountRole)
@connection(CoreStorage, key=CORE_CONNECTION_KEY, description="The core's database")
class KeepLastPlaceAction(BaseAction[PlaceParams, PlaceResult]):
    """
    AI-CORE-BEGIN
    ROLE: The account's last place.
    CONTRACT: Keeps a path under /w/ with the page's own parameters, the time scale's at, mode and from removed;
        anything else is refused (422 ``not_a_place``). Not versioned: the interface's state.
    AI-CORE-END
    """

    @summary_aspect("Clean the address and keep it")
    @context_requires(Ctx.User.user_id)
    async def keep_summary(
        self, params: PlaceParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> PlaceResult:
        """One row per account, overwritten."""
        _ = (state, box)
        place = clean_place(params.address)
        if place is None:
            raise NotAPlaceError("not_a_place")
        await storage(connections).keep_place(str(ctx.get(Ctx.User.user_id)), place, now())
        return PlaceResult(address=place)
