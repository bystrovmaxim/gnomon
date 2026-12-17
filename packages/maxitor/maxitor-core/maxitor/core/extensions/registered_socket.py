# packages/maxitor/maxitor-core/maxitor/core/extensions/registered_socket.py
"""Compare the fixed handlers of this build with its offline catalog."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType

from maxitor.core.actions.submit_events_action import SubmitEventsAction
from maxitor.core.extensions.enabled_plugins_action import DispatchEnabledPluginsAction
from maxitor.core.extensions.private_action import Action, private_target
from maxitor.core.extensions.version_events_action import DispatchVersionEventsAction
from maxitor_plugin_sdk.core_target import CoreTarget
from maxitor_plugin_sdk.extensions.catalog import read_catalog
from maxitor_plugin_sdk.extensions.socket_contract import SocketContract

from aoa.action_machine.intents.action_schema.action_schema_intent_resolver import ActionSchemaIntentResolver


class ServiceRight(Enum):
    """Rights of host-managed service bindings. They grant no private registry read."""
    INSPECT = "inspect"
    SKIP = "skip"
    REPORT = "report"
    DELIVER = "deliver"


@dataclass(frozen=True, slots=True)
class RegisteredSocket:
    """The policy and the concrete dispatch action for every operation on one socket."""

    contract: SocketContract
    operations: Mapping[str, Action | ServiceRight]

    def __post_init__(self) -> None:
        object.__setattr__(self, "operations", MappingProxyType(dict(self.operations)))


def registered_sockets() -> Mapping[str, RegisteredSocket]:
    """The public web facade can enter only the verified, application-local events binding."""
    return MappingProxyType(_event_sockets())


def _event_sockets() -> dict[str, RegisteredSocket]:
    entries: dict[str, tuple[str, dict[str, Action | ServiceRight]]] = {
        "events-accept": ("Submit organization events", {
            "accept": SubmitEventsAction, "inspect": ServiceRight.INSPECT,
            "skip": ServiceRight.SKIP, "report": ServiceRight.REPORT,
        }),
        "core-reads": ("Read scoped event contracts", {
            "enabled-plugins": DispatchEnabledPluginsAction, "version-events": DispatchVersionEventsAction,
        }),
        "worker": ("Deliver approved events", {"deliver": ServiceRight.DELIVER}),
    }
    return {
        name: RegisteredSocket(SocketContract(purpose, frozenset({"events"}), 1, frozenset(operations)), operations)
        for name, (purpose, operations) in entries.items()
    }


def _check_operation(right: str, dispatcher: Action) -> None:
    target = private_target(dispatcher)
    result = ActionSchemaIntentResolver.resolve_result_type(target)
    for action in (dispatcher, target):
        params = ActionSchemaIntentResolver.resolve_params_type(action)
        if params is None or params.model_fields:
            raise ValueError("a read requires empty parameters")
        if ActionSchemaIntentResolver.resolve_result_type(action) is not result:
            raise ValueError("the dispatcher must preserve the read result")
    fields = result.model_fields
    if (
        right != "version"
        or set(fields) != {"version"}
        or fields[right].annotation is not str
        or not fields[right].is_required()
    ):
        raise ValueError("expected the fixed version read with one required string")


def check_registry(target: CoreTarget, registry: Mapping[str, RegisteredSocket]) -> None:
    """Refuse missing, additional and mismatched contracts before creating any handles."""
    catalog = read_catalog(target)
    for name in sorted(set(catalog) | set(registry)):
        if name not in registry or name not in catalog or registry[name].contract != catalog[name]:
            raise ValueError(f"{name}: registered contract differs from the core catalog")
        operations = registry[name].operations
        if set(operations) != catalog[name].rights:
            raise ValueError(f"{name}: registered operations differ from the core catalog")
        for right, dispatcher in operations.items():
            try:
                fixed = _event_sockets().get(name)
                if fixed:
                    if fixed.operations.get(right) is not dispatcher or fixed.contract != registry[name].contract:
                        raise ValueError("expected the fixed events handler")
                    if name == "core-reads" and not isinstance(dispatcher, ServiceRight):
                        private_target(dispatcher)
                elif isinstance(dispatcher, ServiceRight):
                    raise ValueError("unexpected service operation")
                else:
                    _check_operation(right, dispatcher)
            except ValueError as error:
                raise ValueError(f"{name}.{right}: {error}") from None
