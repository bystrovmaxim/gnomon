# packages/maxitor/maxitor-core/maxitor/core/storage/extension_storage.py
"""Keep the owner and installer projections on different database connections."""

from typing import Any
from uuid import uuid4

from maxitor.core.datamodel.platform.enabled_extension import EnabledExtension
from maxitor.core.schemas import CoreSchemas, identifier
from maxitor_plugin_sdk.extensions.lock import Lock

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage

_PUBLIC = "extension_key, package_name, version, wheel_sha256, generation"


def _projection(schemas: CoreSchemas) -> str:
    return f"SELECT {_PUBLIC} FROM {identifier(schemas.plugins)}.enabled_extensions_view ORDER BY extension_key"


async def installer_inventory(connection: Any, schemas: CoreSchemas) -> tuple[EnabledExtension, ...]:
    """Use the dedicated deployment session so selection and inventory share the same lock."""
    rows = await connection.fetch(_projection(schemas))
    return tuple(EnabledExtension.partial(**dict(row)) for row in rows)


async def core_inventory(connection: Any, schemas: CoreSchemas) -> tuple[EnabledExtension, ...]:
    """Read complete activation records on the serving process's guarded session."""
    table = f"{identifier(schemas.platform)}.enabled_extensions"
    rows = await connection.fetch(f"SELECT id, {_PUBLIC}, created_at, updated_at FROM {table} ORDER BY extension_key")
    return tuple(EnabledExtension(**dict(row)) for row in rows)


@meta(description="Activated extensions available to the serving core and the restricted installer view")
@entities(EnabledExtension)
class ExtensionStorage(PostgresStorage):
    """The installer only reads the five public fields. Full rows belong to the serving role."""

    async def installer_inventory(self, schemas: CoreSchemas) -> tuple[EnabledExtension, ...]:
        """Read under the caller's existing transaction or session."""
        return await installer_inventory(self._require_connection(), schemas)

    async def core_inventory(self, schemas: CoreSchemas) -> tuple[EnabledExtension, ...]:
        """Read full typed rows under the core login."""
        return await core_inventory(self._require_connection(), schemas)


async def publish(connection: Any, schemas: CoreSchemas, lock: Lock) -> None:
    """Persist one complete activation and its half-open history on the guarded core session."""
    namespace = identifier(schemas.platform)
    current = f"{namespace}.enabled_extensions"
    history = f"{namespace}.enabled_extension_versions"
    async with connection.transaction():
        previous = {row.extension_key: row for row in await core_inventory(connection, schemas)}
        missing = previous.keys() - {entry.id for entry in lock.extensions}
        if missing:
            raise ValueError(f"missing enabled extensions: {', '.join(sorted(missing))}")
        if not lock.extensions:
            return
        # A single instant strictly after all prior boundaries, including after a clock correction.
        when = await connection.fetchval(
            "SELECT greatest(clock_timestamp(), max(valid_from_at) + interval '1 microsecond',"
            f" max(valid_to_at) + interval '1 microsecond') FROM {history}"
        )
        for item in lock.extensions:
            old = previous.get(item.id)
            if old and old.generation == lock.generation:
                if (old.package_name, old.version, old.wheel_sha256) != (item.package, item.version, item.sha256):
                    raise ValueError(f"{item.id}: generation changed in place")
                continue
            key = old.id if old else uuid4()
            values = (
                key,
                item.id,
                item.package,
                item.version,
                item.sha256,
                lock.generation,
                old.created_at if old else when,
                when if old else None,
            )
            if old:
                await connection.execute(
                    f"UPDATE {history} SET valid_to_at = $2, closed_operation = 'activate'"
                    " WHERE id = $1 AND valid_to_at IS NULL",
                    key,
                    when,
                )
                await connection.execute(
                    f"UPDATE {current} SET version = $2, wheel_sha256 = $3, generation = $4, updated_at = $5"
                    " WHERE id = $1",
                    key,
                    item.version,
                    item.sha256,
                    lock.generation,
                    when,
                )
            else:
                await connection.execute(
                    f"INSERT INTO {current} (id, {_PUBLIC}, created_at, updated_at) VALUES ($1,$2,$3,$4,$5,$6,$7,$8)",
                    *values,
                )
            await connection.execute(
                f"INSERT INTO {history} (id, {_PUBLIC}, created_at, updated_at, valid_from_at, operation)"
                " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,'activate')",
                *values,
                when,
            )
