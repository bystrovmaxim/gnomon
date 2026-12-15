# packages/maxitor/maxitor-core/maxitor/core/extension_api/version.py
"""The one field a version read can return."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Version:
    """A release reported by the running Maxitor build."""

    version: str
