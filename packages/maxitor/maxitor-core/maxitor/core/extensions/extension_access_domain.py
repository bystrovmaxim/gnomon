# packages/maxitor/maxitor-core/maxitor/core/extensions/extension_access_domain.py
"""Host-side access decisions and their events belong to the core process."""

from maxitor.core.extensions.extension_refused_event import ExtensionRefusedEvent

from aoa.action_machine.domain import BaseDomain


class ExtensionAccessDomain(BaseDomain):
    """The authority boundary between the core and its trusted in-process extensions."""

    name = "extension_access"
    description = "Private socket connections and calls authorized by the core"
    events = (ExtensionRefusedEvent,)
