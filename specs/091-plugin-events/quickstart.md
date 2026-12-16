# Validate plugin event delivery

[Plan](plan.md) · [Guide draft](events-guide.md) · [Success criteria](spec.md#measurable-outcomes)

This is the acceptance runbook for implementation. The baseline inspection and offline event comparison are available in phase 1. Phase 2 adds the format 2 core, SDK 2 and `--event-catalog`. The `events_host` driver, worker, example releases and stand catalog follow in later phases. No production server, shared database or existing installation participates. Run fault and load exercises only in a disposable isolated environment.

## Inspect the baseline

From the repository root these commands only read tracked files.

```sh
git grep -n '@emits(Item' -- packages/maxitor-plugin-template/src/maxitor_notes/actions
git grep -n 'InvitationAcceptedEvent(' -- packages/maxitor/maxitor-core/maxitor/core/actions
git show a8c282dd:packages/maxitor/maxitor-core/maxitor/core/extension-sockets.yaml
```

At `a8c282dd` the first two queries locate the creation, rename and invitation acceptance sites. The third returns `format: 1` and `sockets: {}`. The ordinary core has no production socket at this baseline.

## Check the public contract offline

The [SDK comparison tests](../../packages/maxitor-plugin-sdk/tests/test_event_compatibility.py) use example releases of the core and a plugin. The [packaging checks](../../tests/packaging/test_event_contracts.py) start each exporter twice in separate processes, inspect real wheels built from source archives and validate a graph in a base installation without the SDK.

```sh
uv run --extra dev pytest --import-mode=importlib -q \
  tests/scripts/test_schema_copies.py tests/scripts/test_graph_files.py \
  packages/maxitor-plugin-sdk/tests/test_event_compatibility.py \
  packages/maxitor/core/graph_compare/tests/test_graph_compare.py \
  tests/packaging/test_event_contracts.py
```

The phase 1 run compared the serialized Notes `ItemRenamedEvent` in two test releases. Adding the optional integer `revision` to 1.1.0 yielded `event_refusals(...) == ()`. A named 1.0.0 receiver saw `item_id`, `old_title` and `new_title`. Selecting `events: any` also preserved `revision: 7`. Removing `old_title` from 1.1.0 produced `event_contract` and named the field and both versions. The example leaves the actual Notes model unchanged.

The 4.22.1 core wheel lists 23 organization event types and the 0.18.1 Notes wheel lists two. Both report `capture: false` and zero public offers. Five isolated defects exercised lost field detection, validation before narrowing, reference comparison, invalid subscription sources and loss of an offered pair. Each affected only its corresponding test cases. The acceptance exercises below depend on later phases.

## Phase 2 offline review

With Maxitor 4.23.0 and SDK 2.0.0 installed, run the following from the repository root.

```bash
maxitor plugin check packages/maxitor-plugin-template --core 4.23.0
python -m pytest -q packages/maxitor/maxitor-core/tests/test_event_admission.py
python packages/maxitor/maxitor-core/tests/event_registry_postgres.py
```

The first command prints `the plugin fits maxitor 4.23.0`. The author and installer tests use a [separate writer and observer fixture](../../packages/maxitor/maxitor-core/tests/test_event_admission.py) with ordinary `business/info` delivery declarations. The [catalog guide](../../packages/maxitor-plugin-sdk/README.md#checking-event-subscriptions) shows the same inputs. The observer passes with `events=1.0.0` and reports `extension_range` with `events=2.0.0`. An indirect writer, an unknown event, a stale digest and an action with the wrong input all fail review. The PostgreSQL fixture checks both installation paths, privileges, rollback and the single open journal approval.

The built core wheel contains 23 organization event types and one public `InvitationAcceptedEvent` offer. Notes 0.19.0 retains format 3 and two unoffered types. The original Notes 0.18.0 wheel passes as a legacy release without capture. A 4.22.0 core wheel exits 1 with `passport must be format 2`. At the end of phase 2 both packages reported `capture: false`. Phase 3 enables the recording capability. Approval controls and the Event Log page follow the delivery work.

## Phase 3 writer recovery

Run these commands from the repository root. Use separate interpreters to isolate the AOA graphs. The extension tests build its wheel and start a disposable PostgreSQL 16 container with a random loopback port and credentials, then remove it. They use no existing database.

```bash
python -m pytest -c pyproject.toml -q packages/maxitor-plugin-sdk/tests/test_event_{logger,sender}.py
python -m pytest -c pyproject.toml -q packages/maxitor/maxitor-core/tests/test_event_{processes,intake}.py
python -m pytest -c pyproject.toml -q packages/maxitor-extension-events/tests
python -m pytest -c pyproject.toml -q packages/maxitor-plugin-template/tests/test_event_recording.py
```

The [Notes exercise](../../packages/maxitor-plugin-template/tests/test_event_recording.py) uses a test HTTP service. Create Payments, rename it to Billing, repeat Billing and restore Payments. Expect `ItemAddedEvent` followed by two distinct `ItemRenamedEvent` submissions. The repeated title produces no event. These Notes submissions contain metadata only. The core offers the reviewed fields of `InvitationAcceptedEvent`.

**Before confirmation.** [Notes storage](../../packages/maxitor-plugin-template/src/maxitor_notes/storage/notes_storage.py) commits the item before the [action](../../packages/maxitor-plugin-template/src/maxitor_notes/actions/rename_item_action.py) calls `await box.info`. Interrupting that call before submission leaves the item with no recoverable event. The [SDK exercises](../../packages/maxitor-plugin-sdk/tests/test_event_sender.py) withhold replies. After one second by default, the logger signals uncertainty and releases the action. Only the live process can retry a request that has yet to reach PostgreSQL. A completed business change is independent of that result.

**After commit.** The [PostgreSQL exercise](../../packages/maxitor-extension-events/tests/test_postgres_intake.py) submits three records to the actual core API. Expect `accepted`, `refused` with `unknown_organization`, then `accepted`. The middle row has no body. After service restart and concurrent retries the same three decisions remain. Four concurrent first attempts with the same new id store a single row. A deferred error at commit returns HTTP 503, leaves no receipt and permits a later retry.

A writer can confirm Atlas while later Birch requests remain. The proof requires the same live process generation, writer, organization and switch attempt. A lost request prevents certification. The controlled handover exercise below covers the installer. Check [writer health](#phase-6-access-and-diagnostics) even when submissions fail.

## Phase 4 routing and recovery

Use the [wheel review](../../packages/maxitor-extension-events/README.md) and [operator example](../../docs/extensions/events/index.md#approve-the-extension) for version 1.3.0. The extension test command above also runs the phase 4 scenarios. Run the core authority checks in a separate interpreter.

```bash
python -m pytest -c pyproject.toml -q packages/maxitor/maxitor-core/tests/test_{events_binding,events_schema,event_writer_access}.py
python packages/maxitor/maxitor-core/tests/event_registry_postgres.py
```

The [acceptance test](../../packages/maxitor-extension-events/tests/test_event_acceptance.py) verifies that a duplicate mixed batch consumes only two positions per subscriber. Detaching today's partition causes a 503 and leaves both counters unchanged. The [period tests](../../packages/maxitor-extension-events/tests/test_event_periods.py) cover simultaneous readers, exclusive transitions, version continuity, gaps and a changing subscriber set within a batch. The [journal checks](../../packages/maxitor-extension-events/tests/test_journal_details.py) use fixture offers for Notes and a core event with its own organization. Neither a delivery worker nor a running demonstration plugin is required.

## Phase 5 delivery and recovery

Run these groups from the repository root with the development environment active, Docker available and a shell that supports brace expansion. The groups use separate Python processes. The PostgreSQL fixtures create temporary databases. No running Maxitor installation is required.

```bash
python -m pytest -c pyproject.toml -q packages/maxitor-plugin-sdk/tests/test_{handled_events,event_sender}.py
python -m pytest -c pyproject.toml -q packages/maxitor/maxitor-core/tests/test_event_{delivery,delivery_access,handover,worker_launch}.py
python -m pytest -c pyproject.toml -q packages/maxitor-extension-events/tests/test_{delivery_worker,delivery_token,skip_event,event_retention}.py
```

1. In the [delivery exercise](../../packages/maxitor/maxitor-core/tests/test_event_delivery.py) both Atlas subscribers commit the first result and lose the reply. Birch reaches position 3 independently. After eight simulated days, two workers retry the original ids. Each of the four queues produces exactly `[1, 2, 3]` in order. One receiver uses the SDK transaction in PostgreSQL and the other uses a private SQLite database.
2. In the [worker exercise](../../packages/maxitor/maxitor-core/tests/test_event_worker_launch.py) a changed generation stops the process and releases the current position. A mismatched ledger blocks startup. See the [worker configuration](../../docs/extensions/events/index.md#run-delivery).
3. In the [handover exercise](../../packages/maxitor/maxitor-core/tests/test_event_handover.py) a release dropping renames is refused with two outstanding renames, then with one. A compatible fix preserves the remaining work and subscriber receipts. A confirmation timeout resumes the original installation. A confirmed writer may switch while the subscriber is offline.
4. The [skip exercise](../../packages/maxitor-extension-events/tests/test_skip_event.py) repeats an exact administrative request after losing its reply. Check for one decision and one journal fact with the same id. A changed target and a late reply leave the next position untouched. The [retention exercise](../../packages/maxitor-extension-events/tests/test_event_retention.py) keeps days with outstanding positions, including at zero retention.

## Phase 6 access and diagnostics

Run these checks from the repository root with the development environment active. PostgreSQL exercises use disposable instances. The web tests simulate the real presence messages in Node.

```sh
core=packages/maxitor/maxitor-core
python -m pytest -c pyproject.toml -q "$core/tests/test_event_preview.py" "$core/tests/test_journal_grants.py" "$core/tests/test_event_operations.py"
python "$core/tests/event_registry_postgres.py"
python -m pytest -c pyproject.toml -q packages/maxitor-plugin-sdk/tests/test_event_health.py
python -m pytest -c pyproject.toml -q packages/maxitor/core/graph_map/tests/test_event_references.py
python -m pytest -c pyproject.toml -q packages/maxitor/maxitor-web/tests/test_duckdb_event_references.py
(cd "$core/web" && node --experimental-strip-types --test tests/event-access.test.ts tests/event-status.test.ts tests/presence-tabs.test.ts)
```

1. Compare an administrator's [queue status](../../docs/extensions/events/index.md#resolve-one-failed-delivery) with the read-only account menu entry for an explicitly allowed operator. A disabled extension answers `{"available":false,"queues":[],"sources":[],"journal":false,"thresholds":{}}` on the organization route. An unlisted account receives HTTP 404 on the installation route.
2. Fail the first of two deliveries and restore its receiver. Verify that position 2 becomes the head and the warning clears. In another run cancel the decision, then confirm position 1. Repeat the same browser request and expect 409. Check for one compliance fact.
3. Submit an invalid record between two valid ones. Only the operator should see the rejected id and reason. Stop the sender reports and check the stale warning after 45 seconds. Resume healthy reports.
4. Review and cancel a journal grant. Try a different tab, installation and digest before approving the current plan. After withdrawal test an old proof, reconnect a follower and check that a late card from the previous view disappears. Repeat after a failed withdrawal and verify that no invalidation was sent.

The following installation walkthrough is for the later end-to-end stand.

## Prepare the isolated installation

Use a disposable Linux test host with Docker, Python 3.12, uv, Node 22+, a checkout with the pinned submodule and the locked frontend dependencies. The driver will build digest-checked wheels, create stand-only credentials, provision PostgreSQL 16 with private schemas, prepare profiles and configure two synthetic organizations, Atlas and Birch. Its data root and credentials belong exclusively to that run. Reject external database addresses, shared volumes, an existing deployment or missing ownership markers before any destructive exercise. Never print secrets.

```sh
export RUN_DIR="$(mktemp -d)"
export HOST=packages/maxitor/maxitor-core/tests/events_host/stand.py
uv run --extra dev python "$HOST" prepare --root "$RUN_DIR"
export CORE_VERSION="$(cat "$RUN_DIR/core-version")"
export PATH="$RUN_DIR/host/bin:$PATH"
maxitor extension check "$RUN_DIR/wheels/maxitor_extension_events-1.3.0-py3-none-any.whl" --core "$CORE_VERSION"
maxitor plugin check packages/maxitor-plugin-template --core "$CORE_VERSION" --extension events=1.3.0 --event-catalog "$RUN_DIR/catalog.json"
maxitor plugin check packages/maxitor-plugin-event-log --core "$CORE_VERSION" --extension events=1.3.0 --event-catalog "$RUN_DIR/catalog.json"
```

Expect all three checks to accept the selected releases. The host wrapper runs commands in the isolated installation as the proper service account. The generated complete profile includes the actual manifest and wheel hashes. Setup prepares the selection. The driver starts the core and waits for activation before starting the supervised `maxitor-core worker events` process.

```sh
uv run --extra dev python "$HOST" run --root "$RUN_DIR" -- maxitor setup --profile "$RUN_DIR/events.yaml"
uv run --extra dev python "$HOST" start --root "$RUN_DIR"
uv run --extra dev python "$HOST" check --root "$RUN_DIR" --group admission
```

The admission group uses separate fresh, baseline-upgrade and no-extension fixtures.

- Offer both SDK majors to the resolver. Verify the original Maxitor 4.22.0 core and plugin tools select SDK 1.x. Prepare the baseline with those tools. Select a replacement core with [passport format 2](contracts/declarations.md#core-passport) for the upgrade. Compare `GET /api/v1/core/passport` against the installed file and verified wheel, including `events.sends` and the release version from package metadata. Repeat without delivery.
- Exercise `maxitor plugin check` and `maxitor extension check` with matching installed targets and explicit `--core-wheel` inputs. Expect exit 1 for a format 1 target, including an explicit wheel beside a valid installed build. Confirm setup refuses a pinned format 1 wheel before provisioning and leaves the selected and running releases and data intact.
- Check [plugin SDK compatibility](contracts/declarations.md#plugin-sdk-compatibility) on Maxitor 4.23.0. Expect `sdk: 2` and `plugin_sdk_majors: [1, 2]` in the file and API. Run the unchanged Notes 0.18.0 wheel with SDK 1.x and a distinct SDK 2.x subscriber together. Verify the actual SDK in each backend and the core. Reject mismatched wheel metadata, unsupported majors and format 5 with SDK 1.x. Verify format 5 with SDK 2.x and the required extension.

Compare offline snapshot SQL, models, effective grants, ledgers and contracts. Verify plain Maxitor and the historical Notes version without delivery. Deny the new Notes release with a missing or incompatible extension. Repeat with a missing approved socket right and a forged receiver declaration. Ensure no partial deployment. Exercise release changes, wildcard warnings and overlapping subscriptions in both orders. Check that a disabled dependency, wrong audience, wrong organization, expired credential or exchanged delivery role cannot gain access.

For the [history index](data-model.md#plugin-results), compare offline SQL and the PostgreSQL catalog. Inspect new Notes and Event Log schemas both on a fresh installation and after upgrading the baseline. In the fixture without delivery, provision the pinned pre-change Notes wheel with the new installer. Look for `<table>_versions_from` on each newly created history table. Verify a single non-unique B-tree on `(organization_id, valid_from_at)` in that order, with a comment and no predicate. Confirm the existing partial index on open versions remains. Verify that the declared `(organization_id, queue_position)` index belongs to `event_log_entries`. Mechanics tables receive no history index. Reuse the deployed version in a second organization and verify unchanged index counts, prior schema and saved history.

## Inspect the organization journal

For the two example packages alone, run these commands at the root. The backend suites use disposable local PostgreSQL containers. They leave existing installations alone.

```sh
uv run --extra dev pytest packages/maxitor-plugin-template/tests/test_item_events.py packages/maxitor-plugin-template/tests/test_invitation_receiver.py
uv run --extra dev pytest packages/maxitor-plugin-event-log/tests
node --experimental-strip-types --test packages/maxitor-plugin-event-log/web/tests/event-history.test.ts
```

The [sequence test](../../packages/maxitor-plugin-event-log/tests/test_event_sequence.py) runs the packaged extension with a real queue. It captures worker requests at the HTTP boundary and sends the same envelopes to the plugin adapter with signed fixture credentials. The [journal guide](../../docs/extensions/events/index.md#read-a-saved-event-on-now) describes the corresponding UI steps.

Verify the core-only installation without Notes separately. Decline the journal grant in Birch.

**Four events on Now.** In a fresh Atlas fixture, enable Notes and the task source, prepare a synthetic invitation and finish setup before granting Event Log access. Approve the reviewed journal release and check scope, coverage and the empty journal. Compare the entire journal against the four typed source ids. Any extra entry fails this fixture. Keep every entry visible.

Run each step through the example driver, waiting for its saved result. Use an authenticated writable tab for item actions and a synthetic invitation. Retain the creator's `item_id` and `changed_at` for the rename. Save the second point's address before the third command.

```sh
uv run --extra dev python "$HOST" example --root "$RUN_DIR" --organization atlas --accept-invitation
uv run --extra dev python "$HOST" example --root "$RUN_DIR" --organization atlas --add Payments
uv run --extra dev python "$HOST" example --root "$RUN_DIR" --organization atlas --rename-last Billing
uv run --extra dev python "$HOST" example --root "$RUN_DIR" --organization atlas --close-task
```

The item actions use `POST /p/notes/api/atlas/items` with `{"title":"Payments"}` and `PATCH` on that address with the returned item id, `title` set to Billing and `base_moment` set to the previous change time. The last command closes a task in the already enabled plugin. The event has no ordinary public offer. Event Log needs no new dependency. No direct database writes or new Notes buttons are needed.

| Point, newest first | Source | Visible detail | Entries through this point |
| --- | --- | --- | --- |
| Task closed | Example plugin | Event metadata | 4 |
| Item renamed | Notes | Payments → Billing | 3 |
| Item added | Notes | Payments | 2 |
| Invitation accepted | Core | Event metadata | 1 |

Compare the four saved ids, milestone ids, cards and four additions across zoom widths. Open the second chronological point, reload its two-row view and return to four rows at Now. Measure five seconds from the **subscriber's commit** to visible rows and history. Record delivery latency separately. A no-op rename or repeated delivery adds no point. A separately emitted rejection, edit or reversal gets its own point. Check literal markup, loading, empty state, failure and Retry.

**A plugin joins later.** The `journal` group also runs a separate fixture with Event Log already active. Install the task source or re-enable a disabled installation. Wait for the core's `PluginInstalledEvent` or `PluginEnabledEvent`, respectively. Close a task and verify that its event also appears under the original journal grant without changing dependencies. Match all eligible source ids to rows, points and cards exactly once. The number of entries depends on the events emitted during setup.

```sh
uv run --extra dev python "$HOST" check --root "$RUN_DIR" --group examples
uv run --extra dev python "$HOST" check --root "$RUN_DIR" --group journal
uv run --extra dev python "$HOST" check --root "$RUN_DIR" --group operations
```

- **Journal.** Check core, every enabled plugin, a writer with no public offers, a storage-free writer, new types, multiple channels, near-coincident times and a range endpoint. Surface a coverage gap on an older writer. Verify denial in Birch, for ordinary subscribers and non-administrators and after revocation, including cached rows, tree, page, counts, points and cards. Test revocation during a pending delivery, reapproval without backfill, compatible handover and the absence of recursive telemetry.
- **History.** Delay the rename as in the [worked example](events-guide.md#what-you-can-see-and-undo). At 14:03:24 expect two rows before and after the delayed delivery. A new rename back to Payments produces a fifth fact. Viewing an earlier moment changes neither Notes nor the delivery cursor.
- **Examples.** In a separate fixture start `events` without a subscriber list. Send one core acceptance twice after a lost reply, then another distinct acceptance. Notes counts 1, 1, 2 in Atlas and 0 in Birch. The authorized journal saves two invitation metadata entries without invitee data. Verify three deliveries to a continuously enabled subscriber and two to the newly enabled one, including the exact start. In a separate check disable one and send a new event. Only the remaining ordinary subscriber qualifies. Verify the separate journal decision without restarting `events`. Test a database-free receiver with durable duplicate protection and no version schema, login or DSN.
- **Shared receiver.** Use a separate observer fixture with exactly two subscriptions to Notes on business/info. Route `ItemRenamedEvent` and `events: any` to the same action. Reverse their order and repeat. Compare the original contract with a test writer release adding optional `revision: 7`. Expect `ReceivedAnyEvent` in both releases and all four public fields when supplied. With only the older named subscription, or with that subscription plus a wildcard limited to a different channel offered by the test writer, expect `ReceivedEvent[E]` with the three original fields. Drop a reply after commit. Match the original id, position, kind and fields on retry and verify one effect. Keep this fixture separate from the four-point journal.
- **Operations.** Use the ordinary Notes observer fixture for two pending renames blocking a version that removes renames. Completing one is insufficient. Verify compatible incoming work alone does not delay a fix. Check an administrator's confirmed skip, a stale concurrent skip, a follower and an operator without organization authority. Expect one compliance fact per skip. A permanent middle refusal yields two ordered successes and one sanitized refusal. A temporary outage eventually delivers all three valid events.

### Revoke access in open tabs

Exercise [withdrawal](contracts/organization-journal.md#revoking-access-in-open-tabs) in the browser check on a pushed commit.

1. In Atlas, open an Event Log card with a past interval already cached. Attach an authorized follower. In a second Atlas tab hold the list response and a card response from the original grant in the browser test. Keep a separate Birch session open.
2. Withdraw the grant from a different writable administrator tab. Confirm fresh page, list and history reads are denied from commit, even with an old proof. On the permission notification, verify that every affected view closes the journal and drops rows, counts, points, bars and cards without reloading the whole tab. Birch stays unchanged.
3. Release a delayed response. Check Back, a saved link and a reconnect after missing the notification. No protected data may reappear. Reapprove, hold the fresh reads and release the remaining old response. Only fresh authorized reads may restore the saved entries. Verify no backfill for the withdrawn period.

## Failure exercises

```sh
uv run --extra dev python "$HOST" check --root "$RUN_DIR" --group failures
```

Use deterministic interruption points and test-only clock controls. Run each row once under its owner and reuse that evidence across stories. Compare event identities and ordered effects with the predeclared expected set. No retries may produce a duplicate effect. In loss cases report the precise guarantee boundary.

| #95 §1.5 | Fault to cause | Evidence after recovery |
| --- | --- | --- |
| 1 | Writer fails after its line | Original and declared reversal arrive in order. A subscriber selecting only the original sees one. |
| 2 | Writer dies after a confirmed submission | The saved event remains once in PostgreSQL. |
| 3 | Interrupted intake transaction | Roll back the incomplete write. Retry with the original id while the writer lives. Verify the possible loss if the writer also dies. |
| 4 | Death between business commit and event | The change exists without a delivery. Record the gap explicitly. |
| 5 | Backend container replaced | The new process requires no mount. Earlier committed events remain available. |
| 6 | Commit failure or memory limit | Trigger a deferred failure on the disposable database. Withhold replies until the bounded sender reports overload. No false acknowledgement. |
| 7 | One writer exceeds a limit | Refused work stays pending and resumes in order. Other writers progress. |
| 8 | Core, gateway or database unavailable | Interrupt each dependency separately. Confirm bounded waiting, retry while alive and retention of committed decisions. |
| 9 | Acceptance committed, reply lost | Repeat after restart and after cleanup. No new positions appear. |
| 10 | Worker terminates during delivery | Another worker takes the same head. |
| 11 | Subscriber unavailable, slow or failing | Check the 30-second deadline, increasing delays, one-hour cap and independent queues. |
| 12 | Receiver dies after committing | A repeated id confirms the saved result without a second change. |
| 13 | Successful effect unconfirmed for weeks | Advance the fixture clock past a week. The unacknowledged receipt survives cleanup. |
| 14 | One event always fails | Show alarm and blocked head. Exercise a fix and an explicit skip on independent fixtures. For a timed-out first call, confirm the skip without a receiver reply. Run both [late arrival cases](spec.md#measurable-outcomes). Check for no further attempts at that position, no second advance from a late reply and one compliance record. |
| 15 | Two delivery processes | Only one progresses each head. The next position cannot overtake it. |
| 16 | Version switch with pending work | Verify the [writer upgrade](#verify-a-writer-upgrade) and subscriber handover separately. Preserve effects, original positions and receipts. Reject an incompatible target. |
| 17 | Restore the disposable database backup | Compare restored ids, surviving writer records and subscriber state. Report gaps where no surviving copy exists. |
| 18 | Extension worker crashes | The web process stays responsive, supervision restarts delivery and the pending queue resumes. |

Also prove that an unresolved position keeps its day, a zero-day setting keeps today's data, resolved partitions expire together and the subscriber's own log remains available.

### Verify a writer upgrade

As part of failure 16, run the [controlled switch](data-model.md#changing-the-active-version) with Notes serving Atlas and Birch. Use the fixture clock for the configured installer deadline.

1. Interrupt intake for Atlas. Rename an item, observe its pending request and request a prepared Notes replacement for Atlas. Race one last write against the pause. Include the final in-flight write in the confirmation check. Keep Birch writable. Verify the old sender retains its in-memory request and identity.
2. Expire the deadline. Confirm the update is deferred, the old installation accepts writes again and the pending ids and order survive. Retry the switch, pause the delivery worker and restore intake. Drop one core reply after acceptance. Let the old sender retry with the same id while the switch is waiting.
3. For each record require one accepted id and one position per eligible subscriber. Switch only after the core confirms all affected records, with subscriber work still pending. Check that the replacement needs no local event state. Restart delivery and verify the original ids, order and single effects. Repeat the success case when Atlas is the last organization using the old release.

## Capacity and closing evidence

```sh
uv run --extra dev python "$HOST" measure --root "$RUN_DIR" --output "$RUN_DIR/capacity.json"
uv run --extra dev python "$HOST" stop --root "$RUN_DIR"
```

Use identical synthetic changes with delivery disabled, ordinary subscriptions enabled, then the organization journal enabled. Measure list, bar, point and card reads alongside delivery. Keep release hashes, machine limits, subscriber count, payload sizes, worker count, storage, sampling window and configured caps in the report. Warm up, run equal fixed-duration windows, increase load until backlog grows, then verify drain after reducing input. Record accepted events/s, completed deliveries/s, pending depth and age, time waiting for PostgreSQL confirmation and action time distributions, end-to-end latency and alert transitions. State the highest measured sustained input with no growing backlog. Distinguish a configured refusal limit from measured capacity. Publish the result and thresholds in the extension README.

The driver owns teardown of its labeled resources only. Preserve sanitized reports and screenshots outside disposable data. Browser checks run via `bash scripts/check_before_pr.sh` on a pushed commit alongside CI. Include the administrator walkthrough, denial cases, the four-point journal, a two-row past moment, cards, a separate plugin activation, coverage and grant withdrawal, a narrow screen and failure recovery. The normal closing run belongs to CI. Do not invoke either closing run during planning.
