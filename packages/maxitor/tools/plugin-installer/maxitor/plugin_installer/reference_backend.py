"""Run maintenance on a reviewed release's own database login without exposing an HTTP server."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit
from uuid import UUID

from maxitor.core.plugins.storage.plugin_runtime_storage import PluginRuntimeStorage
from maxitor_plugin_sdk.references.actions.backfill_references_action import (
    BackfillReferencesAction,
    BackfillReferencesParams,
)
from maxitor_plugin_sdk.references.actions.inspect_reference_inventory_action import (
    InspectReferenceInventoryAction,
    InspectReferenceInventoryParams,
)
from maxitor_plugin_sdk.references.reference_domain_inventory import (
    ReferenceDomainInventoryParams,
    ReferenceDomainInventoryResult,
)
from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
from maxitor_plugin_sdk.references.reference_maintenance_role import ReferenceMaintenanceRole
from maxitor_plugin_sdk.references.storage.reference_maintenance_storage import MAINTENANCE, ReferenceMaintenanceStorage

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine

PRIVATE = Context(user=UserInfo(user_id="reference-maintenance", roles=(ReferenceMaintenanceRole,)))


@dataclass(frozen=True)
class ReferenceBackend:
    """Only the trusted host supplies a reviewed local inventory binding for an adopting release."""

    machine: ActionProductMachine
    runtime: PluginRuntimeStorage
    schema: str
    release: UUID
    digest: str
    inventory: Callable[[ReferenceDomainInventoryParams], Awaitable[ReferenceDomainInventoryResult]] | None = None

    def storage(self, scope: ReferenceDomainInventoryParams) -> ReferenceMaintenanceStorage:
        if scope.participant.release_id != self.release or scope.participant.digest != self.digest:
            raise ValueError("wrong maintenance release")
        path = self.runtime.env_path(self.schema)
        if path.is_symlink() or path.stat().st_mode & 0o077:
            raise ValueError("untrusted maintenance binding")
        fields = dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
        dsn = fields.get("MAXITOR_PLUGIN_DSN", "")
        user = f"plg_{self.schema}"
        if fields.get("MAXITOR_PLUGIN_SCHEMA") != self.schema or unquote(urlsplit(dsn).username or "") != user:
            raise ValueError("wrong maintenance binding")
        return ReferenceMaintenanceStorage(scope.participant, schema=self.schema, user=user, connection_params=dsn)

    async def inspect(self, scope: ReferenceDomainInventoryParams) -> ReferenceInventory:
        store = self.storage(scope)
        await store.open()
        try:
            result = await self.machine.run(PRIVATE, InspectReferenceInventoryAction(), InspectReferenceInventoryParams(
                participant=scope.participant, operation_id=scope.operation_id, epoch=scope.epoch,
            ), {MAINTENANCE: store})
            return result.inventory
        finally:
            await store.close()

    async def adopt(
        self, scope: ReferenceDomainInventoryParams, consumers: tuple[ReferenceDomainInventoryResult, ...],
        owners: tuple[ReferenceInventory, ...],
    ) -> None:
        if not self.inventory:
            raise ValueError("missing isolated domain inventory")
        domain = await self.inventory(scope)
        if domain.scope != scope:
            raise ValueError("wrong domain inventory scope")
        store = self.storage(scope)
        await store.open()
        try:
            result = await self.machine.run(PRIVATE, BackfillReferencesAction(), BackfillReferencesParams(
                domain=domain, consumers=consumers, owners=owners,
            ), {MAINTENANCE: store})
        finally:
            await store.close()
        if result.targets != len(domain.targets) or result.slots != len(domain.slots) or await self.inventory(scope) != domain:
            raise ValueError("concurrent change during reference adoption")
