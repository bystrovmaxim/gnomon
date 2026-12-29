"""Acquire and unwind only the installation's trusted separate-store admission holds."""

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
from maxitor.plugin_installer.reference_backend import ReferenceBackend
from maxitor_plugin_sdk.references.reference_domain_inventory import ReferenceDomainInventoryParams
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant

from aoa.action_machine.exceptions.handle_error import HandleError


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
