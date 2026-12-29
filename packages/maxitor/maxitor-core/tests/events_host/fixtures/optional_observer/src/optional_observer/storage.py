"""One receipt mark and one versioned counter per organization, shared by all declared sources."""

from contextlib import asynccontextmanager
from datetime import datetime
from uuid import UUID

from maxitor_plugin_sdk.core_functions import MEMBER_ORGANIZATION_SQL, change_time_sql
from maxitor_plugin_sdk.events.event_receipt_mark_core_entity import EventReceiptMarkCoreEntity
from maxitor_plugin_sdk.events.handled_event_core_entity import HandledEventCoreEntity
from maxitor_plugin_sdk.events.handled_events_storage import HandledEventsStorage
from maxitor_plugin_sdk.installation_selection_core_entity import InstallationSelectionCoreEntity
from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity, BaseDomain
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.entity import entity
from aoa.action_machine.intents.meta import meta


class ObserverDomain(BaseDomain):
    name = "optional_observer"
    description = "Organization delivery counter"
    events = ()


@entity(description="The number of distinct saved deliveries", domain=ObserverDomain)
class ObservationCountCoreEntity(BaseCoreEntity):
    organization_id: UUID = Field(description="Organization addressed by the verified credential")
    id: UUID = Field(description="One counter per organization")
    observed_count: int = Field(description="Committed deliveries across all sources")
    created_at: datetime = Field(description="First increment")
    updated_at: datetime | None = Field(description="Most recent subsequent increment")


@meta(description="Save each effect under the same transaction and mark as its receipt")
@entities(ObservationCountCoreEntity, HandledEventCoreEntity, EventReceiptMarkCoreEntity, InstallationSelectionCoreEntity)
class ObservationStorage(HandledEventsStorage):
    @asynccontextmanager
    async def write_transaction(self):
        await self.begin()
        try:
            yield
            await self.commit()
        except BaseException:
            if self._in_transaction:
                await self.rollback()
            raise

    async def increment(self, organization: UUID) -> None:
        at = await self._fetchval(change_time_sql(("observation_counts_versions",)), (str(organization),))
        await self._execute(
            """UPDATE observation_counts_versions SET valid_to_at=$2,closed_operation='Observe'
               WHERE organization_id=$1 AND id=$1 AND valid_to_at IS NULL""",
            (organization, at),
        )
        await self._execute(
            """WITH saved AS (
                 INSERT INTO observation_counts (organization_id,id,observed_count,created_at)
                 VALUES ($1,$1,1,$2)
                 ON CONFLICT (organization_id,id) DO UPDATE
                 SET observed_count=observation_counts.observed_count+1,updated_at=$2
                 RETURNING organization_id,id,observed_count,created_at,updated_at
               )
               INSERT INTO observation_counts_versions
                 (organization_id,id,observed_count,created_at,updated_at,valid_from_at,operation)
               SELECT organization_id,id,observed_count,created_at,updated_at,$2,'Observe' FROM saved""",
            (organization, at),
        )

    async def organization(self, code: str, account: str) -> UUID | None:
        result = await self._fetchval(MEMBER_ORGANIZATION_SQL, (code, account))
        return UUID(result) if result else None

    async def current(self, organization: UUID) -> ObservationCountCoreEntity | None:
        row = await self._fetchrow(
            """SELECT organization_id,id,observed_count,created_at,updated_at
               FROM observation_counts_versions WHERE organization_id=$1 AND id=$1 AND valid_to_at IS NULL""",
            (organization,),
        )
        return ObservationCountCoreEntity(**row) if row else None
