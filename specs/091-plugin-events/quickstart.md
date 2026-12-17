# Validate plugin event delivery

[Plan](plan.md) · [Guide draft](events-guide.md) · [Success criteria](spec.md#measurable-outcomes)

This is the acceptance runbook for implementation. The local driver builds the baseline and current wheels, checks the selected core and runs five independent groups. The capacity procedure belongs to phase 9. No production server, shared database or existing installation participates. Run fault and load exercises only in a disposable isolated environment.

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

With Maxitor 4.23.0 and SDK 2.1.0 installed, run the following from the repository root.

```bash
maxitor plugin check packages/maxitor-plugin-template --core 4.23.0 --extension events=1.4.0
maxitor plugin check packages/maxitor-plugin-event-log --core 4.23.0 --extension events=1.4.0
python -m pytest -q packages/maxitor/maxitor-core/tests/test_event_admission.py
python packages/maxitor/maxitor-core/tests/event_registry_postgres.py
```

The first command prints `the plugin fits maxitor 4.23.0`. The author and installer tests use a [separate writer and observer fixture](../../packages/maxitor/maxitor-core/tests/test_event_admission.py) with ordinary `business/info` delivery declarations. The [catalog guide](../../packages/maxitor-plugin-sdk/README.md#checking-event-subscriptions) shows the same inputs. The observer passes with `events=1.0.0` and reports `extension_range` with `events=2.0.0`. An indirect writer, an unknown event, a stale digest and an action with the wrong input all fail review. The PostgreSQL fixture checks both installation paths, privileges, rollback and the single open journal approval.

The built core wheel contains 23 organization event types and one public `InvitationAcceptedEvent` offer. Notes 0.21.0 uses format 5 with two public item events and six journal-only note events. A draft edit supplies the editor, item and note identifiers. The original Notes 0.18.0 wheel passes as a legacy release without capture. A 4.22.0 core wheel exits 1 with `passport must be format 2`. At the end of phase 2 both packages reported `capture: false`. Phase 3 enables the recording capability. Approval controls and the Event Log page follow the delivery work.

## Phase 3 writer recovery

Run these commands from the repository root. Use separate interpreters to isolate the AOA graphs. The extension tests build its wheel and start a disposable PostgreSQL 16 container with a random loopback port and credentials, then remove it. They use no existing database.

```bash
python -m pytest -c pyproject.toml -q packages/maxitor-plugin-sdk/tests/test_event_{logger,sender}.py
python -m pytest -c pyproject.toml -q packages/maxitor/maxitor-core/tests/test_event_{processes,intake}.py
python -m pytest -c pyproject.toml -q packages/maxitor-extension-events/tests
python -m pytest -c pyproject.toml -q packages/maxitor-plugin-template/tests/test_event_recording.py
```

With both plugins enabled and the journal approved, create an item, rename it, add a note and edit its text. Publish it, edit it again, discard that change, delete the note, publish the deletion and restore the first publication. Expect ten Notes entries, ten additions across the bars and four Notes entries at the time of the first edit. Repeat an unchanged edit and discard an already empty change to verify that the count stays the same. Only the first two entries carry details.

The [Notes exercise](../../packages/maxitor-plugin-template/tests/test_event_recording.py) uses a test HTTP service. Create Payments, rename it to Billing, repeat Billing and restore Payments. Expect `ItemAddedEvent` followed by two distinct `ItemRenamedEvent` submissions. The repeated title produces no event. The creation carries the item id and title. The renames carry the item id and both titles. The core offers the reviewed fields of `InvitationAcceptedEvent`.

**Before confirmation.** [Notes storage](../../packages/maxitor-plugin-template/src/maxitor_notes/storage/notes_storage.py) commits the item before the [action](../../packages/maxitor-plugin-template/src/maxitor_notes/actions/rename_item_action.py) calls `await box.info`. Interrupting that call before submission leaves the item with no recoverable event. The [SDK exercises](../../packages/maxitor-plugin-sdk/tests/test_event_sender.py) withhold replies. After one second by default, the logger signals uncertainty and releases the action. Only the live process can retry a request that has yet to reach PostgreSQL. A completed business change is independent of that result.

**After commit.** The [PostgreSQL exercise](../../packages/maxitor-extension-events/tests/test_postgres_intake.py) submits three records to the actual core API. Expect `accepted`, `refused` with `unknown_organization`, then `accepted`. The middle row has no body. After service restart and concurrent retries the same three decisions remain. Four concurrent first attempts with the same new id store a single row. A deferred error at commit returns HTTP 503, leaves no receipt and permits a later retry.

A writer can confirm Atlas while later Birch requests remain. The proof requires the same live process generation, writer, organization and switch attempt. A lost request prevents certification. The controlled handover exercise below covers the installer. Check [writer health](#phase-6-access-and-diagnostics) even when submissions fail.

## Phase 4 routing and recovery

Use the [wheel review](../../packages/maxitor-extension-events/README.md) and [operator example](../../docs/extensions/events/index.md#approve-the-extension) for version 1.4.0. The extension test command above also runs the phase 4 scenarios. Run the core authority checks in a separate interpreter.

```bash
python -m pytest -c pyproject.toml -q packages/maxitor/maxitor-core/tests/test_{events_binding,events_schema,event_writer_access}.py
python packages/maxitor/maxitor-core/tests/event_registry_postgres.py
```

The [acceptance test](../../packages/maxitor-extension-events/tests/test_event_acceptance.py) verifies that a duplicate mixed batch consumes only two positions per subscriber. Detaching today's partition causes a 503 and leaves both counters unchanged. The [period tests](../../packages/maxitor-extension-events/tests/test_event_periods.py) cover simultaneous readers, exclusive transitions, version continuity, gaps and a changing subscriber set within a batch. The [journal checks](../../packages/maxitor-extension-events/tests/test_journal_details.py) exercise plugin fields with and without an ordinary offer, plus a core event with its own organization. Neither a delivery worker nor a running demonstration plugin is required.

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
4. Review and cancel a journal grant. Try a different tab, installation and digest before approving the current plan. After withdrawal test an old proof, reconnect a follower and check that a late bar response from the previous view is ignored. Repeat after a failed withdrawal and verify that no invalidation was sent.

The following installation walkthrough is for the later end-to-end stand.

## Prepare the isolated installation

Use a disposable Linux test host with Docker, Python 3.12, uv, Node 22+, a checkout with the pinned submodule and the locked frontend dependencies. The driver will build digest-checked wheels, create stand-only credentials, provision PostgreSQL 16 with private schemas, prepare profiles and configure two synthetic organizations, Atlas and Birch. Its data root and credentials belong exclusively to that run. Reject external database addresses, shared volumes, an existing deployment or missing ownership markers before any destructive exercise. Never print secrets.

```sh
export RUN_DIR="$(mktemp -d)"
export HOST=packages/maxitor/maxitor-core/tests/events_host/stand.py
uv run --extra dev python "$HOST" prepare --root "$RUN_DIR"
export CORE_VERSION="$(cat "$RUN_DIR/core-version")"
export PATH="$RUN_DIR/host/bin:$PATH"
maxitor extension check "$RUN_DIR/wheels/maxitor_extension_events-1.4.0-py3-none-any.whl" --core "$CORE_VERSION"
maxitor plugin check packages/maxitor-plugin-template --core "$CORE_VERSION" --extension events=1.4.0 --event-catalog "$RUN_DIR/catalog.json"
maxitor plugin check packages/maxitor-plugin-event-log --core "$CORE_VERSION" --extension events=1.4.0 --event-catalog "$RUN_DIR/catalog.json"
```

Use a local Unix-socket Docker context and a shell without database connection overrides. Keep Git object `a8c282dd` available for the previous release. The root must be empty and owned by the caller. The driver records its device, inode and random owner id. The generated profile refers to the pinned Linux wheel bundle. The separate native CLI reads the same release metadata.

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

Run each step through the example driver, waiting for its saved result. Use an authenticated writable tab for item actions and a synthetic invitation. Retain the creator's `item_id` and `changed_at` for the rename. Select the second entry's save time on Now and save the address before the third command.

```sh
uv run --extra dev python "$HOST" example --root "$RUN_DIR" --organization atlas --accept-invitation
uv run --extra dev python "$HOST" example --root "$RUN_DIR" --organization atlas --add Payments
uv run --extra dev python "$HOST" example --root "$RUN_DIR" --organization atlas --rename-last Billing
uv run --extra dev python "$HOST" example --root "$RUN_DIR" --organization atlas --close-task
```

The item actions use `POST /p/notes/api/atlas/items` with `{"title":"Payments"}` and `PATCH` on that address with the returned item id, `title` set to Billing and `base_moment` set to the previous change time. The last command closes a task in the already enabled plugin. The event has no ordinary public offer. Event Log needs no new dependency. No direct database writes or new Notes buttons are needed.

| Event, newest first | Source | Visible detail | Entries at this save time |
| --- | --- | --- | --- |
| Task closed | Example plugin | `task_id` | 4 |
| Item renamed | Notes | Payments → Billing | 3 |
| Item added | Notes | Payments | 2 |
| Invitation accepted | Core | Event metadata | 1 |

Match the four saved ids to the list and open their row details. Check that the bars count four additions across zoom widths and that the scale has no milestone markers. Select the second save time, reload its two-row view and return to four rows at Now. Measure five seconds from the **subscriber's commit** to visible rows and history. Record delivery latency separately. A no-op rename or repeated delivery adds no entry. A separately emitted rejection, edit or reversal gets its own entry. Check literal markup, loading, empty state, failure and Retry.

**A plugin joins later.** The `journal` group also runs a separate fixture with Event Log already active. Install the task source or re-enable a disabled installation. Wait for the core's `PluginInstalledEvent` or `PluginEnabledEvent`, respectively. Close a task and verify that its event also appears under the original journal grant without changing dependencies. Match all eligible source ids to rows exactly once and check the total in the bars. The number of entries depends on the events emitted during setup.

```sh
uv run --extra dev python "$HOST" check --root "$RUN_DIR" --group examples
uv run --extra dev python "$HOST" check --root "$RUN_DIR" --group journal
uv run --extra dev python "$HOST" check --root "$RUN_DIR" --group operations
```

- **Journal.** Check core, every enabled plugin, a writer with no public offers, a storage-free writer, new types, multiple channels, near-coincident times and a range endpoint. Surface a coverage gap on an older writer. Verify denial in Birch, for ordinary subscribers and non-administrators and after revocation, including cached rows, tree, page, counts, bars and row details. Test revocation during a pending delivery, reapproval without backfill, compatible handover and the absence of recursive telemetry.
- **History.** Delay the rename as in the [worked example](events-guide.md#what-you-can-see-and-undo). At 14:03:24 expect two rows before and after the delayed delivery. A new rename back to Payments produces a fifth fact. Viewing an earlier moment changes neither Notes nor the delivery cursor.
- **Examples.** In a separate fixture start `events` without a subscriber list. Send one core acceptance twice after a lost reply, then another distinct acceptance. Notes counts 1, 1, 2 in Atlas and 0 in Birch. The authorized journal saves two invitation metadata entries without invitee data. Verify three deliveries to a continuously enabled subscriber and two to the newly enabled one, including the exact start. In a separate check disable one and send a new event. Only the remaining ordinary subscriber qualifies. Verify the separate journal decision without restarting `events`. Test a database-free receiver with durable duplicate protection and no version schema, login or DSN.
- **Shared receiver.** Use a separate observer fixture with exactly two subscriptions to Notes on business/info. Route `ItemRenamedEvent` and `events: any` to the same action. Reverse their order and repeat. Compare the original contract with a test writer release adding optional `revision: 7`. Expect `ReceivedAnyEvent` in both releases and all four public fields when supplied. With only the older named subscription, or with that subscription plus a wildcard limited to a different channel offered by the test writer, expect `ReceivedEvent[E]` with the three original fields. Drop a reply after commit. Match the original id, position, kind and fields on retry and verify one effect. Keep this fixture separate from the four-point journal.
- **Operations.** Use the ordinary Notes observer fixture for two pending renames blocking a version that removes renames. Completing one is insufficient. Verify compatible incoming work alone does not delay a fix. Check an administrator's confirmed skip, a stale concurrent skip, a follower and an operator without organization authority. Expect one compliance fact per skip. A permanent middle refusal yields two ordered successes and one sanitized refusal. A temporary outage eventually delivers all three valid events.

### Revoke access in open tabs

Exercise [withdrawal](contracts/organization-journal.md#revoking-access-in-open-tabs) in the browser check on a pushed commit.

1. In Atlas, open an Event Log entry with a past interval already cached. Attach an authorized follower. In a second Atlas tab hold the list response and a bar response from the original grant in the browser test. Keep a separate Birch session open.
2. Withdraw the grant from a different writable administrator tab. Confirm fresh page, list and history reads are denied from commit, even with an old proof. On the permission notification, verify that every affected view closes the journal and drops rows, counts, bars and row details without reloading the whole tab. Birch stays unchanged.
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

## Phase 8 run on 16 December 2026

[The sanitized results](phase-8-evidence.json) contain the five group reports and four individual commands. Every case below uses the final eight hex digits of a synthetic event id. The report retains the full ids. Commands and groups have independent fixtures, so their ids differ. Read arrays in execution order. Two attempts can confirm the same saved result.

The installer, web server, supervised worker and PostgreSQL 16 ran in labeled Linux containers. A fresh installation exposed an error in `maxitor setup`. Opening the sender before preparing the first selection required a lock that setup had yet to write. Setup now defers sender configuration to the running installer. A separate installation migrated from 4.22.0, served a plain core and refused a damaged selection before activation. Thirteen CLI cases passed. The resolver chose SDK 1.11.0 for 4.22.0 and SDK 2.0.0 for 4.23.0. The original Notes 0.18.0 wheel created and renamed an item. The index checks found four history opening indexes per Notes version and one in Event Log.

The group fixtures use the packaged extension, isolated PostgreSQL databases, real AOA actions and signed plugin adapters. They seed the organization registry and control the credential service, tab permissions, recipient lookup and transport at the test boundary. Separate processes run Notes and Event Log. The CLI example uses its own persistent fixture until `stop`. It never writes to the developer's demo.

- **Examples.** Deliveries before, at and after enablement, then after disabling one subscriber, numbered 0, 3, 3 and 2. Both declaration orders preserved revision 7. The older named receiver saw the original three fields. Nine attempts produced eight effects. The receiver without PostgreSQL counted two effects through position 3 across restarts.
- **Journal.** Invitation, creation, rename and task closure produced four rows with the expected ids. The three bar widths each counted four additions. The second bookmark returned two rows. Repeating the rename with no change added nothing. A later activation yielded the invitation, enablement and task closure. Revocation denied the previous credential and reapproval retained the rows. Birch and the access gap contributed no rows.
- **Operations.** A permanent refusal for `8b9383cb` preserved both neighbors. Temporary registry loss kept all three pending. The worker reported depth, age and attempts. Writer reports exposed pending bytes, refusal and staleness, then recovered. An obsolete second confirmation produced no extra decision.

| Fault | Expected result | Observed result |
| --- | --- | --- |
| 1 | Preserve both facts and filter the reversal | The wildcard saw `1ae7d657` then `4a1b87f2`. The named receiver saw only `1ae7d657`. |
| 2 | Retain a confirmed event after exit | One decision for `eeabead5`. |
| 3 | Roll back and retry the same id while alive | `496829fe` recovered once. Killing the writer before confirmation lost `6c45c2e1`. |
| 4 | Expose the interval between the two commits | One committed item and no submission for `93bace63`. |
| 5 | Replace a container with no event mount | Three attempts produced two ordered decisions for `083e23b5` and `2a299c4b`. |
| 6 | Bound memory and avoid a false confirmation | A deferred commit failed. Capacity stayed at one. `cdf43052` raised an overload alarm. |
| 7 | Allow a second writer during throttling | `78a0e8f5`, `43a6bd69`, `c3da629d` in order with one limit alarm. |
| 8 | Recover separately after HTTP and database interruptions | Two attempts each for `8bc9fc0c`, `446b2c1b`, `1ab28041`. One decision each. |
| 9 | Preserve identity after cleanup | Two accepted ids `16fc05d4`, `11dc53be`. Zero new positions. Retained counts were 2, 2, 0. |
| 10 | Recover the head after worker death | `18af7406` was attempted twice, completed once, then `ebad1e85` completed. |
| 11 | Acknowledge an old request after its receipt retires | After 30.22 s the retry of `bfeab96e` and then `426fb7a6` committed. The delayed request left count 2, mark 2 and only the second receipt. |
| 12 | Confirm a committed receiver effect after process death | Two attempts for `a2c85fc6` produced one effect. |
| 13 | Retain proof while the sender lacks confirmation | The same receipt survived a 15-day clock advance and partition cleanup. |
| 14 | Resume by repair or by one explicit decision | Repair resumed `6840e9f7`, `bd02c841` after 15 failed calls with backoff capped at 3,600 s. Skipping `74cb582f` produced one compliance fact `1ca4307e` and exposed `87b45ce2`. A late call finishing before position 2 left count 2. Finishing afterward left count 1. Each run ended at mark 2 with one skip. |
| 15 | Prevent overtaking | The contender was idle while the original process held `18af7406`. The resulting order matched case 10. |
| 16 | Wait for writer confirmation and preserve the reader backlog | The writer retained `a78ad9bf` at position 1. Reader positions 1, 2 and 3 retained `ac025702`, `319c1579` and `13e0e6fa` across the switch. |
| 17 | Identify what survives a restore | The backup retained `3f4f5bcb`. Replay recovered `0d254179`. No remaining copy could recover `8c9773b3`. |
| 18 | Restart the independent worker while web stays available | The passport returned HTTP 200. The replacement resolved `15e4d602` for the retired installation as ineligible. |

The browser fixture builds the production scale, journal, status and consent components in a temporary Next application. It supplies controlled server actions and presence messages and forwards journal reads to the signed plugin adapter. The build and the read channel passed separately. Browser execution and the five-second visibility measurement remain pending on a pushed commit. No browser result or capacity figure is inferred from the API tests.

Each group writes its own JSON file under the run root. Copy only the reviewed reports before cleanup. Run this command even when stopping after phase 8.

```sh
uv run --extra dev python "$HOST" stop --root "$RUN_DIR"
```

The driver removes its labeled containers, volumes and local example credentials. The private wheel cache and reports stay in the caller's directory.

## Capacity and closing evidence

Use the prepared installation before stopping it, or repeat [preparation, setup and start](#prepare-the-isolated-installation) with a new root. The measurement requires a running stand and a fresh output file.

```sh
uv run --extra dev python "$HOST" measure --root "$RUN_DIR" --output "$RUN_DIR/capacity.json"
uv run --extra dev python "$HOST" stop --root "$RUN_DIR"
```

### Phase 9 run on 16 December 2026

The [sanitized report](phase-9-capacity.json) contains the five wheel digests, seven profile values, the disabled baseline, admission and delivery counts, sample sizes, nearest-rank percentiles, pending work and recovery. The driver also writes `capacity-windows.jsonl` as each trial finishes and `history-N.json` with each expected id, version opening and the final commit time. Start in a fresh private run directory. Keep the reports after stopping the stand.

**Workload.** The host ran Python 3.12.4 on arm64. Docker reported 14 CPUs and 8,216,498,176 bytes of memory. Each trial used an isolated PostgreSQL 16.14 instance on tmpfs with synchronous commit and commit timestamp tracking. A synthetic AOA action emitted one core `InvitationAcceptedEvent` in Atlas. It did no membership writes. Each enabled submission carried 456 bytes of canonical JSON. One writer used the SDK sender and the core intake through ASGI. The fixture supplied the registry and recipient lookup. Two worker loops used the packaged delivery action and separate signed Notes and Event Log adapters with PostgreSQL. Each loop polled after 250 ms of idle time. The core registry, intake and worker each used a separate PostgreSQL pool with limits of 10, 4 and 4 connections respectively. Each pool opened one connection before warm-up. The measured path includes borrowing and returning connections and communicating with the receiver processes. Storage latency and service networking will differ on a deployed server.

**Procedure.** Warm up for two seconds at two actions per second, drain, then issue actions at a fixed rate without waiting for earlier requests. For each rate compare all three modes over eight seconds. In journal mode read the first page and activity bars every second. The archived 16 December runs also fetched milestone lists and a card on the earlier journal release. Count committed acceptances and resolved delivery positions by PostgreSQL transaction timestamp. Count unconfirmed input separately. A delivery that finishes during drain does not contribute to the window rate.

The midpoint and end samples include queued copies and the expected copies of any input still awaiting admission. One idle polling interval of arrivals, rounded up to whole events, is the allowance for work in flight. A stable trial stays within that allowance, has no limit refusal or confirmation timeout, and drains completely. Growth beyond the allowance over both halves identifies sustained backlog. Other excess work is marked busy. The driver holds the highest input that was stable in both enabled modes for 24 seconds in each mode. It also repeats the original 24-second workload at 10 events/s for comparison.

**Changes between runs.** The [initial run](phase-9-capacity-before.json) held 10 events/s and recorded 80.632 ms p95 SDK wait with both receivers. The [next run](phase-9-capacity-25-calls.json) reused the verified core catalog and database connections, grouped the queue writes and acquired both worker locks in order in one call. The latest run keeps those changes and reduces the number of database calls during intake.

**Database calls per event.** The [driver test](../../packages/maxitor-extension-events/tests/test_intake_round_trips.py) counts 20 calls for a new invitation delivered to Notes and Event Log after service authentication. The previous count was 25. This includes three pairs of BEGIN and COMMIT, both synchronous commit settings and the lifecycle locks. Pool checkout and release, delivery work and recipient writes are outside the count. Startup, a UTC date change and recovery can require extra calls.

| Step | Previous calls | Current calls | Work performed |
| --- | ---: | ---: | --- |
| Daily partitions | 1 | 0 | Prepare today and tomorrow at startup and on the first inspection of each UTC day. Recheck after a failed transaction. |
| Admission limit | 2 | 1 | Read saved decisions and reserve capacity for distinct new ids in one statement. |
| Organization | 2 | 1 | Read the organization, enabled installations and journal grant together under the lifecycle locks. |
| Subscriber | 2 | 1 | Read capture settings and subscriptions of the selected release together. |
| Acceptance | 2 | 1 | Save the decision and permanent id in one statement inside the transaction that enqueues all copies. |
| Other calls | 16 | 16 | Keep the transaction boundaries, locks, fresh reads and grouped queue writes. |

**Per-event measurements.** In a [separate trace](phase-9-intake-timings.json) the same 10 events/s journal load ran for three 24-second windows on each version. A monotonic timer recorded the SDK wait and each driver call, including time spent waiting for PostgreSQL. All 720 new submissions on the latest version took 20 database calls each. Both versions delivered all 1,440 copies without a confirmation timeout. The table uses the combined samples from each version. The p95 figures varied across the three windows, so a small difference between runs can be noise.

| Measurement | 25 calls | 20 calls |
| --- | ---: | ---: |
| Mean time in database calls | 14.508 ms | 12.263 ms |
| Mean SDK wait | 22.196 ms | 20.139 ms |
| SDK wait p95 | 33.519 ms | 31.903 ms |

**Run scope.** An earlier attempt was interrupted during the 10 events/s journal window. The sender logged 94 confirmation timeouts and the worker requested a retry while Docker was unresponsive. The published figures come from a fresh run of the full procedure on AC power after restarting Docker and restoring the separate subscription query for the installer.

**Fixed comparison.** Each run below used 240 actions per mode in 24 seconds at 10 actions/s. Each journal run completed all 480 deliveries. The SDK wait is part of the action time. The one-second confirmation deadline is unchanged.

| Mode | Earlier action p95 | Current action p95 | Earlier SDK wait p95 | Current SDK wait p95 |
| --- | ---: | ---: | ---: | ---: |
| Delivery disabled | 1.621 ms | 1.489 ms | No sender | No sender |
| Notes | 39.902 ms | 36.287 ms | 38.585 ms | 34.736 ms |
| Notes and Event Log | 33.866 ms | 33.410 ms | 33.044 ms | 32.653 ms |

**Eight-second trials.** Delivery rates count resolved copies. Each invitation in journal mode creates two copies. The pending column counts copies already in PostgreSQL. The report counts submissions awaiting admission separately.

| Input/s | Notes deliveries/s | Notes state | Notes and journal deliveries/s | Combined state | Pending copies at midpoint and end with journal | Journal drain |
| ---: | ---: | --- | ---: | --- | ---: | ---: |
| 2 | 2 | stable | 4 | stable | 0 → 0 | 2 ms |
| 5 | 5 | stable | 10 | stable | 2 → 0 | 3 ms |
| 10 | 9.75 | stable | 19.75 | stable | 1 → 2 | 213 ms |
| 15 | 15 | stable | 29.75 | stable | 8 → 2 | 52 ms |
| 20 | 19.625 | stable | 39.75 | stable | 2 → 2 | 52 ms |
| 25 | 24.75 | stable | 49 | stable | 5 → 8 | 154 ms |
| 30 | 29.625 | stable | 57.75 | growing | 12 → 18 | 511 ms |
| 35 | 34.25 | stable | 62.125 | growing | 34 → 63 | 1,714 ms |
| 40 | 39.375 | stable | 66.5 | growing | 59 → 108 | 3,016 ms |
| 60 | 42.5 | growing | 63.375 | growing | 229 → 453 | 8,687 ms |

Across the 30 trials the driver recorded 3,872 unique acceptances and 5,808 completed deliveries after drain. The short trials had 0 confirmation timeouts. The following comparisons use only equal eight-second windows. Individual percentiles vary across runs.

| Input/s | Mode | SDK wait p95, 25 calls | SDK wait p95, 20 calls | Action p95, 25 calls | Action p95, 20 calls |
| ---: | --- | ---: | ---: | ---: | ---: |
| 10 | Notes | 43.011 ms | 40.186 ms | 45.006 ms | 42.591 ms |
| 10 | Notes and Event Log | 33.407 ms | 32.978 ms | 34.215 ms | 33.532 ms |
| 25 | Notes | 25.594 ms | 22.764 ms | 26.422 ms | 23.618 ms |
| 25 | Notes and Event Log | 21.556 ms | 18.781 ms | 22.060 ms | 19.233 ms |
| 30 | Notes | 25.130 ms | 21.846 ms | 25.812 ms | 22.624 ms |
| 30 | Notes and Event Log | 20.925 ms | 18.534 ms | 21.373 ms | 19.083 ms |

**Sustained input.** Both runs held 25 events/s. In the latest 24-second run both enabled modes accepted 600 distinct ids with no confirmation timeouts. Notes completed 597 deliveries within the window and all 600 within another 79 ms. With both receivers, 1,195 completed in the window and all 1,200 within another 154 ms. At this rate the previous journal run recorded 21.667 ms action p95 and 21.125 ms SDK wait p95.

| Mode | Accepted/s | Completed/s | Action p95 | SDK wait p95 | Receiver reply p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Delivery disabled | 0 | 0.000 | 1.630 ms | No sender | No receiver |
| Notes | 25 | 24.875 | 23.995 ms | 23.088 ms | 249.438 ms |
| Notes and Event Log | 25 | 49.792 | 19.424 ms | 18.932 ms | 210.743 ms |

The SDK wait ends on an intake reply or expiry of the one-second wait. Confirmation measures the reply even if it arrives later. Receipt latency runs from submission to a receiver's successful reply. In the archived run at 25 events/s, journal read p95 was 39.328 ms for the list, 48.685 ms for bars, 51.451 ms for milestones and 44.433 ms for cards.

**Overload and limits.** At 30/s the core accepted all 240 events in the window. With both receivers the queue grew from 12 pending copies at the midpoint to 18 at the end. The combined queue also grew at 35/s and 40/s. Notes alone remained within the polling allowance at 40/s. At 60/s the journal run ended with 0 submissions awaiting admission and 453 copies waiting for delivery. The oldest sampled pending copy was 4.436 seconds old. The sender reported 0 confirmation timeouts. Remaining work completed within another 8,687 ms. No ramp trial hit the configured rate limit.

The [stand profile](contracts/operations.md#operator-settings) allows 100 records per submission and 100 per writer per second. A separate 101-record batch returned 429. A controlled cap of one event/s caused a second submission to raise the immediate limit alarm. Retrying the same id after the window advanced left two accepted ids, no pending work and no alarm.

**History on the original 16 December build.** For each independent Atlas database the fixture prepared N−1 immutable entries, then committed the final event through the signed journal receiver. Two list pages gave the newest 100 entries in order. Every milestone id and time matched the expected sequence. Each bar total equaled N. The oldest, middle and newest card requests returned the correct saved times. These single GET measurements include the private pipe. The data size is the uncompressed milestone response.

| Entries | Response bytes | All milestones | Hourly bars | First page |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 155,909 | 25.239 ms | 26.278 ms | 15.767 ms |
| 10,000 | 1,568,910 | 89.827 ms | 131.395 ms | 19.636 ms |
| 100,000 | 15,788,911 | 799.672 ms | 1,294.298 ms | 32.533 ms |

### Event Log 1.2.0 history check on 17 December 2026

The [history fixture](../../packages/maxitor/maxitor-core/tests/events_host/capacity_history.py) repeated the three sizes on isolated PostgreSQL databases. It verified the complete set of stored ids and save times, every hourly total, the two newest pages and a list read at the first, middle and last save times. The page only registers activity bars. Selecting a time reads the journal at that moment. Details come from the rows.

| Entries | Hourly response bytes | Hourly bars | First page |
| ---: | ---: | ---: | ---: |
| 1,000 | 917 | 33.158 ms | 22.564 ms |
| 10,000 | 928 | 135.093 ms | 45.280 ms |
| 100,000 | 939 | 1,116.965 ms | 39.474 ms |

The byte counts are uncompressed JSON for the hourly intervals in this fixture. Each timing is a single local API request including the private pipe. The historical delivery rates above remain measurements of the original workload.

**Browser evidence is pending.** Chromium still needs to measure cold opening, visible refresh from PostgreSQL commit, paint after the bar response, historical reads and peak sampled JavaScript heap. No size has a verified five-second browser result yet. The browser check prints its evidence with the pushed commit and Chromium version.

The driver owns teardown of its labeled resources only. Preserve sanitized reports and screenshots outside disposable data. Browser checks run via `bash scripts/check_before_pr.sh` on a pushed commit alongside CI. Include the administrator walkthrough, denial cases, the four-point journal, a two-row past moment, cards, a separate plugin activation, coverage and grant withdrawal, a narrow screen and failure recovery. The normal closing run belongs to CI. Do not invoke either closing run during planning.

### Event Log 1.3.0 field check on 17 December 2026

With SDK 2.1.0, events 1.4.0 and Notes 0.21.0, the [journal scenario](../../packages/maxitor/maxitor-core/tests/events_host/journal.py) created an item named Billing, added a draft and edited it through the Notes API. The worker delivered the three events in order. The saved edit matched the signed account id, member name, item id, item title and note id. Neither draft body appeared. Dropping `editor_name` in a disposable extension caused the comparison to fail. With the original package the edit, four-event, late-writer and access-period cases passed.

A plugin can send fields without an ordinary offer. The task fixture supplied `task_id`. The core invitation supplied metadata alone. [Inspect an edit](../../docs/extensions/events/index.md#identify-an-edit-in-notes) in the installed plugin.

For an existing 1.2.0 installation, prepare a coordinated upgrade. That receiver expects the earlier journal envelope. Drain deliveries, close the previous grant and preserve the current entries, version rows and receipts. Convert any saved item id and titles into `fields`. Leave metadata-only rows empty. Check the installed packages together before starting delivery and explicitly approve the new Event Log digest. Previously omitted data cannot be reconstructed.

### Phase 10 guide check on 17 December 2026

**SC-007.** Starting at the [documentation index](../../docs/README.md), we followed [setup](../../docs/extensions/events/setup.md) with a fresh PostgreSQL 16 installation and an upgrade from Maxitor 4.22.0. We used Maxitor 4.23.0, SDK 2.1.0, events 1.4.0, Notes 0.21.0 and Event Log 1.3.0. The driver ran with a restrictive host umask of `077`. We stopped the isolated instances and removed their volumes and temporary directory after the exercises.

| Exercise | Observed result |
| --- | --- |
| Installation and review | The CLI checked 13 cases. The new tools refused core passport format 1. Setup refused a profile missing `skip` and kept the working selection. The approved profile prepared events 1.4.0. An installation without the extension could still use Notes 0.18.0. |
| [Receiver](../../docs/plugins/tutorial/13-tests.md) | A reader token and a Birch worker token both failed on the Atlas route. Delivering A, A, B to Notes produced counts of 1, 1, 2 in Atlas and zero in Birch. Event Log stored the two distinct invitation ids with no invitee fields. |
| [Journal](../../docs/extensions/events/journal.md#four-entries-in-atlas) | Invitation, add, rename and task closure produced exactly four matching ids. The bookmark at the second save returned two entries. Three different bar widths each counted four. Revocation invalidated the old proof. Reapproval preserved the saved rows and excluded the gap. |
| New writer | In a separate run the grant predated enablement. Event Log recorded `InvitationAcceptedEvent`, `PluginEnabledEvent` and `TaskClosedEvent`. Each bar total was three. |
| Note edit | The saved fields were `editor_id`, `editor_name`, `item_id`, `item_title` and `note_id`. Neither draft body appeared. |
| [Blocked subscriber](../../docs/extensions/events/operations.md#reproduce-the-operator-check) | The head stayed pending. The operator saw age, depth and attempt alarms. One recorded skip allowed the next position to proceed. A stale decision had no effect. |

The last command in the four-step sequence returned the following result. Each run assigns new ids.

```sh
uv run --extra dev python "$HOST" example --root "$RUN_DIR" --organization atlas --close-task
```

```json
{"event": "TaskClosedEvent", "id": "01a28119-8c9e-783d-a35f-f948c545c983", "entries": 4}
```

The writer waits for PostgreSQL to record the decision. An interruption between the business commit and recording can lose the event. Once accepted, an outstanding delivery survives a lost reply. The receiver's receipt protects the local effect.

The [current history report](phase-10-history.json) records the first, middle and last snapshots and the hourly bar response at 1,000, 10,000 and 100,000 entries. Those responses took 991, 1,002 and 1,013 bytes respectively. These measurements cover the plugin API. T124 and T128 require a pushed commit for the separate browser checks.
