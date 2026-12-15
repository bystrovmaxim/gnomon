# packages/maxitor/maxitor-core/schema/plugins/enabled_extensions_view.py
"""Core-owned view. The installer has no direct rights in the platform schema."""

from schema.platform.enabled_extensions import enabled_extensions
from sqlalchemy import select

projection = select(
    enabled_extensions.c.extension_key,
    enabled_extensions.c.package_name,
    enabled_extensions.c.version,
    enabled_extensions.c.wheel_sha256,
    enabled_extensions.c.generation,
)

VIEW = "enabled_extensions_view"
DESCRIPTION = "Activated releases visible to the installer for admission checks."
GRANTS = """REVOKE ALL ON enabled_extensions_view FROM PUBLIC, maxitor_installer, maxitor_plugin;
GRANT SELECT ON enabled_extensions_view TO maxitor_installer;"""
