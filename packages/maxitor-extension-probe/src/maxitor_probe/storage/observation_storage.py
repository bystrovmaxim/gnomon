"""The login and search path belong to this one extension."""

from maxitor_probe.datamodel.probe.observation import Observation

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage


@meta(description="Private history of observed core releases")
@entities(Observation)
class ObservationStorage(PostgresStorage):
    """Append observations using the extension's own connection."""

    async def record(self, observation: Observation) -> None:
        await self._execute(
            "INSERT INTO observations (id, core_version, label, created_at, updated_at) VALUES ($1, $2, $3, $4, $5)",
            (observation.id, observation.core_version, observation.label, observation.created_at, observation.updated_at),
        )
