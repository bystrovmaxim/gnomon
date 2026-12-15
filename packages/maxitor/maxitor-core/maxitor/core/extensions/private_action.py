# packages/maxitor/maxitor-core/maxitor/core/extensions/private_action.py
"""Explicitly mark internal actions without adding them to an HTTP registry."""

from typing import Any

from maxitor.core.extensions.core_extension_role import CoreExtensionRole

from aoa.action_machine.intents.check_roles.check_roles_intent_resolver import CheckRolesIntentResolver
from aoa.action_machine.intents.depends.depends_intent_resolver import DependsIntentResolver
from aoa.action_machine.model import BaseAction

type Action = type[BaseAction[Any, Any]]
_MARKER = "__maxitor_private_action__"


def private_action[T: Action](action: T) -> T:
    """A marker alone never grants the internal role."""
    setattr(action, _MARKER, True)
    return action


def is_private(action: type) -> bool:
    """Require a deliberate opt-in on this concrete class, independent of inheritance."""
    return vars(action).get(_MARKER) is True


def _require_private(action: Action) -> None:
    if not is_private(action) or "_role_info" not in vars(action):
        raise ValueError("expected a marked private action with an explicit role")
    if CheckRolesIntentResolver.resolve_check_roles(action) is not CoreExtensionRole:
        raise ValueError("a private read requires only CoreExtensionRole")


def private_target(dispatcher: Action) -> Action:
    """Each dispatcher includes exactly one fixed, independently protected target."""
    _require_private(dispatcher)
    included = DependsIntentResolver.resolve_include_dependency_types(dispatcher)
    if len(included) != 1 or not issubclass(included[0], BaseAction):
        raise ValueError("expected one declared private read")
    target = included[0]
    _require_private(target)
    return target
