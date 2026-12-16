# Events schema

The [SQLAlchemy snapshot](event_submissions.py) describes the intake table in `ext_events`. The installer owns the namespace and the migration ledger. The extension role creates its table through the approved migration and uses a separate connection pool.

Each event id has one durable result. The database allocates a technical intake position, with gaps allowed on retries. A permanent refusal keeps its reason without event content. Only an accepted pending fact carries canonical JSON. Creation time belongs to the intake transaction. The source's writing time stays in the record.

The [entity](../../src/maxitor_events/datamodel/events/event_submission.py) describes the same fields. [EventsStorage](../../src/maxitor_events/storage/events_storage.py) returns a partial entity containing only the id, writer, release and nullable reason after commit.

Run [the parity check](../../tests/test_schema.py) to compare field descriptions, nullability and the packaged SQL. The [snapshot compiler](../build.py) produces the initial migration offline. Keep published migration bytes immutable when evolving this schema.
