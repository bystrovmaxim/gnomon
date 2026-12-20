"""Validate the plugin's concrete AOA resource and link the registered domain actions once."""

from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import Any

from aoa.action_machine.adapters.base_route_record import extract_action_types
from aoa.action_machine.intents.connection.connection_intent_resolver import ConnectionIntentResolver
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.depends.depends_intent_resolver import DependsIntentResolver
from aoa.action_machine.model import BaseAction
from aoa.action_machine.resources.per_call_connection import ConnectionValue, PerCallConnection
from aoa.action_machine.resources.postgres import PostgresStorage
from aoa.action_machine.resources.sql.sql_storage_wrapper import SqlStorageWrapper
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from maxitor_plugin_sdk.references.actions.source_access_action import (
    SourceAccessAction,
    SourceAccessParams,
    SourceAccessResult,
)
from maxitor_plugin_sdk.references.actions.write_reference_source_action import (
    WriteReferenceSourceAction,
    WriteReferenceSourceParams,
    WriteReferenceSourceResult,
)
from maxitor_plugin_sdk.references.declarations import reference_declarations
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_recovery import ReferenceRecovery
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER, ReferenceConsumerStorage
from maxitor_plugin_sdk.references.storage.reference_consumer_storage_wrapper import CONSUMER_ENTITIES
from maxitor_plugin_sdk.references.storage.reference_gateway import REFERENCE_GATEWAY, ReferenceGateway
from maxitor_plugin_sdk.references.storage.reference_owner_storage import ReferenceOwnerStorage
from maxitor_plugin_sdk.references.storage.reference_owner_storage_wrapper import OWNER_ENTITIES


class ReferenceBindings:
    def __init__(
        self, *, passport: Mapping[str, Any], storage: PerCallConnection, storage_type: type[PostgresStorage],
        gateway: ReferenceGateway, machine: ActionProductMachine, access: Mapping[str, type[BaseAction[Any, Any]]],
        writes: Mapping[str, type[BaseAction[Any, Any]]],
    ) -> None:
        declared = reference_declarations(passport)
        expected = {use.source for use in declared.uses}
        if not expected or set(access) != expected or set(writes) != expected:
            raise ValueError("reference source access and write bindings must cover exactly the declared sources")
        wrapper = self._validate_storage(storage_type, owner=bool(declared.targets))
        for handlers, caller, request, result in (
            (access, SourceAccessAction, SourceAccessParams, SourceAccessResult),
            (writes, WriteReferenceSourceAction, WriteReferenceSourceParams, WriteReferenceSourceResult),
        ):
            for binding in handlers.values():
                if not isinstance(binding, type) or not issubclass(binding, BaseAction) or extract_action_types(binding) != (request, result):
                    raise ValueError("invalid source action contract")
                channels = ConnectionIntentResolver.resolve_connection_types_and_keys(binding)
                if list(channels) != [(wrapper, CONSUMER)]:
                    raise ValueError("source action requires the same consumer wrapper and key")
                if binding not in DependsIntentResolver.resolve_dependency_types(caller):
                    depends(binding, mode=UseCase.extend, description="Registered consumer domain action")(caller)
        self.storage = storage
        self.gateway = gateway
        self.controller = ReferenceBindingsController(targets={}, panels=(), sources=access, writes=writes, uses=declared.uses)
        self.connections: dict[str, ConnectionValue] = {CONSUMER: storage, REFERENCE_GATEWAY: gateway, BINDINGS: self.controller}
        self.recovery = ReferenceRecovery(machine, storage, gateway)

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[None]:
        """Start after pool creation and stop before the pool is closed."""
        async with self.recovery:
            yield

    @staticmethod
    def _validate_storage(storage_type: type[PostgresStorage], *, owner: bool) -> type[SqlStorageWrapper]:
        required = set(CONSUMER_ENTITIES)
        roles: list[type[PostgresStorage]] = [ReferenceConsumerStorage]
        if owner:
            required.update(OWNER_ENTITIES)
            roles.append(ReferenceOwnerStorage)
        wrapper = storage_type.get_wrapper_class()
        if (
            PostgresStorage not in storage_type.__bases__ or not wrapper or not issubclass(wrapper, SqlStorageWrapper) or SqlStorageWrapper not in wrapper.__bases__
            or wrapper.get_wrapper_class() is not wrapper
        ):
            raise ValueError("reference storage and wrapper must use direct AOA bases")
        for concrete in (storage_type, wrapper):
            inventory = getattr(concrete, "_entities_info", ())
            if not required.issubset(inventory) or len(inventory) != len(set(inventory)):
                raise ValueError("missing or duplicate reference entities")
            for role in roles:
                contract = role if concrete is storage_type else role.get_wrapper_class()
                for name, method in vars(contract).items():
                    if name.startswith("_") or name == "get_wrapper_class" or not callable(method):
                        continue
                    if getattr(concrete, name, None) is not method:
                        raise ValueError(f"missing explicit SDK binding {name}")
        return wrapper
