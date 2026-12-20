# Maxitor events extension

[Install events 1.5.0](../../docs/extensions/events/setup.md) with Maxitor 4.26.0 and SDK 2.3.0. The [operations guide](../../docs/extensions/events/operations.md) explains the two acknowledgements, recovery procedures and the local 25 events/s measurement. The [receiver example](../../docs/extensions/events/plugins.md) covers future fields and event names. Only validated plugin fields and delivery metadata enter the approved journal. Core event payloads stay out.

This optional wheel provides durable event intake and ordered delivery for Maxitor 4.26.0. An approved organization journal receives all declared plugin fields under `fields`, including those of types without ordinary offers. Core events contribute metadata only. See [a draft edit](../../docs/extensions/events/index.md#identify-an-edit-in-notes) for the writer contract and the saved result. The entry point `maxitor_events:bind` supplies private AOA actions for receipt inspection, atomic routing, delivery and manual resolution. The [plugin guide](../../docs/extensions/events/index.md) shows the recording path, example responses and failure behavior.

## Subscribe to an optional source

[Plugin passport 6](../../docs/plugins/compatibility.md#optional-event-subscriptions) lets an observer run without Notes and receive new public events when Notes becomes available. Declare the direct optional dependency and a separate `events.receives` rule. Keep the events extension mandatory. A dependency alone grants no delivery. A format 5 subscription still uses the core or a required direct plugin.

The core verifies each rule and its continuous permission in one organization. The extension stores only the authorized input for each position. Named inputs keep the fields declared by the receiver. An event-name wildcard accepts the full public input from that writer. A compatible repair keeps pending positions and their original inputs. A new permission starts at the reviewed change and never replays earlier events. Changing the rule requires a new plugin release.

The [fourth migration](src/maxitor_events/migrations/0004_optional_event_periods.sql) preserves existing required and journal positions in the private queue schema. Only the core owns permission periods. The worker checks access again for each attempt. Keep receipts and business effects together in the subscriber's own storage.

## Review the wheel

Run these commands from the repository root in the development environment.

```sh
out=$(mktemp -d)
uv build --wheel --out-dir "$out" packages/maxitor-extension-events
uv build --wheel --package maxitor --out-dir "$out"
uv run --frozen --extra dev maxitor extension check "$out"/maxitor_extension_events-*.whl --core 4.26.0 --core-wheel "$out"/maxitor-4.26.0-*.whl
```

The check reports `maxitor-extension-events id=events version=1.5.0 core=4.26.0`, the SHA-256 of the wheel, seven settings and the requests on three sockets. Compare the result with the [operator profile](../../docs/extensions/events/index.md#approve-the-extension). Review the [passport](src/maxitor_events/maxitor-extension.yaml), [graph](graph.json) and [migrations](src/maxitor_events/migrations/) before approving a profile. The [standard installer](../../docs/extensions/tutorial/index.md) provisions the private role, schema and migration ledger. The core activates the handler only for the approved extension.

## Configure writers

Give each active core process a separate owner-only service key file. The web process uses `MAXITOR_EVENTS_WEB_KEY_FILE` and receives SHA-256 verifiers for the other processes. Give the installer and runner their own key files. Configure `MAXITOR_EVENTS_CORE_URL` for the internal origin if it differs from the default `http://127.0.0.1:8020`. The [operator settings](../../specs/091-plugin-events/contracts/operations.md#operator-settings) list the key names. Plugin backends reuse their own service keys and gateway addresses.

## Start delivery

Follow the [worker instructions](../../docs/extensions/events/index.md#run-delivery) after provisioning the selected extension. Run `maxitor-core worker events` as a separate service. The worker obtains a fresh destination and scoped credential from the active core on each attempt. It leaves a failed position pending and can continue with another queue. The [recovery exercise](../../specs/091-plugin-events/quickstart.md#phase-5-delivery-and-recovery) covers a lost reply, worker restart, duplicate protection and compatible replacement.

## Check delivery health

[Organization administrators](../../docs/plugins/core-api.md#review-and-recover-an-event-subscription) can inspect a subscriber's first unresolved position. A planned change that would strand optional work keeps the current selection in place. Restore the receiver and wait for delivery. Only an administrator of that organization in a writable tab can confirm a skip after a failed send. A prior attempt may already have saved its effect. Confirmed permission loss closes the affected positions automatically and counts them separately from manual skips. Review a blocked change again after the queue clears.

Only accounts listed in `MAXITOR_EVENTS_OPERATOR_ACCOUNTS` can open the [installation diagnostics](../../docs/extensions/events/index.md#diagnose-a-writer) at `/events`. The worker reports depth, age and retry alarms independently of dispatch. A stale or failed sender has a separate process signal.

## Check the database boundary

Run `python -m pytest -c pyproject.toml -q packages/maxitor-extension-events/tests` with Docker available. The tests build the wheel, load its registered entry point and apply the [schema](schema/events/README.md) in disposable PostgreSQL 16. They cover fresh installation, staged recovery, isolation, key rotation, concurrent retries, approval periods, subscription matching, per-writer limits and rollback when a partition is missing.

## Measured capacity of the isolated stand

On 16 December 2026 the isolated stand sustained **25 input events per second** for one organization with Notes alone and with Notes plus Event Log. The [procedure and results](../../specs/091-plugin-events/quickstart.md#phase-9-run-on-16-december-2026) include the [previous run with 25 database calls](../../specs/091-plugin-events/phase-9-capacity-25-calls.json) and the [current run with 20 calls](../../specs/091-plugin-events/phase-9-capacity.json). Recheck these figures on the target installation before sizing a deployment.

The host ran Python 3.12.4 on arm64. Docker had 14 CPUs and 8.2 GB of memory. The test used PostgreSQL 16.14 on tmpfs, one SDK writer, two worker loops, ASGI intake, signed plugin adapters and a 456-byte invitation event. A synthetic action emitted the event without writing membership data. The journal run included one set of history reads per second. Each step used two seconds of warm-up and eight seconds of load. These results cover the 24-second run at 25 events/s.

| Mode | Accepted/s | Completed/s | Action p95 | SDK wait p95 | Receiver reply p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Delivery disabled | 0 | 0.000 | 1.630 ms | No sender | No receiver |
| Notes | 25 | 24.875 | 23.995 ms | 23.088 ms | 249.438 ms |
| Notes and Event Log | 25 | 49.792 | 19.424 ms | 18.932 ms | 210.743 ms |

For a new invitation reaching both receivers, intake now takes 20 database calls after warm-up. Startup, a change of UTC date or recovery may require extra partition checks. The SDK still waits up to one second for the intake reply. At 10 events/s in equivalent 24-second runs, p95 SDK wait changed from 33.044 ms to 32.653 ms. Action p95 changed from 33.866 ms to 33.410 ms.

At 30 events/s the combined queue grew, even though the core accepted all 240 events in the eight-second window. The sender keeps retrying after a confirmation timeout while it remains alive. A process exit before the database commit can still lose a fact.

The [tested profile](../../specs/091-plugin-events/contracts/operations.md#operator-settings) caps batches at 100 and each writer at 100 records/s. Keep resolved deliveries for seven full days. Warn at 10 pending copies, 30 seconds of age, three attempts or 1 MiB of unconfirmed data. The journal workload raised a depth warning at 30/s. Check whether the backlog keeps growing across samples. Write failures, refusals and rate limits raise immediate alarms. The limit test forced HTTP 429 at one event/s and confirmed recovery after a retry. These configured limits do not guarantee throughput.

The [Event Log 1.2.0 history check](../../specs/091-plugin-events/quickstart.md#event-log-120-history-check-on-17-december-2026) verified the hourly totals and three historical views at 1,000, 10,000 and 100,000 entries. The journal supplies activity bars without individual milestones. Browser timings are pending.
