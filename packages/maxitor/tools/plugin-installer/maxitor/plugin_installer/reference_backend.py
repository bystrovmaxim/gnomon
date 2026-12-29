"""Run maintenance on a reviewed release's own database login without exposing an HTTP server."""

import os
import stat
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import UUID

from maxitor.core.plugins.storage.plugin_runtime_storage import PluginRuntimeStorage
from maxitor_plugin_sdk.references.actions.backfill_references_action import (
    BackfillReferencesAction,
    BackfillReferencesParams,
)
from maxitor_plugin_sdk.references.actions.hold_reference_admission_action import (
    HoldReferenceAdmissionAction,
    HoldReferenceAdmissionParams,
)
from maxitor_plugin_sdk.references.actions.inspect_reference_inventory_action import (
    InspectReferenceInventoryAction,
    InspectReferenceInventoryParams,
)
from maxitor_plugin_sdk.references.actions.read_reference_admission_action import (
    ReadReferenceAdmissionAction,
    ReadReferenceAdmissionParams,
)
from maxitor_plugin_sdk.references.actions.resume_reference_admission_action import (
    ResumeReferenceAdmissionAction,
    ResumeReferenceAdmissionParams,
)
from maxitor_plugin_sdk.references.model.reference_admission_core_entity import ReferenceAdmissionCoreEntity
from maxitor_plugin_sdk.references.reference_domain_inventory import (
    ReferenceDomainInventoryParams,
    ReferenceDomainInventoryResult,
)
from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
from maxitor_plugin_sdk.references.reference_maintenance_role import ReferenceMaintenanceRole
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant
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
        return self.binding(scope.participant)

    def binding(self, participant: ReferenceParticipant) -> ReferenceMaintenanceStorage:
        if participant.release_id != self.release or participant.digest != self.digest:
            raise ValueError("wrong maintenance release")
        path = self.runtime.env_path(self.schema)
        if path.is_symlink() or path.stat().st_mode & 0o077:
            raise ValueError("untrusted maintenance binding")
        fields = dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
        dsn = fields.get("MAXITOR_PLUGIN_DSN", "")
        user = f"plg_{self.schema}"
        if fields.get("MAXITOR_PLUGIN_SCHEMA") != self.schema or unquote(urlsplit(dsn).username or "") != user:
            raise ValueError("wrong maintenance binding")
        return ReferenceMaintenanceStorage(participant, schema=self.schema, user=user, connection_params=dsn)

    async def gate(self, participant: ReferenceParticipant) -> ReferenceAdmissionCoreEntity:
        store = self.binding(participant)
        await store.open()
        try:
            result = await self.machine.run(PRIVATE, ReadReferenceAdmissionAction(),
                                            ReadReferenceAdmissionParams(participant=participant), {MAINTENANCE: store})
            return result.gate
        finally:
            await store.close()

    async def reserve(self, scope: ReferenceDomainInventoryParams) -> int:
        store = self.storage(scope)
        await store.open()
        try:
            result = await self.machine.run(PRIVATE, HoldReferenceAdmissionAction(), HoldReferenceAdmissionParams(
                participant=scope.participant, operation_id=scope.operation_id, epoch=scope.epoch,
            ), {MAINTENANCE: store})
            return result.epoch
        finally:
            await store.close()

    async def resume(self, scope: ReferenceDomainInventoryParams) -> None:
        store = self.storage(scope)
        await store.open()
        try:
            await self.machine.run(PRIVATE, ResumeReferenceAdmissionAction(), ResumeReferenceAdmissionParams(
                participant=scope.participant, operation_id=scope.operation_id, epoch=scope.epoch,
            ), {MAINTENANCE: store})
        finally:
            await store.close()

    def removal_directory(self) -> Path:
        """Only the installer-owned deployment directory may retain temporary hold identities."""
        directory = self.runtime.env_path(self.schema).parent
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise PermissionError("untrusted reference maintenance directory")
        return directory

    def record_hold(self, scope: ReferenceDomainInventoryParams) -> None:
        """Remember the exact expected hold before sending it, including a possible lost acknowledgement."""
        directory = self.removal_directory()
        path = directory / f".removal-{scope.operation_id}.json"
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(scope.model_dump_json().encode())
            stream.flush()
            os.fsync(stream.fileno())
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def recorded_hold(self, operation: UUID) -> ReferenceDomainInventoryParams | None:
        """Refuse an ambiguous binding or file. The participant and registry must still confirm it."""
        path = self.removal_directory() / f".removal-{operation}.json"
        try:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return None
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(descriptor)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077 or info.st_size > 4096):
                raise PermissionError("untrusted reference hold")
            scope = ReferenceDomainInventoryParams.model_validate_json(stream.read(4097))
        if (scope.operation_id != operation or scope.participant.release_id != self.release
                or scope.participant.digest != self.digest):
            raise ValueError("unverified reference hold")
        return scope

    async def observe(self, scope: ReferenceDomainInventoryParams, *, guard_pid: int | None = None) -> ReferenceInventory:
        """Preview or inspect under the core session without acquiring a conflicting lock."""
        return await self.inspect(scope, observation=True, guard_pid=guard_pid)

    async def observe_separate(
        self, party: ReferenceParticipant, operation: UUID, *, expected_epoch: int | None = None,
    ) -> tuple[int, ReferenceInventory]:
        """Only local maintenance evidence can fence a release in a different database."""
        gate = await self.gate(party)
        scope = ReferenceDomainInventoryParams(
            participant=party, operation_id=operation, epoch=gate.admission_epoch,
        )
        if expected_epoch is not None and (
            gate.state.current_state != "held" or gate.maintenance_operation_id != operation
            or gate.admission_epoch != expected_epoch
        ):
            raise ValueError("unverified local admission")
        return gate.admission_epoch, await self.inspect(scope, observation=expected_epoch is None)

    async def inspect(
        self, scope: ReferenceDomainInventoryParams, *, observation: bool = False, guard_pid: int | None = None,
    ) -> ReferenceInventory:
        store = self.storage(scope)
        await store.open()
        try:
            result = await self.machine.run(PRIVATE, InspectReferenceInventoryAction(), InspectReferenceInventoryParams(
                participant=scope.participant, operation_id=scope.operation_id, epoch=scope.epoch,
                mode=("guarded" if guard_pid is not None else "preview") if observation else "held", guard_pid=guard_pid,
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
