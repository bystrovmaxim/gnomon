"""Immutable owner and consumer bindings supplied by one plugin application."""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction
from aoa.action_machine.resources.base_controller import BaseController
from maxitor_plugin_sdk.references.reference_use import ReferenceUse

BINDINGS = "reference_bindings"


@meta(description="The plugin's registered access actions and internal panel templates")
class ReferenceBindingsController(BaseController):
    def __init__(
        self, *, targets: Mapping[str, type[BaseAction[Any, Any]]], panels: tuple[str, ...],
        sources: Mapping[str, type[BaseAction[Any, Any]]] | None = None,
        uses: tuple[ReferenceUse, ...] = (),
        writes: Mapping[str, type[BaseAction[Any, Any]]] | None = None,
    ) -> None:
        self.targets = MappingProxyType(dict(targets))
        self.panels = tuple(panels)
        self.sources = MappingProxyType(dict(sources or {}))
        self.uses = frozenset(uses)
        self.writes = MappingProxyType(dict(writes or {}))

    @classmethod
    def get_wrapper_class(cls) -> None:
        return None

    async def check_rollup_support(self) -> bool:
        return True
