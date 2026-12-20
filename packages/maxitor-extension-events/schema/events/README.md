# Events schema

The installer owns the private schema `ext_events` and its migration ledger. The events login creates the queue tables and daily partitions. The extension uses a dedicated pool. Core web and plugin roles have no access to the private tables. The [storage resource](../../src/maxitor_events/storage/events_storage.py) exposes complete or partial model entities.

## From submission to subscriber copies

| Table | Purpose |
| --- | --- |
| [event_submissions](event_submissions.py) | Permanent id, writer release, decision and technical intake position. An older pending record retains its canonical body until recovery. |
| [event_acceptances](event_acceptances.py) | A single identity and acceptance time for each accepted id, including those with zero recipients. |
| [event_refusals](event_refusals.py) | Writer, event id and final reason, without event fields or error messages. |
| [event_rate_windows](event_rate_windows.py) | One shared one-second allowance per authenticated writer across processes. Already confirmed ids do not consume it. |
| [event_queues](event_queues.py) | One append counter per subscriber and organization across version changes. |
| [event_queue_heads](event_queue_heads.py) | The first unresolved position. A worker can claim this head independently of appends. |
| [event_deliveries](event_deliveries.py) | One immutable projection per authorized queue, plus status and scheduling fields. Journal copies carry the approval generation. Optional subscriptions carry the ID of the matching period. |
| [event_skips](event_skips.py) | Permanent decision, actor and event identity for an explicit skip of one failed position. |
| [event_writer_statuses](event_writer_statuses.py) | Latest authenticated report per writer process, including pending bytes, oldest pending time, failure counters and the current error code. |

An id lock serializes competing attempts. An acceptance and its copies share one synchronous commit. Stable subscriber ordering prevents lock inversions. An empty match leaves no stored event body. A rollback removes all new positions for the failed decision. A retry returns the saved decision when the original writer and release match.

Intake and journal summaries for manual skips use the same [allocation action](../../src/maxitor_events/actions/allocate_event_positions_action.py). It returns the updated queues and their receipt marks in subscriber order. The [storage wrapper](../../src/maxitor_events/storage/events_storage_wrapper.py) allows nested actions to append positions. The caller retains the connection and controls commit and rollback.

The core supplies `optional_period_id` for the exact optional match. It is an opaque UUID with no foreign key to the registry. Earlier deliveries, required subscriptions, core events and journal entries leave it empty. The queue stores it separately from the subscriber body. It cannot coexist with `grant_generation`. The subscriber's `enabled_since` still records the start of the installation lifetime.

The delivery partition key is the UTC acceptance date. The binding checks ownership and creates today's and tomorrow's partitions before readiness. On the first inspection of a new UTC day the intake checks both partitions again, even if the worker has been offline. Each pool remembers the checked day only after commit. A missing live partition rolls back the entire acceptance when a copy needs it. The next attempt rechecks both days and creates missing partitions before retrying the write. The [channel](channel_codes.py), [level](level_codes.py), [refusal](reason_codes.py) and [resolution](resolution_codes.py) dictionaries keep codes private to this schema.

## Delivery and retention

The [delivery action](../../src/maxitor_events/actions/deliver_events_action.py) claims a due head with `FOR UPDATE SKIP LOCKED`. Appends use a separate counter. A valid receipt resolves that position and advances the head. A failed attempt stores the next due time. If the owning transaction dies, another worker can reclaim the same position. The subscriber must handle a repeat, even if a previous delivery already committed locally.

An outstanding dispatch can have an `attempt_id`. Terminal rows must clear it. The `last_failed_delivery_at` timestamp records evidence of a failed send or a timeout. A lookup failure alone leaves it empty. The private resolution code `revoked` (“Access revoked”) requires an optional period. A partial index covers unresolved optional rows by queue, period and position.

A closed period ends its outstanding deliveries. A [manual skip](../../src/maxitor_events/actions/skip_event_action.py) records its decision, moves the head and queues any approved journal summary in one transaction. The [maintenance action](../../src/maxitor_events/actions/maintain_partitions_action.py) prepares tomorrow's partition. It rechecks every position before dropping a closed day. Count retention from the latest resolution, including a skip or the end of an eligible period. A value of zero still protects today and every unresolved day. Cleanup leaves permanent decisions and subscriber data intact.

## Upgrade and verify

Keep [0001](../../src/maxitor_events/migrations/0001_event_submissions.sql) byte for byte. [0002](../../src/maxitor_events/migrations/0002_events.sql) adds routing, dictionaries and the existing final refusals. Before readiness the core processes committed records in intake order. The transaction that finalizes each record also clears its staged body. Restarting repeats only unfinished work.

[0003](../../src/maxitor_events/migrations/0003_writer_health.sql) adds the final refusal counter and active error code to the existing writer rows. The installer preserves the first two migration digests. The status projection reads the head and aggregate depth without loading any delivery body. Recent refusal identities come from `event_refusals`.

[0004](../../src/maxitor_events/migrations/0004_optional_event_periods.sql) updates the partitioned parent so existing days and future days share the same constraints and index. It keeps the first three migration digests, positions, marks and journal generations unchanged. For pending rows with recorded attempts it copies the time of the last change only when the last outcome was `timeout`, `invalid_receipt` or `receiver_unavailable`.

The [snapshot compiler](../build.py) produces SQL offline. The [parity check](../../tests/test_schema.py) compares the packaged migrations, dictionary values and [entities](../../src/maxitor_events/datamodel/events/). The [upgrade test](../../tests/test_event_upgrade.py) uses disposable PostgreSQL instances to recover staged submissions from version 1.0.0 and to restart a failed upgrade of populated 1.4.0 queues.
