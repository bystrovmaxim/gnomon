# Verification · Remove one organization installation

## Baseline and phase 1

The worktree started on `feature/issue-94-remove-organization-plugin` at `78ae017d149a0e7c13fbe778b96418a4a1b8f55c`. Both sizes of all four [prototype groups](spec.md#design-approval) were approved on 2026-12-21. The requirements checklist has 16 checked items and no outstanding items.

The second cross-artifact review covered 14 requirements, eight outcomes and 78 tasks across six phases. All 22 keys have task coverage. The review found no remaining critical conflicts. The clarified scope cardinalities, transaction ownership, installer context, event files, single-use reviews, tab revisions, original write identities, external holds, recipient recovery, object links, storage wording and batch test boundaries are reflected in the [task list](tasks.md). This checks the plan only.

| Tool or package | Local baseline |
| --- | --- |
| AOA | `5036ae06c76c0b896b02c8d2df01fbf029586978`, the pinned submodule from a local checkout |
| Python, uv, pytest | 3.12.4, 0.10.11, 9.2.0 |
| Maxitor, SDK, template | 4.27.0, 2.4.0, 0.22.0 |
| Docker Engine | 29.2.1, local disposable PostgreSQL 16 fixtures only |

Prepare with `uv sync --offline --frozen --all-extras --all-packages --python 3.12`. Use the [phase 1 selection](quickstart.md#focused-checks), independent SDK, Notes and gateway checks, and `packages/maxitor/maxitor-core/tests/removal_registry_postgres.py` for fresh, upgrade and concurrency cases. Run the private installer checks separately from the core test package. The disposable fixture rejects database overrides. No demo data or server configuration is required.

## Analysis decisions

The [acceptance matrix](tasks.md#acceptance-coverage) maps all four stories and every outcome to tests and implementation. The review found no unassigned requirement, duplicate task ID or unresolved conflict with the constitution. Of the 78 tasks, 32 are marked for independent work. The decisions below describe the design. The implementation checkpoints below report executed tests.

| Finding | Agreed rule in the revised plan | Tasks |
| --- | --- | --- |
| C1 | One owner opens and ends each [batch transaction](contracts/cleanup.md#one-batch). A nested action borrows its connection. | T035, T038–T039, T047 |
| C2 | The worker gets batch size and pause from declared [installer context](contracts/cleanup.md#discovery-and-ownership) providers. | T043, T046–T047 |
| C3 | Each [lifecycle event](contracts/cleanup.md#lifecycle-facts) has its own file. | T050 |
| C4 | Each [scope record](data-model.md#accepted-scope) links exactly one installation and one release. Each parent may have many records. | T002, T005–T008 |
| I1 | An exact name consumes the tab's [review](contracts/admission.md#confirmation) before final checks. A typo leaves it usable. | T012, T014, T025, T030 |
| I2 | Preview is read-only. Confirmation acquires [separate store holds](contracts/admission.md#separate-reference-stores) through the SDK and recovers interrupted holds. | T018, T021, T023–T024 |
| E1 | Preserve the [original write authority](contracts/admission.md#enforcing-the-cutoff) through the gateway and SDK. Recheck it under the guard. | T026–T029 |
| E2 | Carry the verified [tab revision](contracts/administration.md#authority) into confirmation, including after a round trip through Follow. | T012, T014, T025, T032 |
| E3 | Recover missed recipient closures for ordinary and journal delivery from the former installation's [history](contracts/admission.md#delivery-decisions). | T019, T031, T044 |
| A1 | A [new installation](contracts/administration.md#list-and-history) can answer a generic home bookmark. Object links remain tied to the old identity. | T027, T029, T053 |
| E4 | Explain the managed and external portions of [mixed storage](contracts/administration.md#review) separately. | T017, T055–T058, T064 |
| I3 | Exercise a smaller typed batch limit in phase 2 and its configuration through the worker in phase 3. | T035–T036, T041, T043, T046, T054 |

## Phase 1 checkpoint · T001–T011

The core can ask the installer to inspect one installation through the protected local socket. The installer opens a read-only snapshot and checks the installation history, packages and deployed schemas. The installer returns verified release identities, digests and storage disposition on success. A rejected review returns no releases. The worker, confirmation, progress requests and administrative UI are still pending. The socket is opt-in via `MAXITOR_REMOVAL_SOCKET`.

Using the variables from [Prepare](quickstart.md#prepare) and the frozen environment above, each row below used `.venv/bin/python` in the feature worktree.

| Arguments | Result |
| --- | --- |
| `-m pytest -q "$CORE/tests/test_migration.py" "$CORE/tests/test_events_schema.py" "$CORE/tests/test_plugins_storage.py"` | 117 passed |
| `-m pytest -q "$INSTALLER/tests/test_removal_inspection.py" "$INSTALLER/tests/test_loop.py"` | 33 passed |
| `-m pytest -q packages/maxitor-plugin-sdk/tests/test_reference_schema.py` | 17 passed |
| `"$CORE/tests/removal_registry_postgres.py"` | Fresh PostgreSQL 16 and upgrade from populated 0015 both passed. The previous migration digest matched. |

The PostgreSQL run used real database roles, custom schema names, a locally built wheel, the installer machine and a private Unix socket. The current deployment received one row from `SELECT * FROM plugin_write_selection($1)` for Alpha with the installation, selected release, `enabled` and start of the active period. The prior deployment, a request for Beta and the same query after the cutoff each received zero rows. The inspection itself inserted no scope records. PostgreSQL rejected an attempted update inside its read-only transaction.

### Negative controls

- Temporarily removed the index check, type check, deployment time check and status availability invariant separately. In each run exactly the corresponding test failed. Restored the production checks before verification.
- Changed a column type, removed a parent and changed a dictionary key in the SDK inventory fixture. Each test first exposed an incorrect acceptance. The planner now compares the offline SDK inventory with physical deployment metadata and rejects all three changes.
- Granted an extra update on the organization column of a reference target in the disposable database. Inspection rejected the complete plan. Data belonging only to Beta did not populate Alpha's scope.
- Ruff checked the changed Python sources and tests. Mypy passed on 24 source files including the schema module. These are focused checks for the foundation. The phase checkpoint at T033, graph regeneration, packaging and browser checks remain outstanding.

## Phase 1 checkpoint · T012–T017

Before this change the preview rejected `operation="remove"`. The [preview action](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/preview_plugin_change_action.py) now checks the selected installation against the organization and a writable live tab. It obtains the candidate and the current decision under the registry guard, releases the transaction for private inspection and rechecks authority and selections before returning. The list supplies the stable installation ID for current and past installations. An ordinary Disable preview still returns HTTP 200 without a removal section.

### Observed request and answer

The HTTP test client used a signed-in administrator and an attached WebSocket tab in the disposable Atlas fixture. Board had an optional connection to Catalog. A disabled installation of Tasks required Catalog. The installer socket was intentionally absent in this example. The request to `POST /api/v1/plugins/preview` was

```json
{
  "code": "atlas",
  "passport_id": "org.catalog",
  "installation_id": "bf15e944-3b28-4b53-ba57-1c158cb10584",
  "operation": "remove"
}
```

The HTTP 200 response included these fields.

```json
{
  "blocked": ["org.tasks"],
  "refusal": "needed_by",
  "review": "",
  "removal": {
    "required_by": [{"passport_id": "org.tasks", "title": "Tasks", "state": "disabled"}],
    "lost_calls": [{"consumer": "org.board", "provider": "org.catalog"}],
    "lost_pages": [
      {"id": "board:summary", "title": "List", "owner": "board"},
      {"id": "board:detail", "title": "List", "owner": "board"}
    ],
    "surviving_pages": [{"id": "board:home", "title": "List", "owner": "board"}],
    "storage_status": "unavailable",
    "reasons": ["needed_by", "storage_unavailable"]
  }
}
```

With Board alone, the fixture returned only the storage refusal. In the verified cases the notice covers managed data across all versions, including drafts and revisions, external responsibility and backups. Tests exercise mixed and external coverage as well as an unavailable worker.

### Checks run in the feature worktree

```bash
export UV_OFFLINE=1
.venv/bin/python -m pytest -q "$CORE"/tests/test_{plugin_removal_admission,plugins_marketplace,plugins_tokens,plugins_page,plugins_deploy,optional_marketplace,optional_connections,optional_access,optional_isolation,reference_lifecycle,optional_event_admission,event_preview,presence,follow}.py
.venv/bin/python -m pytest -q "$INSTALLER/tests/test_removal_inspection.py"
.venv/bin/python "$CORE/tests/removal_registry_postgres.py"
```

- All 264 core cases passed. The first run completed 260 and hit a network timeout while preparing the packaged events fixture. Repeating only the four setup errors with `UV_OFFLINE=1` passed all four using the cached build dependencies. The installer suite passed 27 cases.
- Fresh PostgreSQL 16 and upgrade from 0015 passed. In both, a real note insert and committed edit left verified release and layout evidence unchanged across three private inspections. Neither note text crossed the socket. The snapshot rejected writes and inspection created no scope rows.
- The HTTP and WebSocket tests covered revoked roles, Follow and return, historical views, exact-name correction, replacement and replay. A second tab observed a temporary required dependency after the first tab consumed its review. Its disappearance did not restore the original proof. The guarded confirmation itself remains in T025 and T030.
- Negative controls temporarily ignored a disabled dependent, trimmed typed names, ignored a mismatched release digest and omitted the tab revision from the proof. Each change failed just the corresponding test in its selection. All four checks were restored. Separate failing examples for inconsistent queue counts and failed optional consumers passed after correction.
- Ruff passed on the changed Python files. Mypy passed on 37 source files. The web and installer graph builders emitted valid JSON in memory. The web graph contains the preview and review actions. The installer graph contains the scope inspection. The confirmation check has no production caller at this checkpoint.

### Boundary

Only the isolated admission fixture binds the one-use check to the confirmation URL. The live server has no removal route, the real installer reports no ready worker and no data can be erased. The request, retry and completion paths already re-evaluate prerequisites under lifecycle guards. Regression tests exercised concurrent provider withdrawal at these decisions. The next checkpoint covers protected-reference inventory, event obligations and the guards used by confirmation. T026–T033 cover acceptance and the write cutoff. The desktop and phone interface is scheduled for phase 4.

## Phase 1 checkpoint · T018–T025

The baseline for this checkpoint is `4022576a`. All PostgreSQL data below belonged to disposable local fixtures. The deployment, public removal route and cleanup worker remain outside this checkpoint.

### Observed behavior

- An installation with an unused target passed review. Replaying the same inventory with a new operation ID produced `reference_unverified` and no review proof. The HTTP response contained no target key, lifetime, private history or hidden count. Owners, disabled consumers, uncertain saves, replacements and pending releases were exercised in both directions. A verified link between two surviving participants stayed usable.
- A real wheel with a reference target was inspected through the private Unix socket using its release login. A read under the core session's locks returned the same inventory as the preview. A different operation or epoch produced no usable evidence. The registry held no open transaction during these calls. Note inserts and edits left the scope unchanged.
- Two independent reference databases exercised partial acquisition and a lost acknowledgement after a local hold committed. Recovery rechecked registry selections under new session guards. The disabled survivor reopened exactly once. The departing participant and an unrelated operation remained fenced. The recovery test supplied registry rows for the two outcomes. Admission, reads and recovery used the actual PostgreSQL logins and SDK actions.
- A renewed subscription did not hide an older unresolved revocation. A plugin that both sends and receives had its continuing subscriber checked first. One position blocked removal while two incoming positions appeared as consequences, including one in flight. A missing period or inconsistent reply failed closed. An unaffected plugin required no active delivery extension.
- The restart case submitted a real event to a normal receiver and the journal through the packaged extension. After shutdown the fixture wrote the history of the committed transition and a same-release reinstallation without notifying intake. At startup both old positions became ineligible. Two new positions remained open. A second startup preserved all four records, timestamps and grant identities. A separate interrupted acknowledgement retried on intake recovery without replaying on every idle tick.
- Five independent release connections waited at the attachment, event append, permission, deployment and ordinary write locks. PostgreSQL reported all five waiters before the simulated commit. After a lost reply none could select the departing installation with `plugin_write_selection`. Refusal, rollback, timeout, interruption, a different organization and abandoned locks were checked separately.
- The proof changed when the subscriber period or the affected delivery identities changed at a constant count. It stayed stable when only the append boundary changed. The test-only admission route still permits an exact-name correction and consumes the matching review before the next check.

### HTTP example

The in-process HTTP adapter used a live administrator tab, the Atlas fixture and controlled private inspections. The same two pending deliveries led to different decisions for the sender and receiver. These are excerpts from the responses, with the nonempty proof omitted.

```http
POST /api/v1/plugins/preview
Content-Type: application/json

{"code":"atlas","passport_id":"org.catalog","installation_id":"7865c184-4c9d-49f3-ac54-30524d5c8f7d","operation":"remove"}
```

```json
{"refusal":"pending_events","pending_events":2,"review":"","removal":{"closing_deliveries":0,"closing_in_flight":0,"reference_status":"clear","reasons":["pending_events"]}}
```

The same endpoint for `org.board` with installation `0d4d6b83-fb06-4e28-a730-4170341d1336` returned HTTP 200 with a proof and the following fields.

```json
{"pending_events":0,"removal":{"closing_deliveries":2,"closing_in_flight":1,"reference_status":"clear","reasons":[]}}
```

### Focused checks

```bash
export UV_OFFLINE=1
CORE=packages/maxitor/maxitor-core
INSTALLER=packages/maxitor/tools/plugin-installer
.venv/bin/python -m pytest -q "$CORE"/tests/test_{plugin_removal_admission,plugins_tokens,reference_lifecycle,reference_preview,reference_blockers,optional_event_admission,event_preview,optional_connections,optional_marketplace,optional_event_periods}.py
.venv/bin/python -m pytest -q "$INSTALLER"/tests/test_{removal_inspection,loop}.py
.venv/bin/python -m pytest -q packages/maxitor-extension-events/tests/{test_event_retention,test_delivery_worker,test_skip_event}.py -k 'pending_journal or ended_period or timeout_and_detached or during_a_retry or closing_position or late_reply'
.venv/bin/python "$CORE/tests/removal_registry_postgres.py"
```

- The main selection passed 159 cases and the added packaged restart test passed separately. The installer passed 33 cases and the event extension passed six. Three affected core cases passed again after adding the expected hold epoch. Fresh and upgraded PostgreSQL 16 runs passed, including renamed schemas.
- Five temporary faults each failed only the intended test in its selection. They omitted a superseded revocation, treated an unrelated pair as a blocker, accepted a previous inspection ID, omitted the original recipient period and disabled startup reconciliation. All changes were restored.
- Ruff passed on changed Python files. Mypy passed on 23 source files. In-memory graph generation succeeded for web and installer. The tracked graphs are due after the remaining phase checks.

### Remaining integration

T026–T033 will bind original write identities, run the guards and separate-store holds in the acceptance command, persist the versioned cutoff with its scope, notify recipients after commit and expose the command. No test above issued a production removal or deleted plugin data. The concurrency and restart fixtures deliberately supplied the state that this future command must commit.

## Phase 1 · T026–T033 · Acceptance and cutoff

The administrator in a writable Atlas tab submitted the exact name, passport, installation and the one-use proof to `POST /api/v1/plugins/remove`. Both enabled and disabled fixtures returned HTTP 200 with `{"state":"removing"}`. Replaying either request returned 409. The test inspector reported worker capability. Actual installer capability stays off until discovery runs in phase 3. No worker ran or erased a row.

- The accepted scope and cutoff have one change time. A forced error after inserting the scope rolled back both. A new required dependency, changed delivery digest, unavailable worker, or changed physical definition invalidated the review. The board recipient notification used its original period after commit.
- Fresh and upgraded isolated PostgreSQL 16 runs passed. The core selection passed 232 of 235 initially. Three failures found that the journal step had discarded the interval delta. All eight affected tests then passed, including both handovers. Thirteen focused cases passed after review validation cleanup. The disposable mutation that omitted the layout digest caused just its intended failure, with five other acceptance cases passing.
- Forty installer tests passed. Ignoring a historical writer or accepting a wrong admission epoch each failed one test with 39 passing. A separate-store hold records the immutable operation and expected epoch in a private deployment marker until guarded reconciliation. Releases with no proven cutoff fail closed.
- The SDK passed 66 focused cases. Seventeen reference model cases passed after accounting for the new selection resource. Notes passed 287 tests, with 143 repeated after preserving the clock on duplicates. Tasks, Calendar and Projects exported their guarded writers. Old receipts, delayed writes, recovery, cancellation and settlement were checked after the organization lock. Omitting the original installation, release or link admission check failed its specific test in isolated copies.
- Gateway and presence checks passed 195 cases, including a retry of the child process startup case. Core web passed 142 cases and four panel history checks, and the panel router passed five. A stale request to `POST /p/notes/api/atlas/items` created no item or history. A fresh request created “New” and returned 200. Omitting the original delegated identity or the enabled period each failed just its intended check. These focused results do not include the Docker image review or the closing browser run.

## Phase 2 · Bounded cleanup and progress

- The core selection passed 46 cases (DDL, batch and progress), the installer passed 34 inspection cases, and all 17 SDK schema checks passed. Fresh and upgrade runs of the isolated PostgreSQL registry passed again with actual core foreign keys. Ruff, mypy and pylint passed on the phase sources.
- The separate PostgreSQL 16 `--batch` case verified two releases from reviewed wheels. Alpha had 5,006 physical records. Each release had 2,501 revisions of one item, a live item and a dependent row. The first history ran as 1,000 + 1,000 + 501, the second as four batches of 600 and one of 101. Twelve nonempty transactions reduced the totals to 2,503 and then zero. A forced rollback preserved the dependent row. The installation was still removing at zero. No worker finalized it.
- Beta kept its rows, including reused keys and the large 80,000-row relations, and could write between batches. The backup remained unchanged. No external erase operation exists on this path. Physical progress was read once per snapshot with a deadline, including an unavailable count and a zero awaiting verification.
- Rolled-back PostgreSQL plans used `note_versions_pk` for the first 1,000 keys, `note_versions_no_overlap` for the existence and matching delete probes, `note_versions_from` for the count, `note_tag_i1` for the child lookup and `note_pk` for the parent. Deleting many revisions of one key used about 83,460 shared block hits in that plan. This is indexed access, with no latency claim.
- Removing the tenant condition in the collision trial crossed organizations. Omitting `valid_from_at` deleted more than one revision. Both isolated trials failed at the intended assertion and rolled back. Ignoring namespace, local or remote key columns, an ambiguous declaration or the SDK inventory each failed its dedicated test. Substituting zero for missing evidence or accepting a stale progress identity each failed one test with five passing.

## Phase 3 · Discovery, recovery and completion

- The isolated `--worker` case used a batch of two records and a 15 ms pause. Alpha accepted at 13:57:52.454302 UTC. Beta picked up at 13:57:53.224503 and finished at 13:57:55.016290 while Alpha was blocked. Alpha recorded pickup at 13:57:55.902180, actual takeovers at 13:57:57.123408 and 13:57:59.069938 and one completion at 13:57:59.639569. Discovery and busy duplicates changed no history.
- Interrupted pickup, an open deletion transaction and interrupted finalization left durable work intact. Alpha went from 14 to 11 to zero scoped records. Losing the advisory lock on a live session now invalidates its transaction before commit. Dropping this check reproduced an incorrect commit. A changed historical layout withheld progress and completion. A record discovered in final verification required another batch. A stale run left the new installation untouched.
- The configured worker test observed four pauses of 7 ms with 3, 2, 1 and 0 records left, each outside a transaction. The first pickup recorded no takeover. The original requester was resolved from the installation history even after a rename. Reinstall and ordinary Drop remain distinct.
- The typed logger captured the original start, two actual Alpha resumptions and one terminal event for each organization in their respective tests. The installer used the core graph and existing sender. As with other unoffered core events, subscribers receive only organization journal metadata. The operator and installation remain in authorized history and typed core facts. An unavailable intake produced the existing writer alarm without undoing completion.
- The 26 installer checks, 11 worker cases, two HTTP start cases, 39 history/page cases, 139 related deployment, reference, storage and extension cases and 20 targeted integration cases passed, with overlaps. Eleven earlier tests exposed the need to keep strict unlock checking scoped to removal claims. Five isolated scheduling controls and five history or install controls failed just their intended cases. Omitting the final probe failed the late-row case with the other ten worker cases passing. The worker and batch PostgreSQL selections passed on the completed fixture.

## Phase 4 · Private confirmation, dependencies and status

Clean npm install, TypeScript, 26 removal tests and 7 administration tests passed. Both production asset checks passed. The 22 fixture names match the approved preview.

| Approved states | Production surface and check |
| --- | --- |
| installed, details, checking, readonly, denied | PluginsPage, DetailsPanel and PluginRemovalDialog. Installed opens first. Only enabled and disabled rows offer a review. Loading and lost authority have no submission. Follow has no private sheet. |
| required, protected, pending, unavailable, delivery, changed | RemovalEffects and PluginRemovalDialog. Required consumers include disabled rows. Hidden references disclose no object or count. Release and delivery obligations are distinct. Obsolete reviews discard the proof. |
| confirm, ready, disabled, subscriber, long | PluginRemovalDialog, exact name gate and removalScope. Blank local input, no automatic submission. Managed, external, mixed and backup boundaries, saved pages and closing deliveries. |
| removing, resumed, unknown, removed, market, fresh | PluginRemovalStatus, installed rows and independent marketplace decisions. A verified completion differs from a zero awaiting verification or a failed installation dropped. Lost replies use the original installation ID. |

Four interaction tests cover Escape and Follow, a late preview, double confirmation with a stale review, and simultaneous optional and recipient effects. Negative control: defaulting a missing remaining count to zero failed only the unknown case in the 22-state selection. Restoring nullable progress passed. Browser evidence is reserved for the pushed commit.

## Phase 5 · Packaged acceptance

The four drivers passed together on 29 December 2026 on a disposable two-organization PostgreSQL 16 stand. Run `tests/events_host/stand.py check --root "$ROOT" --group removal` from maxitor-core with the repository interpreter. The redacted removal.json contained all four results (15,839 bytes, SHA-256 `5b8c504a921fdbf74e1f79edc6833c0dc7950ebe456e24a68a42fe57331e40cd`). Total elapsed across drivers was 184.106 seconds. These are local observations on pre-release builds.

| Driver | Seconds | Observed outcome | Fault that the check rejected |
| --- | ---: | --- | --- |
| Review · SC-002 | 61.207 | Cancel, wrong tab, name or organization, Follow, revoked authority and a competing decision left the original data intact. Both required installations appeared. Installing, enabled, disabled, removing and awaiting completion blocked. Failed history was droppable. Two optional links disappeared without losing the two independent records. | Omitting installing from the blocking states broke the dependent check. |
| Obligations · SC-003 | 65.380 | A hidden use stayed private. The owner and consumer saw a hold while release was pending. An unrelated Calendar link survived. Removing the observer and Event Log closed two deliveries each. A late reply left a new approval untouched. | Replacing release pending with active, omitting in-flight work or changing the approved generation each failed its check. |
| Isolation · SC-001, 004, 006 | 34.076 | 51 source files matched across two compatible releases. Alpha's 10,050 physical records reached zero in 28 commits, at most 1,000 per commit. All prior Beta records survived, including 2,501 matching keys. The intended new publication left 40,002 items and 40,002 item versions. Backup unchanged, external batches zero, ambiguous ownership refused. | Allowing a batch of 1,001 or changing a byte of the compatible release was rejected. |
| Recovery · SC-005 | 23.443 | A lost response still committed. A competitor saw busy. Independent process and database interruptions gave three takeovers, nine single-record batches and one completion. Acceptance 14:49:14.409 UTC, pickup 14:49:14.619, takeovers 14:49:18.026, 14:49:18.883 and 14:49:20.699, finish 14:49:20.827. The original requester survived. A changed layout stayed held, a late finalizer was stale and the startup fence advanced once. | Substituting zero for an unknown count failed on the rolled-back progress. |

The indexed plans touched 21 shared blocks for lookup, 50 for count, 18,529 for version history and one for the foreign key. Independent stores were exercised by the focused suite. Removing a driver, authority result, recipient outcome, foreign key plan or claim evidence failed aggregation. Adding a URL also failed. All deliberate faults were removed. The journal's initial installation is attributed to GrantJournalAction. Two positive cases exposed its rejection before the fix. All 13 scope and batch checks, nine journal tests and two wheel checks then passed. A stale receiving identity failed its intended control.

### Reproducible Notes example · T070

Use a disposable organization (Atlas in the sender case), a current administrator tab, the installer, Events, enabled Notes and the Optional observer subscribed to Notes. Review Notes, then offer ItemRenamedEvent followed by ItemAddedEvent with the first acknowledgement held. Confirmation using the old decision returned HTTP 409 with `error=pending_events`. A new preview reported two pending events, one awaiting acknowledgement. Allow both replies. The earlier decision now returned 409 with `error=stale_review`. Preview again, supply the fresh proof and exact `notes` to `POST /api/v1/plugins/remove`. The real response was HTTP 200 `{"state":"removing"}`. After completion the independent observer still had both delivered rows and its counter was two. In the recovery case the installer resumed after restart without another confirmation. In the isolation case the old gateway returned 404, a stale confirmation returned 409 and the new installation opened with no items.

The separate browser selection covers the approved desktop and phone states using the isolated marketplace and controlled responses for exceptional states. Execution and screenshots belong to the pushed revision alongside CI.

## Phase 6 · Release and independent exercise

The three PostgreSQL 16 checks (registry, batches and worker) each occur once in the local and CI test selection. The packaged group and the core browser journey stay separate. All 73 runner and compatibility checks passed. Removing the worker selection in a temporary copy failed exactly its new registration check. Eight wheel dependency and reference checks passed. The supported runtime uses Maxitor 4.28.0, SDK 2.5.0, installer 1.11.0, runner 1.4.9, core web 1.26.0, web 1.34.1, panel 0.20.0, Notes 0.23.0, Event Log 1.4.0 and four fixture releases at 1.1.0. All 13 changed versioned levels were checked. AOA remains at `5036ae06c76c0b896b02c8d2df01fbf029586978`.

The generated migration and grants matched 0016 and its copy in the 4.28 wheel byte for byte (4,694 bytes). All eleven graph exports matched the staged tree. Ruff found no release-file errors. Applying extra source-only checks to scripts and tests outside their configured scope reported the same six Pylint and ten mypy findings on the parent and updated files. The documentation checks caught stale version examples, receipt code and two chapter links. After corrections all 64 tutorial checks and all 16 event and reference guide checks passed across their focused runs. All 612 relative links in the changed guides resolved.

### SC-008 · Independent administrator, author and operator

A second participant followed the published instructions against a new disposable Atlas installation using live HTTP, a second writable administrator session and a controlled installer interruption. Disabled Projects 1.1.0 still yielded `needed_by` with no proof. After removing that empty dependent, disabling and enabling Notes preserved the publication and the private draft. `Notes` returned 409 with `name_mismatch`. The exact `notes` returned 200 with `{"state":"removing"}`. Stopping the installer inside a batch and restarting it preserved the requester and request time (14:59:36.457782 UTC). A resumed operation completed once at 14:59:38.758011 UTC with zero left. A further scan and reinstall kept exactly that history.

The first independent proxy request after reinstall exposed an omission in the guide. The private gateway needs the new page's installation binding. The [gateway instructions](../../docs/plugins/core-api.md#gateway) now explain it. Missing and stale bindings returned 404. With the new binding, `GET /p/notes/api/atlas/lists/list_items` returned HTTP 200 `{"entries":[],"next":null}`. The former publication and draft were absent even at their prior moment. The author identified every distinct verified managed version and the external owner's responsibility. The operator retained the hold when evidence was missing and identified the trusted artifacts needed for recovery. Both disposable stands were stopped.

## Pull request checks

The first packaging check caught installer actions leaking into the web graph through shared response types. Their wire schemas now stand alone. The rebuilt graphs passed the action ownership test. The browser fixture now includes the removal policy module used by the shared client.

The Follow exercise caught a separate layout bug. A private sheet could resize the observer’s inert profile even when all input stayed private. The panel now marks the entire dialog private. In a two-account diagnostic the profile stayed 882 × 650 on desktop and 375 × 449 on a phone, rounded to the nearest pixel. The browser exercise compares both dimensions to the profile before confirmation within one pixel. Removing the flag caused exactly one failure among the 27 focused web tests.

The [reference walkthrough](../095-protected-plugin-references/quickstart.md) now includes the separate owner schema tests. Omitting the file failed just the selector check. All five guide checks and all 68 tests selected by the corrected SDK command passed locally.

Two Python 3.14 CI runs timed out before the first delivery in the [worker exercise](../../packages/maxitor/maxitor-core/tests/test_event_worker_launch.py). The verified extension had already been imported when the writer built its graph. Delivery immediately rebuilt that graph. A cold local Python 3.14 measurement took 1.004 seconds to reach the receiver, including 0.835 seconds for the two builds. Reusing the writer’s machine took 0.575 seconds in a separate run. The local runs did not reproduce the CI timeout. Counting graph builds failed just the worker test on the old code. The receiver must still get position one within five seconds. On a generation change the worker must still stop within three seconds and release the unresolved queue head.

The local browser status, dedicated desktop and phone evidence and PR CI belong to the exact pushed commit. They are reported on the pull request.
