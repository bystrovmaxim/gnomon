# Operate event delivery

[Organization events](index.md) · [Install the worker](setup.md#run-delivery) · [Review journal access](journal.md#review-incoming-access)

Start with the writer and organization. If the API has not confirmed the id, look for a refusal, rate limit or connection failure. If acceptance succeeded, check whether a receiver was eligible at the writing time. For an eligible receiver, inspect the first unresolved position. Increasing sender capacity cannot repair a subscriber.

## Reproduce the operator check

Start the [isolated example](setup.md#run-an-isolated-example). In the same shell run the following command.

```sh
uv run --extra dev python "$HOST" check --root "$RUN_DIR" --group operations
```

In `operations.json` compare `writer.expected` with `writer.actual`. A final refusal affects one id and leaves the other events in order. In `subscriber` look for the blocked position, alarms, stale decision and resumed delivery. The [exercise](../../../packages/maxitor/maxitor-core/tests/events_host/operations.py) uses independent fixtures, including a controlled failure. An administrator can diagnose delivery even without an installed journal.

## Diagnose a writer

Configure `MAXITOR_EVENTS_OPERATOR_ACCOUNTS` on the core web process as a comma-separated list of distinct account UUIDs. The empty default grants no access. An organization administrator needs a separate entry for installation diagnostics. Open **Event delivery** from the account menu or visit `/events` directly. The read-only page shows queues across organizations, unconfirmed bytes, oldest pending time, report time, failed writes, limit refusals and final refusals. The latest 50 final refusals show only the writer, id, time and reason. For example, `unknown_organization` identifies a rejected submission that never entered a subscriber queue.

The [SDK sender](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/sender.py) reports independently of normal submissions, about every 15 seconds and on failures. The server timestamps each report. After 45 seconds without a new report the operator sees **Report overdue**. Treat missing reports as unknown. The worker logs the same alarm categories and records recovery. Logs and status responses omit event bodies, private addresses and credentials.

| Signal | First check |
| --- | --- |
| Failed write or rising unconfirmed bytes | Inspect the writer's connection to the core and PostgreSQL availability. Keep the process alive for retry. |
| Limit refusal | Check batch size, sender capacity and the aggregate rate across processes using the same writer. |
| Final refusal | Match the event id to the writer's log and fix the recorded reason. Other valid events continue. |
| Pending queue with failed attempts | Check the receiver's availability and response. Other subscribers can still progress. |
| Overdue report | Check the process, its credential and the health route before trusting its last counters. |

The configured depth, age, attempt and byte thresholds are inclusive. Write failures, final refusals and limit refusals raise alarms immediately. Recovery needs fresh evidence. A successful health request alone cannot remove an outstanding delivery.

The [profile settings](setup.md#approve-the-extension) arm the local example at 10 pending positions, an oldest age of 30 seconds, three failed attempts and 1048576 unconfirmed bytes. The 100-record batch limit and 100 records per second per writer are admission limits. The SDK waits up to one second. A timeout leaves a live sender retrying its original id. Failure before the PostgreSQL intake commit can lose the event if the process exits. A successful business write alone cannot prove acceptance.

## Resolve one failed delivery

Open **Settings → Plugins → Installed** and view the receiving plugin's details. An enabled subscriber with pending deliveries shows its own queue, including the depth, oldest age, current event name, id, position, failed attempts, safe error and next retry. Status refreshes every 15 seconds while the details are open. Choose **Refresh status** to check immediately. The operator view reports service availability separately.

1. Check the blocked subscriber first. Repairing it lets the next successful attempt move the queue forward automatically.
2. If the organization chooses to give up on this event, review the organization, subscriber, position and event id in a writable administrator tab. Choose **Skip further delivery attempts**.
3. Read the warning. “The queue will continue. An attempt already sent may still finish. Changes already made will remain.” **Cancel** sends no request. Confirming saves one compliance decision for the exact position. HTTP 409 means that position changed or was already resolved. Refresh before acting again.

## When a reply is lost

A receiver must check the organization and token before touching receipts. It commits its effect and receipt, then replies with the exact id and `received: true`. A lost reply leaves the head pending. A [late retry](plugins.md#keep-retries-harmless) cannot repeat a committed effect, even after the earlier receipt was pruned.

For example, if the receiver commits position 1 but loses its reply, a matching retry lets the worker advance to position 2. A timeout, an unavailable plugin or a malformed response leaves the current position pending. The call deadline is 30 seconds. Delays start at one second and double up to one hour. Retries continue indefinitely while eligible. Other subscribers and organizations can progress independently.

The private skip operation targets one failed position and id. It records the actor and an immutable decision, advances the queue and adds one summary to an eligible journal. Retrying the same decision returns its original id. A request already sent may still finish, so skipping cannot undo its effect. A late reply cannot advance the next position. The [administrator control](#resolve-one-failed-delivery) requires a fresh, writable tab.

## Changing the installation

Disabling a plugin or withdrawing journal access closes the affected period. On restart the worker checks eligibility again before sending. Re-enabling starts a new period. Previous results remain, and old outstanding positions do not cross that boundary.

The [controlled upgrade exercise](../../../packages/maxitor/maxitor-core/tests/test_event_handover.py) uses two prepared releases. The installer pauses writes for one organization and waits for the core to confirm outstanding submissions. It checks all unresolved inputs against the target and verifies copied rows, histories and receipts before activation. A timeout, incompatible input or verification failure leaves the old version active. A confirmed writer can switch while a subscriber is offline. This exercise covers compatible fixture schemas. It does not supply a general schema migration service.

The installer uses `MAXITOR_EVENTS_DRAIN_TIMEOUT_SECONDS`, a positive number of seconds with default 60. If the old writer cannot confirm its final batch, repair connectivity, let it drain and retry the update. A different failure occurs when the replacement receiver cannot read a waiting input. Keep the old receiver processing, provide a compatible replacement, or explicitly skip the failed position after reviewing its effects. Check the active release before reopening writes. A journal replacement also needs approval of the new digest.

## Backup and recovery

Back up the core registry, the `ext_events` schema and all subscriber data, including receipt marks and historical versions, at one consistent point. Retain the corresponding release manifest, selected wheels and protected deployment files. Arrange a consistent recovery point with any external store. Isolate the restored instance, compare the acknowledged and pending ids, then resume the selected web process and worker. Missing ids can only be replayed when an authoritative copy exists. The worker creates tomorrow's UTC partition and retires a closed day only after every position is resolved and its retention interval has passed. A zero retention setting cannot remove pending work. Delivery cleanup leaves the journal's own history intact.

## What the fault exercises showed

These outcomes come from the [18 isolated exercises](../../../specs/091-plugin-events/phase-8-evidence.json). They describe the tested deployments. See the [run log](../../../specs/091-plugin-events/quickstart.md) for evidence and recovery procedures.

| Case | Interruption or change | Observed result |
| --- | --- | --- |
| 1 | Reverse an earlier action | A wildcard receiver saw both facts. The named receiver saw the original. |
| 2 | Exit after acceptance | The confirmed event kept one durable decision. |
| 3 | Roll back intake | A live sender recovered once. Killing it before confirmation lost the pending event. |
| 4 | Stop between business and intake commits | The item existed without a submission. |
| 5 | Replace the container without a writer volume | Three attempts resolved to two ordered decisions. |
| 6 | Fail a deferred commit at capacity | The writer kept its slot occupied and raised an overload alarm. |
| 7 | Throttle a writer | A second writer progressed and the first preserved order. |
| 8 | Interrupt HTTP and PostgreSQL separately | Each retry produced one decision for its id. |
| 9 | Retry after partition cleanup | Confirmed ids created no new positions. |
| 10 | Kill the worker holding the first position | The replacement retried that position, delivered it once and continued. |
| 11 | Let an old request finish after receipt cleanup | After 30.22 seconds the late request left the count and saved mark at two. |
| 12 | Stop a receiver after commit | Two attempts produced one effect. |
| 13 | Lose confirmation through cleanup | The receipt survived a 15-day clock advance. |
| 14 | Repair or skip a blocked position | Repair worked after 15 failures. Delays capped at 3600 seconds. A skip recorded one decision. |
| 15 | Race two workers | The contender waited while the first owned the position. |
| 16 | Replace a version with work in flight | Unconfirmed writes held the switch. The subscriber retained its backlog. |
| 17 | Restore from backup | One id survived, one could be replayed, and one had no recoverable copy. |
| 18 | Restart the worker independently | Web still returned HTTP 200 and the replacement resolved remaining work. |

## Read the throughput measurements

On the [16 December local run](../../../specs/091-plugin-events/phase-9-capacity.json), one organization sustained 25 input events per second with Notes alone and with Notes plus Event Log. In the latter case the worker completed 49.792 copies per second and action p95 was 19.424 ms. At 30 inputs per second pending copies rose from 12 at the midpoint to 18 at the end. A batch of 101 returned HTTP 429. A limit of 100/s does not imply delivery can keep up with that rate.

Compare `windows` at the same offered rate and duration. Look at pending copies over time, completed copies, confirmation delays and recovery after the input stops. Count each recipient separately when comparing completions with input. Recheck on the target hardware with its actual payloads. Measure [history reads](journal.md#measure-history) separately.
