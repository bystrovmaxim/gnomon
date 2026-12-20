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
