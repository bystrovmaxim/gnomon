"""Run maintenance on a reviewed release's own database login without exposing an HTTP server."""

import os
import stat
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import UUID

from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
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
from aoa.action_machine.exceptions.handle_error import HandleError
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


@dataclass(frozen=True)
class RemovalReferenceHolds:
    """Private separate-store bindings selected by the installer under the registry guards."""

    operation: UUID
    bindings: tuple[tuple[ReferenceBackend, ReferenceParticipant], ...]

    def __post_init__(self) -> None:
        parties = [party for _, party in self.bindings]
        if (len({party.organization_id for party in parties}) > 1
                or len({party.installation_id for party in parties}) != len(parties)):
            raise ValueError("ambiguous admission bindings")

    async def acquire(self, *, record: bool = False) -> tuple[ReferenceDomainInventoryParams, ...]:
        """Resolve also a committed hold whose acknowledgement never arrived."""
        attempted = []
        scopes = []
        try:
            for backend, party in sorted(self.bindings, key=lambda pair: pair[1].installation_id):
                gate = await backend.gate(party)
                if gate.state.current_state != "open" or gate.maintenance_operation_id is not None:
                    raise ValueError("reference admission unavailable")
                scope = ReferenceDomainInventoryParams(
                    participant=party, operation_id=self.operation, epoch=gate.admission_epoch,
                )
                held = scope.model_copy(update={"epoch": scope.epoch + 1})
                if record:
                    backend.record_hold(held)
                attempted.append(party)
                epoch = await backend.reserve(scope)
                if epoch != held.epoch:
                    raise ValueError("unexpected hold epoch")
                scopes.append(held)
            return tuple(scopes)
        except BaseException:
            await self.recover(tuple(attempted))
            raise

    @classmethod
    async def recover_recorded(
        cls, registry: PluginRegistryStorage, separate: Mapping[UUID, ReferenceBackend], operation: UUID,
    ) -> None:
        """Recover only this removal's deployment-local holds, including a partial acquisition."""
        bindings = []
        epochs = {}
        for release, backend in separate.items():
            scope = backend.recorded_hold(operation)
            if scope is None:
                continue
            if release != scope.participant.release_id:
                raise ValueError("changed reference binding")
            bindings.append((backend, scope.participant))
            epochs[scope.participant.installation_id] = scope.epoch
        await cls(operation, tuple(bindings)).recover_from_registry(registry, expected=epochs)
        for backend, _ in bindings:
            (backend.removal_directory() / f".removal-{operation}.json").unlink(missing_ok=True)

    async def recover_from_registry(
        self, registry: PluginRegistryStorage, *, expected: Mapping[UUID, int] | None = None,
    ) -> None:
        """After a lost decision, re-read exact deployments under new guards before reopening any participant."""
        if not self.bindings:
            return
        org = self.bindings[0][1].organization_id
        keys = tuple(party.installation_id for _, party in self.bindings)
        async with registry.removal_session(org, self.operation, keys) as guarded:
            survivors = []
            async with guarded.removal_snapshot():
                for _, party in self.bindings:
                    row = await guarded.removal_installation(org, party.installation_id)
                    if (not row or row.state.current_state not in ("enabled", "disabled")
                            or row.plugin_version_id != str(party.release_id)
                            or (row.updated_at or row.created_at) != party.period):
                        continue
                    releases = await guarded.removal_releases(row.plugin_id)
                    if any(r.id == row.plugin_version_id and r.sha256 == party.digest and r.deployed_at for r in releases):
                        survivors.append(party)
            await self.recover(tuple(survivors), expected=expected)

    async def recover(
        self, survivors: tuple[ReferenceParticipant, ...], *, expected: Mapping[UUID, int] | None = None,
    ) -> None:
        """Only release verified survivors, leaving unrelated or ambiguous operations for repair."""
        failed = False
        for backend, party in sorted(self.bindings, key=lambda pair: pair[1].installation_id, reverse=True):
            if party not in survivors:
                continue
            try:
                gate = await backend.gate(party)
                if gate.state.current_state == "held" and gate.maintenance_operation_id == self.operation:
                    if expected is not None and gate.admission_epoch != expected.get(party.installation_id):
                        raise ValueError("changed hold epoch")
                    await backend.resume(ReferenceDomainInventoryParams(
                        participant=party, operation_id=self.operation, epoch=gate.admission_epoch,
                    ))
            except (OSError, ValueError, HandleError):
                failed = True
        if failed:
            raise ValueError("reference admission recovery incomplete")
