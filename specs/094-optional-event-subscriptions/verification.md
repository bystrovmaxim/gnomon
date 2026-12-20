# Optional event subscriptions · verification

Baseline `b9a41695` with AOA `5036ae06`. Design commit `fbd417ff`. The [#95 delivery contract](../091-plugin-events/contracts/delivery.md) keeps the durable admission decision, subscriber queue, transactional receipt and manual skip. [#143](contracts/delivery.md) adds a continuous permission for a particular optional match within an organization. Static compatibility grants no permission.

## Expected results

These are targets for the [transition table](spec.md#transition-decisions). Evidence follows separately.

| Change or interleaving | Expected observation |
| --- | --- |
| Provider unknown | A valid subscriber passes local review. Verification waits for a contract. No installation or delivery is triggered. |
| Listed only, disabled, missing installation or incompatible connection | No coverage. Other subscriber features still work. |
| Two rules, one compatible | One eligible rule. Show the reason for the second. |
| One rule naming two events, one missing | Zero eligible names until both match a single release. |
| Start, gap, restore | Writes just before 10:00, at 10:00, at 10:15 during the gap and at 10:20 after reconnection yield 0, 1, 0, 1. Replays add zero. |
| Outage or missing acknowledgement | Keep the head and retry under its original authority. The receipt protects the saved effect. |
| Compatible change | Surviving matches retain their start, ID, positions and receipts. Newly available matches start at approval. |
| Planned withdrawal, including provider disablement | Count each stranded position once, including in-flight work. Refuse at three. Draining the queue requires fresh review and confirmation. |
| Change required ↔ optional | In either direction, one affected position blocks. Zero allows a fresh switch with unrelated work retained and no historical delivery. |
| Revocation | Only the core can close a grant. Three affected positions close with the revocation reason and no skips. Two core events progress. A stale grant opens nothing. A fresh one opens a new period. |
| Disable or remove subscriber | End its whole delivery period. Preserve effects. #94 owns physical removal. |
| Revocation before disablement or reverse | For positions 41–43, reasons count 1 revoked and 2 whole-period ends versus 0 and 3. Restart and reversed notices never change a reason. |
| Intake before switch or reverse | Review sees the accepted position or intake sees only the new selection. No split decision. |
| Failed or cancelled switch | Prior version, starts and ordered work survive. No switch is scheduled. |

Each interval links two distinct installations using one organization key. Test both inverse collections. Check entity-only reads, wrapper ownership and declared action calls. Use separate standalone and mixed observer releases. A separate journal grant remains independent.

## Checks by phase

Follow the [focused commands](quickstart.md#focused-checks) with one owner per test.

| Phase | Checks and evidence |
| --- | --- |
| 1 | T002–T005. Four SDK files, four core files, CLI and packaging. Compare equivalent author and registry inputs. |
| 2 | T011–T015. Registry, migrations, permissions, routing, replay and costs in 16 files. |
| 3 | T029–T034. Changes, delivery, recovery and diagnostics in 19 files. |
| 4 | T051–T060. Packaged PostgreSQL matrix, clean install and populated upgrade. |
| 5 | T061–T065. Isolated marketplace browser journey and defect review. Keep its evidence separate from the pushed-commit browser status. |
| 6 | T066–T072. Guide checks and reproducible author and operator examples. |
| 7 | T073–T076. Package versions, graphs and changelogs. CI and local browser status require a later authorized push. |


## Phase 1 · Release declarations

### Failing cases and restoration

The first focused selections failed in the SDK (10 cases), the registry and admission checks (9), the CLI (1) and the wheel round trip (1). The old passport check refused direct optional sources. The registry returned driver records and there was no shared review action. The wheel fixture also needed its duplicate YAML anchors removed before the archive reader could reach the declaration check.

The missing-provider tests exposed an extra unclaimed named input. A mixed receiver test showed that an early missing mandatory source could hide a later broken route. The SDK now checks every local receiver before comparing sources. A separate registry test caught an unfiltered handover read. The same restriction now protects pending work, delivery tokens and receiver lookup. A missing contract can no longer silently discard an inactive declaration. Draft rejection before admission requires a conditional AOA dependency. Five early refusals failed with an unconditional dependency and passed with the conditional declaration.

In a temporary SDK copy, checking only the first name of a group broke the existing required-source check and the optional grouping check. Restricting the defect to optional sources failed only `test_optional_rules_and_indivisible_list_keep_exact_release_evidence` (1 failed, 89 passed at that point). Restored the original module and verified the expanded group below. The checkout never used the defective copy for a build.

### Results on the local candidate

Run the [phase 1 commands](quickstart.md#focused-checks) with `--frozen`. The four groups cover 180 distinct cases.

| Group | Passed | Observation |
| --- | ---: | --- |
| SDK | 93 | Direct identity, isolated releases, private events, tuple coverage, grouped rules, conflicts, mixed receivers, malformed fields and old passports |
| Core | 43 | Real action machine with a recording database, immutable release review, typed relations, one owner transaction, rejection, setup and rollback |
| Author CLI | 22 | Error-list compatibility, exit codes and deferred messages |
| Event packaging | 22 | Built archives, deterministic service graphs, action ownership, exact grouped declarations and receiver evidence |

The affected installer and journal checks also passed. The commands below identify the additional cases without counting overlapping admission cases twice.

```bash
uv run --frozen --extra dev pytest "$CORE/tests/test_plugins_check.py" "$CORE/tests/test_plugins_deploy.py" "$CORE/tests/test_journal_grants.py"
uv run --frozen --extra dev pytest tests/packaging/test_wheel_install_smoke.py::test_event_sdk_boundary
```

The first three files cover 98 additional cases. The seven package metadata cases used the six wheels built by the packaging group and a local SDK wheel. Both Maxitor extras require SDK 2.3 while existing plugin floors are unchanged. Ruff passed on the changed Python files and mypy passed on the affected modules with `maxitor/core/schemas.py` included explicitly. Both forms of the inventory statement parsed with pglast. The dependency lock passed `uv lock --check --offline`.

The final `./update-graphs.sh` run wrote Maxitor, plugin-installer and plugin-runner. The first two export the shared admission action. The runner gained only the resource relationship to `PluginOptionalDependencyCoreEntity`. Its component version is 1.4.7. The web and installer versions are 1.33.0 and 1.9.0. The other eight exports were unchanged.

### Equivalent author and registry inputs

Use `test_optional_inventory_matches_author_and_nested_marketplace` to create the six isolated projects. With `CASE` pointing to the empty catalog case, the command returned 0.

```console
$ maxitor plugin check "$CASE" --core 4.26.0 --event-catalog "$CASE/catalog.json"
events.receives[0] run.aoa.maxitor.notes → /events/created · pending — provider contract unavailable
the plugin fits maxitor 4.26.0
```

| Evidence | CLI and registry | Draft |
| --- | --- | --- |
| No wheel | Pending | Accepted |
| One matching wheel | Compatible at 0.4.0 | Accepted |
| Two matching wheels | Separate checks at 0.4.0 and 0.5.0 | Accepted |
| Wrong short name | Incompatible, expected other and found notes | Accepted |
| Integer in place of text | Incompatible at fields.title | Accepted |
| Broken local route | Wrong receiver route, CLI exit 1 | Rejected |

The reverse-order check also accepts a provider with an incompatible optional consumer. A corrupt saved payload digest still fails. Standalone event declarations and journal approval remain separate. The tests exercise static admission only. No live optional delivery or organization grant is enabled. Real PostgreSQL period checks belong to phase 2. No shared demo or deployment was used.


## Phase 2 · Scoped intake on PostgreSQL 16

The two registry scripts passed for a fresh installation and a populated upgrade, including the renamed schema.
A self-link, a cross-organization pair and an overlap all failed. The installer could end a period once but
could neither reopen it nor record a revocation or acknowledgement. Rolling the transaction back left no
selection or period. A disposable migration without the distinct-endpoints check failed on the self-link.

The events wheel preserved the original three migration files. A forced failure during migration 0004, a
successful retry and a second start left all seven existing queues at position 41, mark 41 and next position 42.
Only a timeout, invalid receipt or failed send established historical failure evidence. A mutation treating
an offline lookup as a failed send broke just the upgrade test. The private wrapper borrowed the same connection
at two depths. The owner rolled back the combined allocation.

With test periods seeded in the isolated registry, the 10:00 start, 10:10 withdrawal, 10:15 delayed write and
10:20 restoration produced the expected gap. Replays preserved even the decisions with no destinations.
New full access did not widen an older named projection. A change of dependency kind reset only that source.
The authorization check ran under the same organization guard through the extension's durable decision.
Marketplace transitions do not open periods during this phase.


The 98 focused cases passed (55 core and 43 extension), plus both PostgreSQL registry scripts.
The warmed core request with two receivers took 20 driver calls. The private queue used nine calls for one,
five and five warmed recipients in each of the required and optional runs. A deliberately missing check of
the expected revoked identity failed just the stale-grant case out of 31 registry tests. Ruff and mypy
passed on the changed code. The four affected graphs were regenerated.



## Phase 3 · Selection, dispatch and administrator recovery

The maintainer reviewed and approved the three [mockup groups](mockup/index.html) in both sizes
before implementation. The 31 scenarios were opened on desktop and phone. The UI uses open plugin
details and the existing confirmation flow. The live browser journey remains a separate phase 5 check.

| Focus | Passed | Observed result |
| --- | ---: | --- |
| Marketplace, deployment and event preview | 83 | Both installation orders, separate and grouped offers, inactive explanations, reverse effects and confirmation scoped to the queue boundary. Three positions with one in flight withheld confirmation. |
| Handover | 7 | Both changes of dependency kind blocked exactly one pending position behind an unrelated core head. Both succeeded after drain. Failed copies and activation rolled back. Incompatible changes did not pause the writer. |
| Extension binding | 6 | A required-only release accepted events 1.4. The optional rule required 1.5 even under a broad range. A worker with a pending ledger could not start. |
| Delivery and application lifetime | 16 | Four queues recovered independent receipts. A lost reply after selective settlement left exactly three revoked and two unresolved positions with no skip. Reconciliation retried while idle and stopped on shutdown. |
| Delivery tokens | 3 | Checked original authority and expiry at the worker boundary, including a missed disablement. |
| Worker, skip and SDK receipts | 20 | Terminated a PostgreSQL backend during dispatch, reclaimed the head, preserved the 41–43 ordering, and obtained 1/2 and 0/3 for the two closure orders. A compatible new path survived review. |
| Administrator operations and receiver access | 9 | Repeated resolution stayed idempotent. A different actor, stale period or regrant could not authorize the original position. |
| Client access, status and requirements | 18 | Checked the typed presentation of grouped effects, server skip permission and unavailable status. |

Removing the queue append boundary from the review proof failed only the intervening-arrival test.
Before the binding check, the optional activation test alone accepted 1.4 unexpectedly. A receipt mutation
produced effects at 41, 42 and 43 instead of 41 and 43. The other two SDK receipt cases remained green.
The skip-authorization mutations failed just the revoked-authority case (eight other Python cases passed)
and just the client permission case (17 other cases passed). The real rules were restored. The 162 focused
cases include 144 Python cases and 18 client tests. The separate graph-ownership case, web type check,
mockup icon and disk checks, Ruff and mypy passed. Targeted Pylint still reports deployment complexity
and a local import in the registry wrapper. These remain in the phase 5 closing checks.

All database checks used disposable databases. The extension graph test also checks the shared selection and
queue review in both the core and installer. The extension keeps its own queue resources and settlement actions.



## Phase 4 · Packaged receiver and populated upgrade

The [isolated stand procedure](quickstart.md) uses a private root, PostgreSQL 16, the actual core migrations
and a reviewed set of wheels. The observer's **Events processed** card was approved for desktop and phone
in all four states. The fixture is absent from the public offers. The required format 5 control is unchanged.

The focused `test_event_wheels.py`, `test_example_subscriptions.py` and `test_events_host.py` run passed
41 cases in 15.26 seconds. Doubling the effect failed only the receiver receipt case. Bypassing unpacked byte
verification failed only the pinned release case. The restored tree passed both. A no-op lock broke the race
check. Omitting the in-flight position broke the planned change count. Resetting the old queue heads from
position 2 to 1 failed the migration comparison before recovery.

The standalone CLI returned zero twice. Two rules waited for verification without the catalog and two were
compatible with the catalog. The mixed release needed the independent writer. The following digests identify
the exact wheels in this run. The stand verifies both the archives and extracted files before use.

| Role | Reviewed wheel | SHA-256 |
| --- | --- | --- |
| grouped | `maxitor_test_optional_observer-3.0.1-py3-none-any.whl` | `d5cfdd7a7d033cf78e8052094f2efc4617a4227ed5e3f8cb3310988256d4c0de` |
| mixed | `maxitor_test_optional_observer-2.0.0-py3-none-any.whl` | `6a706a8b506465732f675c53999e7388639b44dae4f695ef05f1a71e47b370e4` |
| optional | `maxitor_test_optional_observer-2.0.1-py3-none-any.whl` | `5c5ad51da685fd5e0975ff7d79d1522cfdcde4e88ee09f56cec8948f7419e272` |
| overlap | `maxitor_test_optional_observer-3.0.2-py3-none-any.whl` | `adf88bf95768eb99ee92c0c0d3ec54a17306f0985dc5f25b889765194aec0acc` |
| reordered | `maxitor_test_optional_observer-1.0.2-py3-none-any.whl` | `b2b00246e418eb28a64f48bc469ed82024777cf4d308965a2dacfdfc9c346bd7` |
| repair | `maxitor_test_optional_observer-1.0.1-py3-none-any.whl` | `58f8f63e05d12c467b7e66e4312a27e8ae2627e2388a1bf406085af9a1445114` |
| separate | `maxitor_test_optional_observer-3.0.0-py3-none-any.whl` | `39d0d779ab2472d090d95d53f4c251a6a74654a6b371fb387d4a9a149b88b901` |
| standalone | `maxitor_test_optional_observer-1.0.0-py3-none-any.whl` | `04b44ef6d67499244dfb87a66cbec1dbf1276acf126625a28cf3412dfde7c89d` |
| wildcard | `maxitor_test_optional_observer-1.2.0-py3-none-any.whl` | `b17789f8f97180aa8b2975f7b749da039a0f9c7b7d7fae054350aadd2f5ede60` |
| withdrawn | `maxitor_test_optional_observer-1.1.0-py3-none-any.whl` | `fb8c39eec10ddc6af2349bf92b4ff27ffc3673557791798a64babb833afcb7e6` |
| writer | `maxitor_test_optional_writer-1.0.0-py3-none-any.whl` | `26c91d682405d0ed2fdbd6234d4f861ec37f49c79c29108d58adf94455b0f2c8` |
| writer_additive | `maxitor_test_optional_writer-1.1.0-py3-none-any.whl` | `14aac55195261d8a6d2d5d0edb3809a7413faf7ba629436235f185f9b8a93516` |

The optional group completed in 4 min 36.628 s wall time. This includes the disposable databases, signed
calls, migrations and restarts. It is a correctness exercise, not a latency benchmark. The observer uses
its real SDK receiver. For independent progress in the failure cases the transport acknowledges other
recipients. The upgrade exercise instead runs packaged Notes and Event Log. The old database is prepared
with the first three 1.4.0 migrations and seeded historical positions, without launching an old binary.

| Case | Observed outcome |
| --- | --- |
| Atlas and Birch | Subscriber first without a listing or implicit grant, then listed and still inactive. Provider first in Birch. Two connected rules in each after approval. |
| Time and replay | 0, 1, 0, 1 copies at the four boundaries, two saved effects, none in Birch and no new positions on restart. |
| Rule composition | Separate 1 → 2, grouped 0 → 1, overlapping 2 → 2. Respectively 3, 2 and 2 deliveries with zero backfill. Two old named inputs stayed narrow. One new input used the full envelope. |
| Both permission changes | One blocker then zero. One unrelated position preserved in each direction. Zero delayed and one fresh copy. |
| Competing transactions | PostgreSQL confirmed both lock orders. Selection first gave zero copies. Intake first gave two attempts and one saved result. Rollback preserved the 10:00 start. |
| Planned loss | Counts 3, 3, 0, 1, 0 included one live call. One explicit skip and one confirmed disablement. No automatic disablement. Independent journal and Birch counts 2 and 1. Worker loss and cancellation gave three attempts and one saved result. |
| Trusted loss | Three revoked and two core deliveries. A late result did not reopen permission. No gap copy, one fresh copy. Ending journal access closed only its own pending position. |
| Mixed positions | 41 delivered, 42 revoked, 43 delivered. Whole disablement ended all three. Racing notices produced 1 revoked and 2 ended, or 0 revoked and 3 ended, with zero skips. |
| Both populated upgrades | The three prior migration records, saved marks 2 and 2, original grant and two Notes effects survived. Two lost acknowledgements recovered. Event Log reached three entries and the new observer one effect. Replay made zero copies. |

The four writing-time IDs in order were `0194214e-ccff-7dac-b2c8-048e24330c47`, `0194214e-cd00-713f-b93c-6340acd02be8`, `0194215c-88a0-7414-b770-465165c3aa78`, `01942161-1c80-787d-b7c5-4600575a4821`.
Only this run's disposable containers were stopped. No credentials or event bodies are retained here.


## Phase 5 · Installation and recovery in Settings

### Ownership of checks

The focused commands cover every file named in T002–T005, T011–T015 and T029–T034 once. After splitting
out the optional cases there are 10, 16 and 19 files respectively. The split keeps the original required
delivery coverage and the focused skip and permission checks. The regular
[check run](../../scripts/check_run.py) discovers Python tests under their owning package and covers the
core client unit tests. The two standalone registry migration commands and the private marketplace journey
have their own evidence here. They do not substitute for the separate pushed-commit
[browser check](../../scripts/check_before_pr.sh) or CI.

The deployment worker now rechecks the original attempt timestamp under lock. Without this comparison an
old worker enabled a requeued attempt with the same version. The mutation failed only
`test_requeued_same_version_does_not_inherit_a_worker_from_an_earlier_attempt` (49 cases passed). The restored
deployment, inventory and marketplace selection passed 218 focused cases. After the test split 23 SDK,
74 core, 22 extension and 19 host cases passed in their respective selections. These groups overlap, so
they are not added together. The fresh and upgraded registry migration check passed on PostgreSQL 16.
Radon found no new exceptions or over-limit methods or modules. Changed Python files passed Ruff.


### Live marketplace on the isolated local stand

Ran the [browser procedure](quickstart.md) on the phase 5 tree over `27e4a200`, with Maxitor 4.26.0,
SDK 2.3.0, events 1.5.0, Notes 0.21.0, standalone 1.0.0, mixed 2.0.0 and writer 1.0.0.
The file outbox and private upload flow used unique throwaway organizations, with no public fixture offers.
The Docker engine had exhausted its automatic address pools. Dedicated bridge subnets were provided only
for this stand and an interrupted Docker Desktop run was repeated on a new database. The final
`node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --optional-events` exited zero.
No SQL edits or mocked responses advanced a delivery.

The cold installation exposed a race between the backend and the first frontend request. The check now
waits for both gateway addresses. Follow's persistent notification can cover the footer. The journey dismisses
it through the normal button, uses the Stop confirmation and checks keyboard activation and focus on Cancel.
Both the active and inactive rules, the long digest, the recovery details at 375 px and production icons passed.

| Check | Actual result |
| --- | --- |
| Standalone | The plugin worked at zero with two inactive rules. Cancelling the Notes install kept one installation. Confirmation activated two rules. The real item and rename raised the page and API counts to 1 and 2. |
| Mixed | Four pending including the required writer at the head. Three were affected by disabling Notes. No confirmation was issued. Both detail views showed the same queue. |
| Authority | A member received 404, an unrelated organization or wrong head 409, and the administrator following in a read-only tab 403. No protected fields appeared. |
| Recovery | Cancel retained the head. One accepted skip and two repetitions returned the same fact. After replacement of the private receiver backend, all three Notes positions drained. The source remained enabled and the counts showed four effects and one skip. |
| Stale decision | A second administrator added one item while the first review was open. An in-flight skip failed. Disable returned 409 before and after drain. Only fresh confirmation returned 200. Enabling started a new period and the next item raised the count to six. |

Rebuilding the 12 non-browser stand releases after adding browser-only identities left all 12 digests
unchanged. The test application's control module is inserted only into private mixed and writer builds.
The verification driver stopped its own stand after recording these outcomes.


## Phase 6 · Guides checked against distributions

The three focused invocations used `uv run --frozen --extra dev pytest -q` with
`tests/scripts/test_event_guides.py` (11 passed), `tests/scripts/test_plugin_core_api.py`
(9 passed) and `tests/scripts/test_tutorial_quotes.py` (63 passed). The earlier guides failed the new
checks. In isolated copies in memory, changing the 10:10 disconnect to 10:12, changing the documented
skip position from 41 to 42 and removing the second standalone catalog argument each failed only the
corresponding test in its file. The source pages remained intact. Ruff and the link checks passed.

Follow [chapter 17](../../docs/plugins/tutorial/17-depending-on-another-plugin.md#subscribe-to-an-optional-provider)
in a clean environment with the wheel set from [setup](../../docs/extensions/events/setup.md).
The extension check against the built Maxitor 4.26.0 wheel reported events 1.5.0, seven settings
and three sockets. The SDK 2.3.0 CLI compared the private releases against the actual catalogs.

| Input | Exit | Result |
| --- | --- | --- |
| Standalone with no catalog | 0 | Two pending checks |
| Standalone with Notes 0.21.0 | 0 | Two compatible rules |
| Mixed with only Notes | 1 | Required writer missing |
| Mixed with both catalogs | 0 | Required writer and Notes available |
| Separate and grouped against writer 1.0.0 | 0 | One compatible and one incompatible rule versus one incompatible group |
| Undeclared `io.example.missing` | 1 | Invalid declaration |

Reading the packaged report as shown in the tutorial gave `[0, 1, 0, 1]`, two effects and zero replay copies.
The operator steps follow the live phase 5 run above. Its real pages and HTTP replies independently showed
three Notes positions blocked out of four, no permission to skip as a member or read-only follower,
a single saved skip across repeated confirmations and four saved effects after receiver replacement.
Those results came from the browser and plugin API without SQL. The documentation check reused that
live record.


## Phase 7 · Release boundaries

From `31a99733` the release review compared every changed package and component with `b9a41695`.
The seven levels are Maxitor 4.26.0, plugin SDK 2.3.0, events 1.5.0, core web 1.24.0, Maxitor web 1.33.0,
installer 1.9.0 and runner 1.4.7. The core web manifest and both lockfile entries agree.
`uv lock --check --offline` passed. Events remains a separate private distribution outside the workspace.

Build the three wheels with `uv build --wheel --out-dir "$OUT" packages/<package>` for
`maxitor`, `maxitor-plugin-sdk` and `maxitor-extension-events`. Inspect their METADATA,
the extension passport and archive members. The five extras that bring in the SDK require
`>=2.3,<3`. The events distribution requires `maxitor[core]>=4.26,<5`, matching its passport.
Neither private test plugin is a workspace member, wheel dependency or file in these three wheels.
The [wheel review](../../packages/maxitor-extension-events/README.md#review-the-wheel) passed.

The focused action ownership test in `tests/packaging/test_event_contracts.py` initially failed alone
beside the local action and writer checks. The shared plugin directory loads through its callers, so it
omitted the internal `ConfirmEventAccessAction` from all service exports. Moving that action unchanged
into the core's own actions directory exposed it in exactly one graph without adding a public entry point.
The ownership test and 14 period tests passed. `./update-graphs.sh` processed all eleven exports.
Only Maxitor, installer, runner and events differ from the baseline. The three core exports
exclude the private fixtures and the extension's actions.

The deployment, registry, server and authorization modules passed the targeted Pylint check.
While tidying the release examples, moving the imports out of a quoted self-contained test broke
only the chapter 17 quotation (71 other checks passed). Restoring the inline example fixed all
11 affected checks. The release notes preserve the dates of the first entries for these versions.


## Phase 8 · Review on PR #151

On `7b1b4229`, the local browser run passed all three steps. Chromium, Firefox and WebKit passed layout,
room pointers and Follow, with worst pointer offsets of 0.012, 1.784 and 1.824 px. Event Log passed both
live and cold reads at 1,000, 10,000 and 100,000 entries. The largest live update took 1,554 ms.
This browser status belongs to that commit only.

The Versions job reported a missing version source for the observer. Running
`version-gate check --base origin/main` from the CI revision `e0052e7d` reproduced it.
Both private projects have their own Python metadata. Adding a Python version manifest beside each
`pyproject.toml` passed the same check in an isolated copy, without changing the repository rules.
Each test project starts at 1.0.0. Calling `build` from `events_host/optional_build.py` in a fresh
directory and comparing the wheel bytes with the phase 4 stand found twelve identical archives.


## Phase 9 · Full check run findings

The two Python jobs agreed on the same five failing steps. Package boundary checks, Ruff, Pylint and
mypy passed on the affected code after routing the four imports through the core intake contract.
The controller now builds the private loss request and returns only the acknowledged periods.
A mutation returning the requested IDs instead failed only the new partial reply case (six others passed).
The ten focused event and lifespan test files passed all 74 cases. All eleven graph exports were unchanged.

The migration test now expects the fourteenth plugin step. Omitting it failed only the ledger test.
The installer test runs the PostgreSQL text cast in SQLite syntax and checks both version IDs.
Returning the plugin ID instead broke exactly the enabled and disabled variants.
The two restored selections passed 81 and 21 tests respectively.

The production administration block was missing from three style sections. The panel check moved
from one failure to four passes. In software-rendered Chromium all 108 before and after screenshots
and computed layouts matched across desktop, phone preview and a mobile viewport. The production
styles still follow the shared block in the frame. The status disk check passed.

The scanner flagged three verified historical migration digests, one reproducible contract digest
and the literal test session value. Regenerating the fixture contract reproduced its exact bytes.
Only these five findings entered the reviewed baseline. The normal scanner passed.
