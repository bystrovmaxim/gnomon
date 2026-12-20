# Verification · Protected references between Maxitor plugins

## Phase 1 · Declarations and compatibility

The starting code is `9d06bd6e402208f1755e1d4abefb35c14613485c`. The approved technical decisions and work plan are in `c3e841a8c5be5331089c82cd68229a95a50725df`. The pinned AOA revision is `5036ae06c76c0b896b02c8d2df01fbf029586978`. The local environment uses CPython 3.12.4.

The final pre-implementation analysis covered 16 requirements, eight measurable outcomes and 17 scenarios. All nine [review decisions](plan.md#review-decisions) have corresponding tasks. There were no remaining critical findings. All 16 specification checklist items passed. This is document evidence only.

### Focused checks

Run from the repository root on this branch. The [guide](quickstart.md#focused-checks) keeps packages in separate invocations.

```bash
uv sync --frozen --all-extras --all-packages
export SDK=packages/maxitor-plugin-sdk
export WEB=packages/maxitor/maxitor-web
export CORE=packages/maxitor/maxitor-core
uv run --frozen --extra dev pytest "$SDK/tests/test_reference_passport.py" "$SDK/tests/test_passport_6.py" "$SDK/tests/test_optional_event_rules.py" "$SDK/tests/test_event_passports.py"
uv run --frozen --extra dev pytest "$WEB/tests/test_plugin_check.py"
uv run --frozen --extra dev pytest "$CORE/tests/test_reference_admission.py" "$CORE/tests/test_optional_connections.py" "$CORE/tests/test_optional_event_admission.py" "$CORE/tests/test_event_processes.py" "$CORE/tests/test_passport.py" "$CORE/tests/test_optional_deploy.py" "$CORE/tests/test_plugins_deploy.py" "$CORE/tests/test_plugins_check.py"
uv run --frozen --extra dev pytest "$CORE/tests/test_reference_preview.py"
uv run --frozen --extra dev pytest "$CORE/tests/test_migration.py" -k '0015 or migrator_runs_platform'
uv run --frozen --extra dev pytest "$CORE/tests/test_event_handover.py" -k controlled_renewal
node scripts/sync-status-disks.mjs
node scripts/sync-mockup-icons.mjs
```

### Design review

On 2026-12-20 the maintainer explicitly approved all four [interactive flows](contracts/lifecycle.md#design-review) for both sizes. Obtain new approval for any changed design. Use the links on a local HTTP server rooted at the repository.

| Flow | Desktop | Phone |
| --- | --- | --- |
| Tasks, Projects and Calendar | [Approved](mockup/index.html?scenario=task&size=desktop) | [Approved](mockup/index.html?scenario=task&size=phone) |
| Notes publication, rollback, inspection and opening a saved link | [Approved](mockup/index.html?scenario=blocked&size=desktop) | [Approved](mockup/index.html?scenario=blocked&size=phone) |
| Plugin details and change review | [Approved](mockup/index.html?scenario=plugin&size=desktop) | [Approved](mockup/index.html?scenario=plugin&size=phone) |
| Operator inspection, retry and repair | [Approved](mockup/index.html?scenario=recovery&size=desktop) | [Approved](mockup/index.html?scenario=recovery&size=phone) |

Chromium exercised all 57 preview states in the nested workspace at both sizes, including 72 dialog views. No errors or horizontal overflow remained. Inspected narrow and wide renderings, keyboard focus, Tab, Escape and return to the draft after a refused publication or rollback. Both production icon checks passed. Preview and Reset start a fresh example. Use the workspace tree to keep edits across panels.

To try the shared state, open the blocked publication. **View links** shows Task 42 and Project 15. Choose **Back to draft**, **Cancel**, then remove the Review brief in Tasks. Publish the draft again. Only Project 15 remains in the refusal. Remove its Project brief and repeat publication. The result is **Published as v13**. This is an interactive model. The private packages and database-backed journey belong to Phase 4.

### Findings and results

The focused groups covered 323 distinct passing cases after corrections. Only changed or failing cases were rerun. SDK had 123 cases, the CLI 30, core admission and regressions 153, HTTP preview 12, migration 4 and controlled grant renewal 1. Ruff passed on 47 changed Python files. Mypy passed on 37 sources including the core schema module. Both copies of core passport 2 matched, the new SQL matched the offline snapshot and migration files 0013 and 0014 stayed unchanged.

- Before the new checks, an already deployed wheel could pass activation after a digest or declaration change. All four altered inputs failed the new assertions while the intact case passed. Re-reading the selected wheel and comparing its types and uses inside review corrected this. A failed history write rolls back the release.
- The installer now checks visible owner distributions under the catalog lock. The local checker reports an incompatible optional owner without treating it as an unrelated required dependency. The target core version participates in that decision.
- Changing the selected owner or consumer re-evaluates the direct relationship. A controlled switch can obtain a peer's live approval from the core. Missing, revoked or mismatched evidence cannot authorize it. Reissuing the grant changes the compared generation. The installer receives no additional database privileges.
- A process-local negative control bypassed the SDK declaration membership test. Exactly the two required and optional variants of the undeclared relation case failed, while 45 others passed. The process exited and the unmodified implementation passed the SDK checks. The preview cases also exercise revoked access and changed selections.
- On synthetic local projects, `maxitor plugin check tasks --core 4.27.0` returned unchecked without owner evidence. Adding `--reference-owner item.whl` returned compatible. With `--reference-owner product.whl` the optional check reported `incompatible (optional use inactive)` and exited 0. The required check on `projects` exited 1 for the same wheel.

The graph build updated Maxitor, plugin-installer and plugin-runner. The other eight graphs were unchanged. No reference operations are exposed by this phase.

## Phase 2 · Protecting a published object

The focused checks covered 56 SDK cases, 73 core cases, 29 Notes cases and 11 gateway and Notes client cases. The fresh and populated PostgreSQL 16 installer trials passed with real role logins. The Notes web type check passed. Ruff checked 102 Python files and mypy checked 88 sources. Four offline builds with different hash seeds produced identical SQL manifests.

- Two signed clients reserved the same published note. Publishing its removal returned HTTP 409 with `reference_in_use` and a target locator. No private source label, count or draft entered that response. Separate inspection returned only readable links and discarded the answer if the selected version changed. Removing the last protection allowed a fresh publication. A refused rollback also retained the revision and draft.
- One removed note can be restored with Keep note. With multiple removals the editor can revert an individual change in the draft. A reopened identifier received a new lifetime. A forced failure between guard and revision rolled both back.
- Both orderings of an initial reservation against deletion and cancellation ran against PostgreSQL. Dropping the generation lock in an isolated process broke the intended reservation race. Ignoring reserved protections failed the designated refusal case and left the other 28 Notes cases green.
- Faults in body binding, admission update privileges and the second selection check each broke their corresponding test. The unmodified checks passed. No test needed access to a production installation.
- The graph build updated Maxitor, Notes, plugin-installer and plugin-runner. Seven graphs stayed unchanged.

## Phase 3 · Saving, retrying and repairing a link

The consumer persists its intent before reserving a target. Its local edit, slot version and remaining work share a transaction. Immutable routing hints let recovery request current identities. Only matching organization and installation UUIDs permit a retry. Service credentials stay outside this storage.

- Both generation references share the slot and organization keys. The two new SQL checks first failed on absent consumer structures. The corrected manifest, column privileges, distinct previous generation, dictionary values, partial loads and inverse associations are covered in `TestConsumerSchema`.
- All 18 focused core operator and discovery cases passed. Identity discovery worked with a current member and a service for the declared owner. Another organization, an unrelated installation and a disabled owner could not be selected. Removing automatic test tab binding produced the expected 403 on a repair request without a tab.
- The four internal operator calls and the separate consumer service request passed through the token exchange and runner. An isolated process stopped binding the reason to the authorization ticket. Only the request tampering test failed. The other 17 cases passed. The unmodified implementation rejected changes to the reason, operator, attempt or generation.
- Five PostgreSQL owner intervention cases covered missing, confirmed, stale and cancelled operations and an interrupted audit write. Only the proven cancelled reservation was eligible. Failure before the audit write rolled back the cancellation. Retrying the same ID reproduced the first receipt. A further consumer-to-owner case exhausted automatic retries, rescheduled an existing step, verified the cancellation again and sent it with no local transaction open.
- The marketplace keeps link effects inside the approved details and review. Eight selection cases exercised the API. The client checks covered recovery, refusal, confirmation and private Follow content. Removing the second permission check broke just the intervention case. Removing the disabled peer from the period comparison broke just its selection check.
- The SDK exercises covered 25 consumer and recovery scenarios. Losing the response to a local commit did not repeat the edit. Distinct slot updates survived concurrently. An old worker could not acknowledge a newer claim. Removing that check failed its one race and preserved the control. The corrected affected cases passed.
- All 17 focused lifecycle, event handover and optional deployment checks passed. The legacy release with no references initially failed an unconditional dependency check. Making the declaration conditional in preview and review preserved the existing deployment. Removing approval by mutation failed one case and preserved four controls.
- PostgreSQL 16 verified maintenance while a writer held the admission lock, idempotent backfill, a populated return switch, another organization and the refusal of incomplete restores. A first adoption without draining the old writer remained blocked. The deployed role and a real plugin configuration drove the switch.
- Ruff passed on 117 Python files. Mypy passed on 109 sources. The affected actions and resources passed the scoped Pylint checks.
- The graph build updated Maxitor, Notes, plugin-installer and plugin-runner. The seven other graphs stayed unchanged.

## Phase 4 · Packaged participants and database checks

The [packaged commands](quickstart.md#packaged-stand) built Maxitor 4.27.0, SDK 2.4.0, Notes 0.22.0, Events 1.5.0 and three private consumer wheels at 1.0.0. Python 3.12.4 ran the suite. The TypeScript checks compiled all three panels. The fixture installer issues separate roles, service keys and deployment identities. Each login was tested for its own permitted columns and the absence of access to other schemas.

The Tasks author check returned `unchecked (no owner evidence)` without the Notes wheel and `compatible` with it. Both exited 0. Nine release comparisons plus a check without owner evidence covered author checks, installation and updates, including an indirect dependency, an unknown type and an obsolete SDK. A changed extracted file failed the integrity check. A delivery paused in `NotesStorage.lock_mark` while its duplicate finished. The two acknowledgements left one receipt and one accepted invitation.

### What the two layouts proved

In one layout the participants used distinct schemas in the same PostgreSQL cluster. In the other, Notes and the core stayed together while the consumers ran in a second cluster without the core tables. The two runs had the same four participant definitions and four distinct database roles. Both used real HTTP and gateway tickets with the delivery loop stopped. The independent fixture data and fault controls are confined to the private stand.

- **SC-001.** Task 42 and Project 15 opened the same published note after its text changed. Three attempts to remove it failed with HTTP 409 and `reference_in_use`. First both links were present, then only Projects, then Projects was disabled. Re-enabling it and releasing its link left the draft intact. The next explicit publication wrote revision 3. A late attachment blocked overwrite and a bulk delete. Giving up the conflicting deletion preserved the other editor's text. A rollback retained history, and a restored identifier received a fresh lifetime.
- **SC-002.** Calendar alone protected a note. The Notes code, wheel digest, schema and effective configuration stayed identical after the installation. Tasks could work without Notes. Projects was refused until Notes was present.
- **SC-003 and SC-004.** Both orders of reserve against delete and reserve against cancel finished without an unprotected saved link. One same-slot update won. Separate targeted runs verified that both changes to distinct slots won in each layout. Both cross-slot foreign keys refused the wrong generation. The opaque keys `team/7` and `team%2F7` stayed distinct. Lost replies, reordering and restarts left only the last attachment for 7 → 8 → 9 and none for 7 → 8 → empty. Another owner continued serving its consumer.
- **SC-005.** The administrator saw two sources, the restricted member one. When a source stopped, its details were omitted. Revoked access, a forged identity, missing direct authority and the same source key in a second organization gave no access to the original note. No note text or private source titles appeared in the owner's protection records.
- **SC-006.** Migration waited for the old writer and accounted for the pre-existing publication once. Five removal and maintenance decisions checked live and pending uses. A compatible Tasks 1.0.0 → 1.0.1 → 1.0.0 transfer preserved them. An incompatible switch was refused. An incomplete restore stayed closed until both sides agreed. One other organization stayed unchanged. Missing evidence, a live link and a stale review returned 409. Verified cancellation returned 200. All four attempts were audited.
- **Negative controls.** Omitting the admission lock exposed the undrained writer. Dropping the removal-proof condition failed the delayed confirmation case. Both process-local changes were removed before the successful exercises.

### SC-007 · Owner decisions

Run `uv run --frozen --extra dev python "$HOST" check --root "$RUN_DIR" --group references`. The `cost` section in each layout of `references.json` holds the measured values, storage sizes and query plans. The table reports throughput in decisions per second. The last three columns are in milliseconds. The last column is the longest sampled database lock wait. A zero means the sampler observed none. The report also times the complete locking statement.

The stand used PostgreSQL 16.14 (Debian 16.14-1.pgdg13+1), arm64, 14 logical CPUs, 100 database connections allowed, Notes pool capped at 10. Seed 140. Each fresh organization had 32 confirmed links from exactly 1 or 32 independently installed consumers. All consumers were stopped before timing. After 100 warmups, each case made 1,000 decisions. Of these, 800 refused a protected deletion and 200 allowed an unrelated removal. Each attempt rolled back to keep the workload stable. This measures the SDK guard, pool checkout and transaction, excluding HTTP and the cost of publishing a revision.

| Layout | Consumers | Workers | Protected targets | Decisions/s | Median | p95 | Observed lock wait |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| shared | 1 | 1 | 1 | 307.4 | 3.024 | 4.636 | 0 |
| shared | 1 | 1 | 32 | 303.7 | 3.048 | 4.665 | 0 |
| shared | 1 | 16 | 1 | 874.8 | 19.361 | 24.073 | 12.367 |
| shared | 1 | 16 | 32 | 1655.2 | 9.379 | 13.628 | 0 |
| shared | 32 | 1 | 1 | 246.8 | 3.808 | 5.867 | 0 |
| shared | 32 | 1 | 32 | 260.5 | 3.508 | 5.542 | 0 |
| shared | 32 | 16 | 1 | 398.4 | 33.914 | 89.985 | 65.499 |
| shared | 32 | 16 | 32 | 1611.8 | 9.667 | 14.073 | 0 |
| split | 1 | 1 | 1 | 279.2 | 3.262 | 5.244 | 0 |
| split | 1 | 1 | 32 | 292.2 | 3.169 | 4.797 | 0 |
| split | 1 | 16 | 1 | 621.4 | 26.36 | 36.276 | 30.277 |
| split | 1 | 16 | 32 | 1236.9 | 12.624 | 18.511 | 0 |
| split | 32 | 1 | 1 | 314.3 | 3.019 | 4.22 | 0 |
| split | 32 | 1 | 32 | 322.8 | 2.923 | 4.152 | 0 |
| split | 32 | 16 | 1 | 873.2 | 19.344 | 24.022 | 11.909 |
| split | 32 | 16 | 32 | 1647.8 | 9.534 | 13.303 | 0 |

All 16,000 decisions completed without retry or consumer requests. The measured plans used the target and active protection indexes. Each case added 2,048 released history records. The size of the owner protection table and its indexes across the organizations in a layout ranged from 1,146,880 to 8,593,408 bytes. A published read and a text-only edit followed by publication made zero target-lock or blocker lookups. This run establishes observations for the local stand. It sets no deployment latency threshold.

The first load harness opened one direct connection per worker while the Notes web pool was still active. That could exceed the version role limit of 20. Returning the web pool and using the same 10-connection cap for the owner workload preserved the role limit and included the queueing cost.

The [browser journey](quickstart.md#browser-and-release-evidence) is registered for the isolated stand. Its live checks run on the pushed commit. The mockup approval and package checks above do not establish browser results.

### Additional acceptance checks

- The separate denial checks exposed a gap in recovery logging. A deliberately missing proof failed the new scoped-record assertion while a request without a writable tab stayed blocked. All 18 cases in `uv run --frozen --extra dev pytest "$CORE/tests/test_reference_repair.py"` passed after the fix. In both storage layouts the three unauthorized or unproved attempts produced records in `maxitor.references.interventions` with the actor, organization, installation, operation, generation, attempt, observed state, decision time and reason code. The free-text reason and review proof stayed out of this log. The sole eligible cancellation produced an owner audit row with the original operator statement. An attempt evaluated by the owner and refused there keeps its own refusal row, as checked in Phase 3.
- The separate slot-race and schema-comparison checks also passed in both layouts. Unrelated slots accepted two changes concurrently. An index added solely to the isolated test altered exactly the schema comparison. Dropping it restored the result.
- All seven cases in `node --experimental-strip-types --test "$CORE/web/tests/reference-recovery.test.ts"` passed. A queued retry is reported as scheduled until the owner confirms the outcome.
- Ruff passed on 53 Python files. The scoped operator type and lint checks passed. After these tests, `UV_OFFLINE=1 ./update-graphs.sh` rewrote the Maxitor graph. The other ten exports stayed identical.

## Phase 5 · Author and operator verification

### SC-008 · Reproduce a blocked deletion

A second author followed the [published walkthrough](../../docs/plugins/protected-references.md#run-one-local-author-and-operator-check) in a fresh layout on the prepared local stand. The built SDK checked the four declared uses. Tasks and Projects can each use a note. Calendar can use a note and a task. No changes to the owner were needed.

The first publication returned `409 reference_in_use`. The target was still in its slot. Once the author removed the attachment and settled the release, the same draft became revision 2. The walkthrough verified the existing publication and all live uses under a write hold, repeated adoption, performed five removal and maintenance preflights, refused an incompatible switch and exercised a compatible switch in both directions. The one-sided restore stayed closed until the inventories agreed. The four recovery results matched the [operator contract](../../docs/plugins/core-api.md#inspect-and-repair-a-reservation).

| Evidence | HTTP | Effect |
| --- | ---: | --- |
| Missing record | 409 | Keep the reservation |
| Live use | 409 | Keep the reservation |
| Stale review | 409 | Require a new inspection |
| Verified cancellation of the exact operation | 200 | Release the reservation and record the operator's reason |

The [guide checks](quickstart.md#browser-and-release-evidence) passed 89 cases, including the real SDK and CLI wheels, tutorial excerpts and the acceptance commands. In an isolated process, changing the documented stale-review error broke only the repair example. The quickstart control stayed green. The unmodified page passed. The disposable packaged stand stopped cleanly.

### Release and check coverage

- Core 4.27.0 includes core web 1.25.0, maxitor-web 1.34.0, installer 1.10.0 and runner 1.4.8. SDK 2.4.0 supports plugin passport 7. Notes 0.22.0 includes web 0.13.0. Tasks, Projects and Calendar each ship as private 1.0.0 wheels on the test stand.
- The packaging, template and CI selection checks passed 25 cases over eight built distributions. Earlier assertions still expected passport 5 and older SDK ranges. Correcting those assertions preserved the compatibility cases. Omitting the SDK reference manifest from a test wheel failed the packaging check. The import check caught all three forbidden dependencies in isolation. The package boundaries, changed Python files and `uv lock --check --offline` passed.
- The fresh and populated PostgreSQL 16 script was missing from the normal test selection. The amended selection runs it once per test job. The long isolated matrix remains a separate acceptance exercise. The [graph configuration](../../graph-builder.toml) covers all eleven exporters, including the combined Maxitor graph, Notes, installer and runner. After the component version changes, `UV_OFFLINE=1 ./update-graphs.sh` reported eleven unchanged graphs.
- The published commit carries its own CI and local browser status. The focused desktop and phone journey is verified separately on that same commit. The figures above cover the pre-publication checks.

### Corrections after the first check run

- The initial Python 3.12 and 3.14 jobs identified the same 57 failing tests. Historical passport fixtures now carry only the declarations supported by their format. The template and the command line exercise the actual format 7 release. The old SDK, dependency and version refusal cases remain in the suite.
- The installer determines the direct participants before acquiring reference locks. All seven restore-selection tests passed. In a separate process, omitting the organization check failed exactly the foreign-selection case. Both the clean database and the populated upgrade passed. The compatible and legacy switch tests covered migration, rollback and recovery.
- The three private consumer packages implement the same read-only Follow contract. Their contract tests enforce organization and member checks. The host captures the private draft before a permissions refresh can unmount the frame. Notes restores the editor's form and opaque locator without persisting the list of sources.
- The Maxitor and installer graph exports changed. The other nine remained identical. The compiled SDK examples, packaged CLI checks and documented test selectors passed. The complexity, maintainability, type, lint and tracked-secret checks passed with the existing thresholds. The obsolete Notes storage exception was removed.

### Restart and release timing

- The desktop journey exposed a connection to an old port during a quick restart. Before the fix the new test found both addresses during container removal. The two control cases passed. With the addresses withdrawn first, all 26 runner and plugin checks and both loop checks passed. Only the runner graph changed.
- On the phone, the last link disappeared from the visible list about 0.8 seconds before Notes received the release. An immediate publication correctly returned HTTP 409. The test now waits for the receipt for that exact operation and generation in the private consumer. The focused replay recorded three refusals followed by HTTP 200 on the first attempt after release. No fixed sleep or automatic publication retry is needed.
- The phone Follow screenshot revealed an unavailable card after the controls locked. Checking the next card read caught HTTP 403 on the old tab revision. The shared fixture editor now locks immediately and reloads on the host's confirmed revision. The focused browser check passed with HTTP 200 on the new revision, the task visible and all write controls disabled.
