# packages/maxitor/maxitor-core/maxitor/core/extensions/extension_runtime.py
"""Application-owned resources for loading a pinned core release."""

import base64
import hashlib
import json
from collections.abc import AsyncIterator, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from importlib import metadata
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from maxitor.core.datamodel.platform.enabled_extension import EnabledExtension
from maxitor.core.extensions.compatibility import installed_conflicts
from maxitor.core.extensions.registered_socket import RegisteredSocket, registered_sockets
from maxitor.core.extensions.selection import Selection
from maxitor.core.schemas import CoreSchemas
from maxitor.core.storage.deployment_guard import dedicated
from maxitor.core.storage.extension_migrations_storage import ExtensionMigrationsStorage
from maxitor.core.storage.extension_storage import core_inventory, publish
from maxitor_plugin_sdk.core_target import CoreTarget, select_core
from maxitor_plugin_sdk.extensions.lock import Lock

from aoa.action_machine.resources.postgres import PostgresPool


def _check_core(site: Path, lock: Lock) -> None:
    """Validate the installed origin and the running core's recorded files before loading extensions."""
    try:
        (build,) = metadata.distributions(name="maxitor", path=[str(site)])
        origin = json.loads(build.read_text("direct_url.json") or "{}")
        if (
            build.version != lock.core_version
            or not origin["url"].startswith("file:")
            or origin["archive_info"]["hashes"]["sha256"] != lock.core_wheel_sha256
        ):
            raise ValueError
        files = [file for file in build.files or () if file.parts[0] == "maxitor" and file.suffix != ".pyc"]
        if not files:
            raise ValueError
        for file in files:
            path = site / file
            if path.resolve() != path or not file.hash or file.hash.mode != "sha256":
                raise ValueError
            digest = base64.urlsafe_b64encode(hashlib.sha256(path.read_bytes()).digest()).decode().rstrip("=")
            if digest != file.hash.value:
                raise ValueError
    except (TypeError, KeyError, ValueError, AttributeError, OSError):
        raise ValueError(f"maxitor {lock.core_version}: installed core origin or payload mismatch") from None


class ExtensionRuntime:
    """Use the serving connection for coordination and one separate pool per private database login."""

    def __init__(self, dsn: str, schemas: CoreSchemas) -> None:
        self._dsn = dsn
        self._schemas = schemas

    def guard(self) -> AbstractAsyncContextManager[Any]:
        """Serialize selection recheck and activation with setup and competing processes."""
        return dedicated(self._dsn, exclusive=True)

    async def enabled(self, session: Any) -> tuple[EnabledExtension, ...]:
        """Read even if the operator has not configured a selection path."""
        return await core_inventory(session, self._schemas)

    def build(self, selection: Selection, lock: Lock) -> tuple[CoreTarget, Mapping[str, RegisteredSocket]]:
        """Policy and handlers belong to the running distribution."""
        selection.check_process()
        _check_core(selection.site, lock)
        return select_core(lock.core_version), registered_sockets()

    @asynccontextmanager
    async def database(
        self, identity: str, password: str
    ) -> AsyncIterator[tuple[ExtensionMigrationsStorage, PostgresPool]]:
        """Create a private pool without copying a serving login, password or search path."""
        url = urlsplit(self._dsn)
        if not url.hostname or url.scheme not in {"postgres", "postgresql"} or not url.path.strip("/"):
            raise ValueError(f"{identity}: expected a PostgreSQL host and database")
        async with PostgresPool(
            "postgresql://",
            host=url.hostname,
            port=url.port or 5432,
            database=unquote(url.path[1:]),
            user=f"ext_{identity}",
            password=password,
            min_size=1,
            max_size=4,
        ) as pool:
            storage = ExtensionMigrationsStorage(pool=pool)
            await storage.open()
            try:
                yield storage, pool
            finally:
                await storage.close()

    async def compatibility(self, session: Any, lock: Lock) -> tuple[str, ...]:
        """Reject installed plugin conflicts before importing or migrating the first extension."""
        return await installed_conflicts(session, self._schemas, lock.extensions)

    async def record(self, session: Any, lock: Lock) -> None:
        """Commit the whole deployment on the session that holds the exclusive guard."""
        await publish(session, self._schemas, lock)
