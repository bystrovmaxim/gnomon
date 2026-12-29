"""Read paired inspections and request separate-store maintenance explicitly."""

from __future__ import annotations

import asyncio
import os
import socket
import stat
import struct
import sys
from collections import Counter
from pathlib import Path
from typing import Annotated, Literal, cast
from uuid import UUID, uuid4

from maxitor.core.plugins.removal_progress_report import RemovalProgressReport
from maxitor.core.plugins.removal_scope_report import RemovalScopeReport
from maxitor.core.plugins.removal_scope_request import RemovalScopeRequest
from pydantic import Field, TypeAdapter

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseController

REMOVAL_INSPECTION = "removal_inspection"
REQUEST_LIMIT = 4096
RESPONSE_LIMIT = 256 * 1024
type AdmissionOperation = Literal["acquire", "recover"]
type AdmissionEpochs = tuple[tuple[UUID, int], ...]
PROGRESS_LIMIT = 64
type ProgressIds = Annotated[tuple[UUID, ...], Field(min_length=1, max_length=PROGRESS_LIMIT)]
type PrivateCommand = tuple[AdmissionOperation, RemovalScopeRequest] | tuple[Literal["progress"], UUID, UUID, ProgressIds]
PRIVATE_COMMAND = TypeAdapter(cast(type[PrivateCommand], PrivateCommand))
ADMISSION_RESPONSE = TypeAdapter(tuple[AdmissionOperation, UUID, AdmissionEpochs])
type ProgressResponse = tuple[Literal["progress"], UUID, tuple[RemovalProgressReport, ...]]
PROGRESS_RESPONSE = TypeAdapter(cast(type[ProgressResponse], ProgressResponse))


@meta(description="The paired installer can inspect the managed copies of an installation")
class RemovalInspectionController(BaseController):
    """Only a verified observation can cross the private boundary."""

    def __init__(self, address: Path | None, *, timeout: float = 5.0) -> None:
        self.address = address
        self.timeout = timeout

    @classmethod
    def get_wrapper_class(cls) -> None:
        return None

    @staticmethod
    def trusted_peer(stream: asyncio.StreamWriter) -> bool:
        """Use credentials supplied by the kernel on both supported host families."""
        connection = stream.get_extra_info("socket")
        if connection is None or connection.family != socket.AF_UNIX:
            return False
        local_credentials = getattr(socket, "LOCAL_PEERCRED", None)
        if sys.platform == "darwin" and local_credentials is not None:
            # LOCAL_PEERCRED returns xucred, beginning with version and effective uid.
            data = connection.getsockopt(0, local_credentials, 256)
            version, uid = struct.unpack_from("=II", data)
            return bool(version == 0 and uid == os.geteuid())
        peer_credentials = getattr(socket, "SO_PEERCRED", None)
        if sys.platform.startswith("linux") and peer_credentials is not None:
            data = connection.getsockopt(socket.SOL_SOCKET, peer_credentials, 12)
            _, uid, _ = struct.unpack("=iII", data)
            return bool(uid == os.geteuid())
        return False

    @staticmethod
    def check_directory(directory: Path) -> None:
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise PermissionError("inspection requires an owner-only directory")

    async def _exchange(self, data: bytes) -> bytes | None:
        """Bound both directions of each request to the paired process."""
        if self.address is None or len(data) > REQUEST_LIMIT:
            return None
        try:
            self.check_directory(self.address.parent)
            info = self.address.lstat()
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
                return None
            async with asyncio.timeout(self.timeout):
                reader, writer = await asyncio.open_unix_connection(str(self.address), limit=RESPONSE_LIMIT)
                try:
                    if not self.trusted_peer(writer):
                        return None
                    writer.write(data + b"\n")
                    await writer.drain()
                    return await reader.readuntil(b"\n")
                finally:
                    writer.close()
                    await writer.wait_closed()
        except (OSError, ValueError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            return None

    async def inspect(self, request: RemovalScopeRequest) -> RemovalScopeReport | None:
        """Treat a missing, foreign, truncated or late response as unavailable evidence."""
        data = await self._exchange(request.model_dump_json().encode())
        if not data:
            return None
        try:
            result = RemovalScopeReport.model_validate_json(data)
        except ValueError:
            return None
        selected = {item.release for item in result.releases}
        if (result.operation_id != request.operation_id or len(selected) != len(result.releases)
                or result.verified != bool(selected) or (result.verified and request.release not in selected)):
            return None
        if result.worker_ready and not result.guarded_writes:
            return result.model_copy(update={"worker_ready": False})
        return result

    async def _admission(self, operation: AdmissionOperation, request: RemovalScopeRequest) -> AdmissionEpochs | None:
        if not request.guard_pid or request.expected_epochs or not request.participants:
            return None
        data = await self._exchange(PRIVATE_COMMAND.dump_json((operation, request)))
        if not data:
            return None
        try:
            command, identity, epochs = ADMISSION_RESPONSE.validate_json(data, strict=True)
        except ValueError:
            return None
        if (command != operation or identity != request.operation_id or len(dict(epochs)) != len(epochs)
                or any(key not in request.participants or epoch < 1 for key, epoch in epochs)):
            return None
        return epochs

    async def acquire(self, request: RemovalScopeRequest) -> AdmissionEpochs | None:
        """Return the separate participants' held epochs, an empty tuple for managed only, or no proof."""
        return await self._admission("acquire", request)

    async def recover(self, request: RemovalScopeRequest) -> bool:
        """After releasing the registry session, reopen only proven survivors of this operation."""
        return await self._admission("recover", request) == ()

    async def progress(
        self, organization: UUID, installations: tuple[UUID, ...],
    ) -> dict[UUID, RemovalProgressReport]:
        """One bounded read for the visible installations. A missing or ambiguous observation stays unavailable."""
        results = {
            key: RemovalProgressReport(organization=organization, installation=key) for key in installations
        }
        if not results or len(results) > PROGRESS_LIMIT:
            return results
        operation = uuid4()
        data = await self._exchange(PRIVATE_COMMAND.dump_json(("progress", operation, organization, tuple(results))))
        if not data:
            return results
        try:
            _, identity, rows = PROGRESS_RESPONSE.validate_json(data, strict=True)
        except ValueError:
            return results
        if identity != operation:
            return results
        counts = Counter(row.installation for row in rows)
        for row in rows:
            if (row.organization == organization and row.installation in results and counts[row.installation] == 1
                    and row.available == (row.remaining_records is not None)):
                results[row.installation] = row
        return results
