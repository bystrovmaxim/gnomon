"""Read-only inspection and explicit separate-store maintenance for the paired core."""

from __future__ import annotations

import asyncio
import fcntl
import os
import socket
import stat
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, cast
from uuid import UUID

from maxitor.core.plugins.actions.inspect_removal_scope_action import (
    InspectRemovalScopeAction,
    InspectRemovalScopeParams,
    InspectRemovalScopeResult,
)
from maxitor.core.plugins.actions.read_removal_progress_action import (
    ReadRemovalProgressAction,
    ReadRemovalProgressParams,
    ReadRemovalProgressResult,
)
from maxitor.core.plugins.removal_inspection_controller import (
    ADMISSION_RESPONSE,
    PRIVATE_COMMAND,
    PROGRESS_LIMIT,
    PROGRESS_RESPONSE,
    REQUEST_LIMIT,
    RESPONSE_LIMIT,
    AdmissionEpochs,
    AdmissionOperation,
    RemovalInspectionController,
)
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.storage.plugin_runtime_storage import RUNTIME_CONNECTION_KEY
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY
from maxitor.plugin_installer.installer_context import INSTALLER
from maxitor.plugin_installer.reference_backend import ReferenceBackend
from maxitor.plugin_installer.removal_reference_holds import RemovalReferenceHolds
from maxitor_plugin_sdk.references.reference_domain_inventory import ReferenceDomainInventoryParams

from aoa.action_machine.exceptions.handle_error import HandleError
from aoa.action_machine.resources import Connections
from aoa.action_machine.resources.connection_scope import connection_scope
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine

type ProgressTasks = dict[tuple[UUID, UUID], asyncio.Task[ReadRemovalProgressResult]]


async def _snapshot(
    machine: ActionProductMachine, opened: Connections, params: InspectRemovalScopeParams,
    separate: Mapping[UUID, ReferenceBackend],
) -> InspectRemovalScopeResult:
    store = cast(PluginRegistryStorage, opened[REGISTRY])
    async with store.removal_snapshot():
        return await machine.run(
            INSTALLER, InspectRemovalScopeAction(), params.model_copy(update={"separate_releases": frozenset(separate)}),
            {REGISTRY: PluginRegistryStorageWrapper(store), WHEELS_CONNECTION_KEY: opened[WHEELS_CONNECTION_KEY]},
        )


async def _inspect(
    machine: ActionProductMachine, opened: Connections, connections: Mapping[str, Any], params: InspectRemovalScopeParams,
    separate: Mapping[UUID, ReferenceBackend], worker_ready: bool,
) -> InspectRemovalScopeResult:
    """An observation cannot change any gate, even when it verifies a caller's held epoch."""
    result = await _snapshot(machine, opened, params, separate)
    store = cast(PluginRegistryStorage, opened[REGISTRY])
    evidence = []
    epochs = []
    for binding in result.bindings:
        party = binding.participant
        if not binding.namespace:
            external = separate.get(party.release_id)
            if not external:
                break
            if params.guard_pid:
                await store.verify_removal_guards(params.organization, params.operation_id, params.participants, params.guard_pid)
                recorded = external.recorded_hold(params.operation_id)
                if not recorded or recorded.participant != party or recorded.epoch != binding.epoch:
                    break
            epoch, proof = await external.observe_separate(
                party, params.operation_id, expected_epoch=binding.epoch or None,
            )
            if params.guard_pid:
                await store.verify_removal_guards(params.organization, params.operation_id, params.participants, params.guard_pid)
        else:
            if RUNTIME_CONNECTION_KEY not in connections or party.release_id in separate:
                break
            backend = ReferenceBackend(
                machine, connections[RUNTIME_CONNECTION_KEY], binding.namespace, party.release_id, party.digest,
            )
            epoch = binding.epoch
            scope = ReferenceDomainInventoryParams(participant=party, operation_id=params.operation_id, epoch=epoch)
            proof = await backend.observe(scope, guard_pid=params.guard_pid)
        evidence.append(proof)
        epochs.append((party.installation_id, epoch))
    complete = len(evidence) == len(params.participants)
    return result.model_copy(update={
        "inventories": tuple(evidence) if complete else (), "epochs": tuple(epochs) if complete else (),
        "worker_ready": worker_ready and result.verified and result.guarded_writes and complete,
    })


async def _acquire(
    machine: ActionProductMachine, opened: Connections, params: InspectRemovalScopeParams,
    separate: Mapping[UUID, ReferenceBackend],
) -> AdmissionEpochs:
    """Only a live core holding the organization and participant keys may request local holds."""
    if not params.guard_pid:
        raise ValueError("missing admission caller")
    store = cast(PluginRegistryStorage, opened[REGISTRY])
    guards = (params.organization, params.operation_id, params.participants, params.guard_pid)
    await store.verify_removal_guards(*guards)
    # Resolve placements as a preview. Final inspection must supply the epochs acquired below.
    result = await _snapshot(machine, opened, params.model_copy(update={"guard_pid": None}), separate)
    if (not result.verified or not result.guarded_writes or result.operation_id != params.operation_id
            or len(result.bindings) != len(params.participants)
            or {b.participant.installation_id for b in result.bindings} != set(params.participants)):
        raise ValueError("unverified reference participants")
    bindings = []
    for binding in result.bindings:
        party = binding.participant
        if binding.namespace:
            continue
        backend = separate.get(party.release_id)
        if (not backend or party.organization_id != params.organization
                or backend.release != party.release_id or backend.digest != party.digest):
            raise ValueError("unavailable separate reference store")
        bindings.append((backend, party))
    if not bindings:
        return ()
    holds = RemovalReferenceHolds(params.operation_id, tuple(bindings))
    await store.verify_removal_guards(*guards)
    scopes = await holds.acquire(record=True)
    await store.verify_removal_guards(*guards)
    return tuple((scope.participant.installation_id, scope.epoch) for scope in scopes)


async def _recover_interrupted(
    connections: Mapping[str, Any], separate: Mapping[UUID, ReferenceBackend],
) -> None:
    """Retry interrupted holds independently of review requests, including on installer restart."""
    while True:
        operations = set()
        for backend in separate.values():
            try:
                for path in backend.removal_directory().glob(".removal-*.json"):
                    operations.add(UUID(path.stem.removeprefix(".removal-")))
            except (OSError, ValueError):
                continue
        for operation in operations:
            try:
                async with asyncio.timeout(5), connection_scope({REGISTRY: connections[REGISTRY]}) as opened:
                    if opened:
                        await RemovalReferenceHolds.recover_recorded(
                            cast(PluginRegistryStorage, opened[REGISTRY]), separate, operation,
                        )
            except (OSError, ValueError, HandleError):
                continue
        await asyncio.sleep(60)


async def _read_progress(
    machine: ActionProductMachine, connections: Mapping[str, Any], params: ReadRemovalProgressParams,
    pending: ProgressTasks, capacity: asyncio.Semaphore,
) -> ReadRemovalProgressResult:
    """Keep the deadline, consistent snapshot and failure isolated to this one installation."""
    bindings = {key: connections[key] for key in (REGISTRY, WHEELS_CONNECTION_KEY)}
    try:
        async with asyncio.timeout(4), capacity, connection_scope(bindings) as opened:
            if opened is None:
                raise ValueError("missing installer bindings")
            store = cast(PluginRegistryStorage, opened[REGISTRY])
            async with store.removal_snapshot():
                result = await machine.run(
                    INSTALLER, ReadRemovalProgressAction(), params,
                    {REGISTRY: PluginRegistryStorageWrapper(store), WHEELS_CONNECTION_KEY: opened[WHEELS_CONNECTION_KEY]},
                )
                if (result.organization, result.installation) != (params.organization, params.installation):
                    raise ValueError("stale progress observation")
                return result
    except Exception:
        return ReadRemovalProgressResult(organization=params.organization, installation=params.installation)
    finally:
        pending.pop((params.organization, params.installation), None)


async def _progress(
    machine: ActionProductMachine, connections: Mapping[str, Any], organization: UUID, installations: tuple[UUID, ...],
    pending: ProgressTasks, capacity: asyncio.Semaphore,
) -> tuple[ReadRemovalProgressResult, ...]:
    """Share in-flight reads across overlapping lists. No result survives its snapshot."""
    if len(set(installations)) != len(installations):
        raise ValueError("duplicate progress installation")
    tasks = []
    for installation in installations:
        key = (organization, installation)
        if key not in pending and len(pending) < 2 * PROGRESS_LIMIT:
            params = ReadRemovalProgressParams(organization=organization, installation=installation)
            pending[key] = asyncio.create_task(_read_progress(machine, connections, params, pending, capacity))
        if key in pending:
            tasks.append(asyncio.shield(pending[key]))
    return tuple(await asyncio.gather(*tasks))


async def _dispatch(
    data: bytes, machine: ActionProductMachine, connections: Mapping[str, Any],
    separate: Mapping[UUID, ReferenceBackend], worker_ready: bool,
    capacity: asyncio.Semaphore, pending: ProgressTasks, progress_capacity: asyncio.Semaphore,
) -> bytes:
    """Keep control commands distinct from the original read-only request schema."""
    operation: AdmissionOperation | None = None
    if data.startswith(b"["):
        command = PRIVATE_COMMAND.validate_json(data, strict=True)
        if command[0] == "progress":
            _, identity, organization, installations = command
            rows = await _progress(machine, connections, organization, installations, pending, progress_capacity)
            return PROGRESS_RESPONSE.dump_json(("progress", identity, rows))
        operation, request = command
        params = InspectRemovalScopeParams.model_validate(request.model_dump())
        if (not params.guard_pid or params.expected_epochs or not params.participants
                or len(set(params.participants)) != len(params.participants)):
            raise ValueError("invalid maintenance request")
    else:
        params = InspectRemovalScopeParams.model_validate_json(data)
    if params.accepted or params.separate_releases or (operation == "acquire" and not worker_ready):
        raise ValueError("unsupported maintenance request")
    bindings = {key: connections[key] for key in (REGISTRY, WHEELS_CONNECTION_KEY)}
    async with capacity, connection_scope(bindings) as opened:
        if opened is None:
            raise ValueError("missing installer bindings")
        if operation is None:
            result = await _inspect(machine, opened, connections, params, separate, worker_ready)
            return result.model_dump_json().encode()
        epochs: AdmissionEpochs = ()
        if operation == "acquire":
            epochs = await _acquire(machine, opened, params, separate)
        else:
            await RemovalReferenceHolds.recover_recorded(
                cast(PluginRegistryStorage, opened[REGISTRY]), separate, params.operation_id,
            )
        return ADMISSION_RESPONSE.dump_json((operation, params.operation_id, epochs))


def _clear_stale_socket(address: Path) -> None:
    if address.exists() or address.is_symlink():
        info = address.lstat()
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid():
            raise PermissionError("inspection path is occupied")
        # A crashed installer can leave an inode but cannot keep the exclusive lock.
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.1)
            try:
                probe.connect(str(address))
            except ConnectionRefusedError:
                address.unlink()
            else:
                raise FileExistsError("inspection socket already in use")


@asynccontextmanager
async def removal_listener(
    address: Path | None, machine: ActionProductMachine, connections: Mapping[str, Any],
    *, separate: Mapping[UUID, ReferenceBackend] | None = None, worker_ready: bool | asyncio.Event = False,
) -> AsyncIterator[None]:
    """Start one listener for an explicitly paired host directory. No plugin receives this path."""
    if address is None:
        yield
        return
    address.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    RemovalInspectionController.check_directory(address.parent)
    active: set[asyncio.Task[Any]] = set()
    capacity = asyncio.Semaphore(2)
    pending: ProgressTasks = {}
    progress_capacity = asyncio.Semaphore(2)
    external = dict(separate or {})

    async def respond(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        if task is not None:
            active.add(task)
        try:
            async with asyncio.timeout(5):
                if not RemovalInspectionController.trusted_peer(writer):
                    return
                data = await reader.readuntil(b"\n")
                ready = worker_ready.is_set() if isinstance(worker_ready, asyncio.Event) else worker_ready
                reply = await _dispatch(data, machine, connections, external, ready, capacity, pending, progress_capacity)
                if len(reply) <= RESPONSE_LIMIT:
                    writer.write(reply + b"\n")
                    await writer.drain()
        except (OSError, ValueError, HandleError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            return
        finally:
            writer.close()
            if task is not None:
                active.discard(task)

    lock = os.open(address.with_suffix(".lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _clear_stale_socket(address)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(address))
            inode = address.lstat().st_ino
            try:
                address.chmod(0o600)
                server = await asyncio.start_unix_server(respond, sock=listener, limit=REQUEST_LIMIT, backlog=16)
                async with server:
                    if external:
                        active.add(asyncio.create_task(_recover_interrupted(connections, external)))
                    yield
            finally:
                running = (*active, *pending.values())
                for task in running:
                    task.cancel()
                await asyncio.gather(*running, return_exceptions=True)
                if address.exists() and address.lstat().st_ino == inode:
                    address.unlink()
    finally:
        os.close(lock)
