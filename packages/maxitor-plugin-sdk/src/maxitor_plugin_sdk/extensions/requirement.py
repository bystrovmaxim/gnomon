# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/extensions/requirement.py
"""A plugin version's constraint on a platform extension."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Requirement:
    """A reference grants no rights and has no source to install."""

    extension: str
    versions: str
