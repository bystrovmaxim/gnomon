"""Deployment authorization for one administrator, organization and recovery operation."""

import json
import logging
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseParams
from aoa.action_machine.resources.base_storage import BaseStorage

REFERENCE_OPERATORS = "reference_operators"


@meta(description="Read the explicit organization grants for intervention in protected links")
class ReferenceOperatorStorage(BaseStorage):
    def __init__(self, entries: str) -> None:
        grants = set()
        for entry in entries.split(",") if entries.strip() else ():
            org, account, action = entry.strip().split("/")
            if action not in {"inspect", "retry", "repair"}:
                raise ValueError("invalid reference intervention")
            grants.add((UUID(org), UUID(account), action))
        self._grants = frozenset(grants)

    @classmethod
    def get_wrapper_class(cls) -> None:
        return None

    async def check_rollup_support(self) -> bool:
        return True

    def allows(self, organization: UUID, account: UUID, permission: str) -> bool:
        """A platform or service role cannot implicitly grant any intervention."""
        return (organization, account, permission) in self._grants

    def record(
        self, attempt: BaseParams, *, outcome: Literal["refused", "unavailable", "scheduled", "repaired"], reason: str,
    ) -> None:
        """Retain a scoped operational decision without copying the review, operator text or a credential."""
        scope = attempt.model_dump(mode="json", include={
            "organization", "account", "command", "installation", "operation_id", "generation", "attempt_id", "observed",
        })
        entry = dict(scope, outcome=outcome, reason=reason, recorded_at=datetime.now(UTC).isoformat())
        level = logging.WARNING if outcome in {"refused", "unavailable"} else logging.INFO
        logging.getLogger("maxitor.references.interventions").log(level, "%s", json.dumps(entry, sort_keys=True))
