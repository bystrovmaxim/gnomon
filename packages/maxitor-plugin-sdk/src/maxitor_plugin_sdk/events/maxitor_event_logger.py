"""Fan out a typed fact without passing rendered text or action internals to delivery."""

from collections.abc import Awaitable, Callable
from typing import Any

from aoa.action_machine.logging.base_logger import BaseLogger
from maxitor_plugin_sdk.events.event_record import record
from maxitor_plugin_sdk.events.projection import Document
from maxitor_plugin_sdk.events.writer_health import WriterHealth


class MaxitorEventLogger(BaseLogger):
    """An empty subscription list receives every AOA channel and level exactly once."""

    def __init__(
        self, contract: Document, append: Callable[[Document], Awaitable[None]], health: WriterHealth | None = None,
    ) -> None:
        super().__init__()
        self.contract = contract
        self.append = append
        self.health = health or WriterHealth()

    async def write(self, scope: Any, message: str, var: Any, ctx: Any, state: Any, params: Any, indent: int) -> None:
        try:
            line = record(self.contract, var)
            if line is not None:
                await self.append(line)
        except BufferError:
            return  # Sender already raised an independent overload alarm.
        except (ValueError, TypeError, ArithmeticError, RuntimeError, OSError):
            self.health.alarm("write_failed")
