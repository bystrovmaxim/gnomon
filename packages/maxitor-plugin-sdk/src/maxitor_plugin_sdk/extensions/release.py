# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/extensions/release.py
"""A deployed version, optionally accompanied by its verified core range."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Release:
    """Offline plugin checks need only an identity and a version."""

    id: str
    version: str
    core: str | None = None
