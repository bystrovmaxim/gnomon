# packages/maxitor/maxitor-core/maxitor/core/storage/extension_storage.py
"""Keep the owner and installer projections on different database connections."""

from typing import Any

from maxitor.core.datamodel.platform.enabled_extension import EnabledExtension
from maxitor.core.schemas import CoreSchemas, identifier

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
