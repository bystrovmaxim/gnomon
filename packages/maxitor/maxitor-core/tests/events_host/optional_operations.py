"""Exercise administrator and trusted core actions against the prepared private registry."""

from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID

import pytest
from events_host import ORG
from maxitor.core.errors import ConflictError, NotAllowedError
from maxitor.core.extension_api.delivery import EndPeriodParams
from maxitor.core.extensions.event_intake import INTAKE, IntakeUnavailableError
from maxitor.core.plugins.actions.admit_requirements import lifecycle
from maxitor.core.plugins.actions.change_plugin_state import move
from maxitor.core.plugins.actions.confirm_event_access_action import ConfirmEventAccessAction, EventAccessParams
from maxitor.core.plugins.actions.disable_plugin_action import DisablePluginAction
from maxitor.core.plugins.actions.enable_plugin_action import EnablePluginAction
from maxitor.core.plugins.actions.grant_journal_action import GrantJournalAction, GrantParams
from maxitor.core.plugins.actions.plugin_details_action import PluginDetailsAction
from maxitor.core.plugins.actions.preview_plugin_change_action import PreviewParams, PreviewPluginChangeAction
from maxitor.core.plugins.actions.reconcile_event_periods_action import ReconcileEventPeriodsAction, ReconcileParams
from maxitor.core.plugins.actions.request_install_action import ChangeParams, PluginParams
from maxitor.core.plugins.actions.revoke_journal_action import RevokeJournalAction, RevokeParams
from maxitor.core.plugins.actions.skip_delivery_action import SkipDeliveryAction, SkipDeliveryParams
from maxitor.core.plugins.event_authority_role import EventAuthorityRole
from maxitor.core.plugins.event_scope import EventScope
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
from maxitor.core.tab_account import TabAccount
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from plugin_issuer import NOTES

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.exceptions.access_denied import AccessDenied


def _authority():
    return Context(user=UserInfo(user_id="core", roles=(EventAuthorityRole,)))


class OptionalOperations:
    def _account(self, actor="admin"):
        assert actor in ("member", "admin", "readonly")
        return Context(
            user=TabAccount(
                user_id=self.member if actor == "member" else self.admin,
                session_id="stand-session",
                roles=(AccountRole,),
                review_tab="" if actor == "readonly" else "stand-tab",
            )
        )

    def _resources(self, *, tokens=False, presence=False):
        connections = {REGISTRY: self.registry, INTAKE: self.endpoint.resources["intake"]}
        if tokens:
            connections[PLUGIN_TOKENS_CONNECTION_KEY] = self.endpoint.resources["tokens"]
        if presence:
            connections[PRESENCE_CONNECTION_KEY] = PresenceRegistryController()
        return connections

    async def preview(self, passport_id, *, operation="disable"):
        request = PreviewParams(code="atlas", passport_id=passport_id, operation=operation)
        return await self.machine.run(
            self._account(), PreviewPluginChangeAction(), request, self._resources(tokens=True)
        )

    async def disable(self, passport_id, review, *, interrupt=False):
        self.advance()
        request = ChangeParams(code="atlas", passport_id=passport_id, review=review)
        resources = self._resources(tokens=True, presence=True)
        failure = IntakeUnavailableError("events_unavailable")
        with patch.object(resources[INTAKE], "ended", side_effect=failure) if interrupt else nullcontext():
            return await self.machine.run(self._account(), DisablePluginAction(), request, resources)

    async def enable(self, passport_id):
        plan = await self.preview(passport_id, operation="enable")
        assert plan.review and not plan.refusal
        self.advance()
        request = ChangeParams(code="atlas", passport_id=passport_id, review=plan.review)
        return await self.machine.run(
            self._account(), EnablePluginAction(), request, self._resources(tokens=True, presence=True)
        )

    async def skip(self, position, event_id, *, code="atlas", actor="admin"):
        request = SkipDeliveryParams(code=code, subscriber=self.subscriber, position=position, event_id=event_id)
        store = PluginsStorage(connection_params=self.db["app"])
        await store.open()
        try:
            resources = {PLUGINS_CONNECTION_KEY: store, INTAKE: self.endpoint.resources["intake"]}
            return await self.machine.run(self._account(actor), SkipDeliveryAction(), request, resources)
        except AccessDenied:
            assert actor == "member"
        except NotAllowedError as denied:
            assert actor == "readonly" and denied.reason == "tab_binding_required"
        except ConflictError as stale:
            assert actor == "admin" and stale.reason == "stale_delivery"
        finally:
            await store.close()
        return None

    async def access(self, period_id, *, grant=False, trusted=True):
        scope = EventScope(self.installation, self.ids[NOTES], "ItemAddedEvent", "business", "info", False)
        request = EventAccessParams(organization=ORG, scope=scope, grant=grant, period_id=period_id)
        connections = {REGISTRY: self.registry}
        if not trusted:
            with pytest.raises(AccessDenied):
                await self.machine.run(self._account(), ConfirmEventAccessAction(), request, connections)
            return None
        self.advance()
        return await self.machine.run(_authority(), ConfirmEventAccessAction(), request, connections)

    async def reconcile(self, *, interrupt=None):
        """Break only the private call at an exact boundary. Neither database rolls back the other's commit."""
        assert interrupt in (None, "before", "after")
        resources = self._resources()
        notify = resources[INTAKE].reconcile

        async def interrupted(params):
            if interrupt == "after":
                result = await notify(params)
                assert result.periods == params.periods
            raise IntakeUnavailableError("events_unavailable")

        with patch.object(resources[INTAKE], "reconcile", interrupted) if interrupt else nullcontext():
            return await self.machine.run(_authority(), ReconcileEventPeriodsAction(), ReconcileParams(), resources)

    async def repeat_closure(self, *, periods=(), since=None):
        """Replay an already committed notification even after the core retired its obligation."""
        request = EndPeriodParams(organization=ORG, subscriber=self.subscriber, periods=periods, since=since)
        reply = await self.endpoint.resources["intake"].reconcile(request)
        assert reply.periods == periods and reply.resolved == 0

    async def journal(self, enabled):
        """The built-in journal has its own approved release, generation and installation."""
        self.advance()
        resources = self._resources(presence=True)
        if not enabled:
            current = await self.registry.last_journal_grant(ORG)
            request = RevokeParams(
                code="atlas",
                installation=current.organization_plugin.id,
                digest=current.wheel_digest,
                generation=current.generation,
            )
            result = await self.machine.run(self._account(), RevokeJournalAction(), request, resources)
            assert result.revoked and not await self.registry.journal_access(ORG)
            return None
        details = await self._journal_details()
        plan = details.event_access
        assert plan.journal and plan.review and not plan.generation
        request = GrantParams(
            code="atlas",
            installation=plan.installation,
            version_id=plan.version_id,
            digest=details.sha256,
            review=plan.review,
            confirmed=True,
        )
        grant = await self.machine.run(
            self._account(), GrantJournalAction(), request, self._resources(tokens=True, presence=True)
        )
        if grant.state == "installing":
            self.advance()
            async with lifecycle(resources, "atlas", self.admin) as (_, when):
                await move(resources, ORG, plan.installation, "enabled", self.admin, "EnableJournal", when)
        self.ids[JOURNAL_ID] = UUID(plan.installation)
        assert (await self.registry.journal_access(ORG)).generation == grant.generation
        return grant.generation

    async def _journal_details(self):
        (path,) = self.root.glob("wheels/maxitor_plugin_event_log-*.whl")
        with TemporaryDirectory() as folder:
            wheels = WheelStorage(Path(folder))
            digest = wheels.put(path.read_bytes(), self.digests["journal"])
            details = await self.machine.run(
                self._account(),
                PluginDetailsAction(),
                PluginParams(code="atlas", passport_id=JOURNAL_ID),
                {**self._resources(tokens=True), WHEELS_CONNECTION_KEY: wheels},
            )
            assert details.tables_known and details.sha256 == digest
            return details
