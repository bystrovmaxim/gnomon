"""Build a process machine and own its optional event writer for the whole serving lifetime."""

import asyncio
from collections.abc import Sequence
from contextlib import AsyncExitStack
from typing import Self

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.logging.base_logger import BaseLogger
from aoa.action_machine.logging.console_logger import ConsoleLogger
from aoa.action_machine.logging.log_coordinator import LogCoordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from maxitor_plugin_sdk.events.maxitor_event_logger import MaxitorEventLogger
from maxitor_plugin_sdk.events.projection import Document
from maxitor_plugin_sdk.events.sender import Sender
from maxitor_plugin_sdk.events.writer_handover import WriterHandover
from maxitor_plugin_sdk.events.writer_settings import WriterSettings


async def _stop(tasks: list[asyncio.Task[None]]) -> None:
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


class EventMachine:
    """Use a single coordinator for the process, including private extension actions."""

    def __init__(
        self, contract: Document | None = None, settings: WriterSettings | None = None, *,
        intake: IntakeClient | None = None, machine: ActionProductMachine | None = None, sinks: Sequence[BaseLogger] = (),
    ) -> None:
        self.settings = settings if machine is None else None
        self.contract = contract
        self._client = intake
        self._coordinator = LogCoordinator(loggers=[ConsoleLogger(), *sinks])
        self.machine = machine if machine is not None else self.new_machine()
        self.sender: Sender | None = None
        self.handover: WriterHandover | None = None
        self._stack = AsyncExitStack()
        self._logger: MaxitorEventLogger | None = None

    def new_machine(self) -> ActionProductMachine:
        """A later extension binding may need a graph built after the extension was imported."""
        return ActionProductMachine(graph_coordinator=create_node_graph_coordinator(), log_coordinator=self._coordinator)

    async def _append(self, row: Document) -> None:
        if not self.sender:
            raise RuntimeError("inactive event writer")
        await self.sender.append(row)

    async def __aenter__(self) -> Self:
        settings = self.settings
        if settings is None:
            return self
        if not self.contract or not self.contract.get("capture"):
            raise ValueError("active writer requires a reviewed capture catalog")
        async with AsyncExitStack() as stack:
            intake = self._client or IntakeClient(settings.base_url, settings.service_key)
            client = await stack.enter_async_context(intake)
            self.sender = Sender(settings.owner, client)
            self.handover = WriterHandover(self.sender)
            if self._logger is None:
                self._logger = MaxitorEventLogger(self.contract, self._append, self.sender.health)
                self._coordinator.add_logger(self._logger)
            else:
                self._logger.health = self.sender.health
            tasks = [asyncio.create_task(self.sender.run()), asyncio.create_task(self.sender.reporting())]
            stack.push_async_callback(_stop, tasks)
            stack.push_async_callback(self.sender.close)
            self._stack = stack.pop_all()
        return self

    async def __aexit__(self, *exc: object) -> None:
        try:
            await self._stack.aclose()
        finally:
            self.sender = None
            self.handover = None
