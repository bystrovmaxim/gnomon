"""The events login owns the only durable submission queue."""

from maxitor_events.datamodel.events.event_submission import EventSubmissionCoreEntity

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage


@meta(description="PostgreSQL event submissions and durable decisions")
@entities(EventSubmissionCoreEntity)
class EventsStorage(PostgresStorage):
    """Insert once and return the winning receipt, including on a concurrent retry."""

    async def submit(self, event: EventSubmissionCoreEntity) -> EventSubmissionCoreEntity:
        await self.begin()
        try:
            await self._execute("SET LOCAL synchronous_commit = on")
            await self._execute(
                "INSERT INTO event_submissions (id, writer_key, writer_release, record, reason, created_at, updated_at)"
                " VALUES ($1, $2, $3, $4, $5, $6, $7) ON CONFLICT (id) DO NOTHING",
                (event.id, event.writer_key, event.writer_release, event.record, event.reason, event.created_at, event.updated_at),
            )
            # A fresh statement sees the winner of a concurrent insert after ON CONFLICT waits.
            row = await self._fetchrow(
                "SELECT id, writer_key, writer_release, reason FROM event_submissions WHERE id = $1", (event.id,),
            )
            receipt = EventSubmissionCoreEntity.partial(**row)
            await self.commit()
        except BaseException:
            await self.rollback()
            raise
        return receipt
