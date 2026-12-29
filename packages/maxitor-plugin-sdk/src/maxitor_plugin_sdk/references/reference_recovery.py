"""One process-owned loop schedules bounded work on independent consumer sessions."""

import asyncio
import logging
from contextlib import suppress
from typing import Self

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.exceptions.handle_error import HandleError
from aoa.action_machine.resources.connection_scope import connection_scope
from aoa.action_machine.resources.per_call_connection import PerCallConnection
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from maxitor_plugin_sdk.references.actions.due_reference_steps_action import (
    DueReferenceStepsAction,
    DueReferenceStepsParams,
)
from maxitor_plugin_sdk.references.actions.reconcile_reference_action import (
    ReconcileReferenceAction,
    ReconcileReferenceParams,
)
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER
from maxitor_plugin_sdk.references.storage.reference_gateway import REFERENCE_GATEWAY, ReferenceGateway
from maxitor_plugin_sdk.roles import ServiceRole


class ReferenceRecoveryUser(UserInfo):
    """The participant and release authorized for one scheduled internal recovery attempt."""

    installation: InstallationAuthority


class ReferenceRecovery:
    def __init__(self, machine: ActionProductMachine, storage: PerCallConnection, gateway: ReferenceGateway) -> None:
        self._machine, self._storage, self._gateway = machine, storage, gateway
        self._context = Context(user=UserInfo(user_id="plugin:reference-recovery", roles=(ServiceRole,)))
        self._wake = asyncio.Event()
        self._sweep = False
        self._task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> Self:
        if self._task is not None:
            raise RuntimeError("reference recovery already started")
        self._task = asyncio.create_task(self._loop(), name="reference-recovery")
        return self

    async def __aexit__(self, *_args: object) -> None:
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    def wake(self, *, reconnected: bool = False) -> None:
        self._sweep |= reconnected
        self._wake.set()

    async def _recover(self, step: ReconcileReferenceParams) -> bool:
        try:
            async with connection_scope({CONSUMER: self._storage, REFERENCE_GATEWAY: self._gateway}) as connections:
                context = Context(user=ReferenceRecoveryUser(
                    user_id="plugin:reference-recovery", roles=(ServiceRole,), installation=step.installation,
                ))
                result = await self._machine.run(context, ReconcileReferenceAction(), step, connections)
                return bool(result.acknowledged)
        except (AccessDenied, ReferenceRefusalError, HandleError, OSError):
            return False

    async def run_once(self, *, retry: bool = False) -> int:
        """Restart by reading durable steps. Never trust an in-memory queue of failed writes."""
        async with connection_scope({CONSUMER: self._storage}) as connections:
            batch = await self._machine.run(self._context, DueReferenceStepsAction(), DueReferenceStepsParams(retry=retry), connections)
        results = await asyncio.gather(*(self._recover(step) for step in batch.pending))
        return sum(results)

    async def _loop(self) -> None:
        while True:
            retry, self._sweep = self._sweep, False
            self._wake.clear()
            try:
                if await self.run_once(retry=retry):
                    continue
            except (HandleError, OSError):
                logging.getLogger(__name__).warning("Reference recovery database temporarily unavailable")
            with suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), 1)
