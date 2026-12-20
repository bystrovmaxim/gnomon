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
| 1 | T002–T005. Three SDK files, three core files, CLI and packaging. Compare equivalent author and registry inputs. |
| 2 | T011–T015. Registry, migrations, permissions, routing, replay and costs in 15 files. |
| 3 | T029–T034. Changes, delivery, recovery and diagnostics in 16 files. |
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
