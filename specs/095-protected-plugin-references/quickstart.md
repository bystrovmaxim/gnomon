# Verification guide · Protected plugin references

[Plan](plan.md) · [Acceptance criteria](spec.md#measurable-outcomes) · [Contracts](contracts/declarations.md)

Use a clean checkout at the commit under test. The [verification record](verification.md) gives the versions, results and negative controls. To check a single plugin integration, start with the [author guide](../../docs/plugins/protected-references.md) and [core API](../../docs/plugins/core-api.md#protected-reference-requests). The full matrix below exercises concurrency, lifecycle and recovery across installations.

## Prepare

Use Python 3.12, uv, Node 22, the pinned AOA checkout and local Docker with PostgreSQL 16. Start with no database overrides in the shell. Use a new owned temporary directory, an independent stand and loopback addresses only. Keep credentials and raw databases out of reports.

```bash
git submodule status external/aoa
uv sync --frozen --all-extras --all-packages
export CORE=packages/maxitor/maxitor-core
export WEB=packages/maxitor/maxitor-web
export SDK=packages/maxitor-plugin-sdk
export NOTES=packages/maxitor-plugin-template
export HOST="$CORE/tests/events_host/stand.py"
export RUN_DIR="$(mktemp -d)"
```

Before implementing any affected fixture or screen, show the maintainer every [desktop and phone mockup](contracts/lifecycle.md#design-review), including nested states, blocker inspection and opening the published note. Record the maintainer's explicit approval per flow and size in T015. A changed flow requires fresh approval. Check the production assets independently.

```bash
node scripts/sync-status-disks.mjs
node scripts/sync-mockup-icons.mjs
```

## Focused checks

Run each group once during its own phase. Keep separate package invocations. Add the named new files to test discovery. Preserve the legacy paths shown alongside them.

```bash
# Phase 1
uv run --frozen --extra dev pytest "$SDK/tests/test_reference_passport.py" "$SDK/tests/test_passport_6.py" "$SDK/tests/test_optional_event_rules.py" "$SDK/tests/test_event_passports.py"
uv run --frozen --extra dev pytest "$WEB/tests/test_plugin_check.py"
uv run --frozen --extra dev pytest "$CORE/tests/test_reference_admission.py" "$CORE/tests/test_optional_connections.py" "$CORE/tests/test_optional_event_admission.py" "$CORE/tests/test_event_processes.py" "$CORE/tests/test_passport.py" "$CORE/tests/test_optional_deploy.py" "$CORE/tests/test_plugins_deploy.py" "$CORE/tests/test_plugins_check.py"
uv run --frozen --extra dev pytest "$CORE/tests/test_reference_preview.py"
uv run --frozen --extra dev pytest "$CORE/tests/test_migration.py" -k '0015 or migrator_runs_platform'
uv run --frozen --extra dev pytest "$CORE/tests/test_event_handover.py" -k controlled_renewal

# Phase 2
uv run --frozen --extra dev pytest "$SDK/tests/test_reference_schema.py" "$SDK/tests/test_reference_owner_schema.py" "$SDK/tests/test_reference_owner.py" "$SDK/tests/test_plugin_schema.py" "$SDK/tests/test_handled_events.py"
uv run --frozen --extra dev pytest "$CORE/tests/test_reference_gateway.py" "$CORE/tests/test_reference_follow.py" "$CORE/tests/test_reference_blockers.py" "$CORE/tests/test_plugins_tokens.py" "$CORE/tests/test_plugins_ddl.py"
uv run --frozen --extra dev pytest "$NOTES/tests/test_reference_guard.py" "$NOTES/tests/test_revisions.py" "$NOTES/tests/test_organization_auth.py"
uv run --frozen --extra dev python "$CORE/tests/reference_registry_postgres.py"

uv run --frozen --extra dev pytest "$CORE/tests/test_reference_admission.py" -k already_deployed_reference_release
node --experimental-strip-types --test "$CORE/web/tests/reference-gateway.test.ts"
node --experimental-strip-types --test "$NOTES/web/tests/notes.test.ts"

# Phase 3
uv run --frozen --extra dev pytest "$SDK/tests/test_reference_operations.py" "$SDK/tests/test_reference_recovery.py" "$SDK/tests/test_reference_interventions.py" "$SDK/tests/test_reference_intervention_delivery.py" "$SDK/tests/test_reference_schema.py::TestConsumerSchema"
uv run --frozen --extra dev pytest "$CORE/tests/test_reference_admission.py::TestConsumerSelection"
uv run --frozen --extra dev pytest "$CORE/tests/test_plugins_running.py" -k quick_reenable
uv run --frozen --extra dev pytest "$CORE/tests/test_reference_lifecycle.py" "$CORE/tests/test_reference_restore.py" "$CORE/tests/test_reference_repair.py" "$CORE/tests/test_event_handover.py" "$CORE/tests/test_optional_deploy.py"
node --experimental-strip-types --test "$CORE/web/tests/reference-recovery.test.ts" "$CORE/web/tests/plugin-requirements.test.ts"
```

Compare the compiled SDK installation manifest with the SQLAlchemy snapshot offline. Verify model columns, lifecycle values, association cardinalities, both attachment roles, tenant keys, privilege grants and installer collision failures. Check clean PostgreSQL and a populated pre-feature deployment. Use the real application roles and the actual organization clock. Exercise partial loads and rollback with a resource wrapper at two nesting depths. A nested attempt to own the transaction must fail.

- Verify action-local `Params` and `Result`, class-named files for shared types and wrappers, and public exports. Inspect the assembled graph and direct AOA base of each plugin resource. Exercise the named SDK methods on the same connection. Fail after closing a lifetime but before publication commits. Both changes must roll back.
- At the gateway send `team/7` as `key=team%2F7` and the distinct literal `team%2F7` as `key=team%252F7`. Expect exact round trips. Reject duplicate keys, changed queries and escaped separators in the path. Use fixture keys for this check. Notes uses UUIDs.
- Verify both non-cascading operation FKs against the unconditional attachment key. Try a different slot and organization in each role, a missing previous generation on replace and identical generations in both roles. Reject all four kinds of invalid data. Preserve several historical generations in one slot with only one current attachment.

## Packaged stand

Use the [isolated host](../../packages/maxitor/maxitor-core/tests/events_host/stand.py) for Phase 4. Preparation builds three private wheels from `tests/events_host/fixtures/` with separate passport IDs, backend identities, version records and frontend packages. `reference_projects` requires Notes. `reference_tasks` and `reference_calendar` can operate without Notes. These packages are absent from the default catalog. The file `$RUN_DIR/references/notes-wheel-path` contains the absolute path of the reviewed Notes wheel. The private manifest pins its digest.

```bash
uv run --frozen --extra dev python "$HOST" prepare --root "$RUN_DIR"
export CORE_VERSION="$(cat "$RUN_DIR/core-version")"
export NOTES_WHEEL="$(cat "$RUN_DIR/references/notes-wheel-path")"
export FIXTURE="$CORE/tests/events_host/fixtures/reference_tasks"
"$RUN_DIR/host/bin/maxitor" plugin check "$FIXTURE" --core "$CORE_VERSION"
"$RUN_DIR/host/bin/maxitor" plugin check "$FIXTURE" --core "$CORE_VERSION" \
  --reference-owner "$NOTES_WHEEL"
uv run --frozen --extra dev python "$HOST" run --root "$RUN_DIR" -- maxitor setup --profile "$RUN_DIR/events.yaml"
uv run --frozen --extra dev python "$HOST" start --root "$RUN_DIR"
uv run --frozen --extra dev python "$HOST" check --root "$RUN_DIR" --group references
```

Check that the first author run reports the missing optional evidence and succeeds. The second must match the owner. Run malformed, indirect, unknown type, old SDK and incompatible release cases with equivalent evidence in the author, installer and upgrade checks. Preserve the required plugin and event checks. The report at `$RUN_DIR/references.json` must distinguish both database topologies and all acceptance rows below. A skipped branch of the matrix cannot count as a pass.

Test one database first with distinct plugin schemas and logins. In the second topology leave Notes and core in A and provision consumers in B using the same trusted installer artifact. Use private per-version runtime configuration in the stand only. Assert actual database identity and effective role inside each participant. Reject cross-plugin and cross-tenant access. Use Tasks as a second owner of a task linked from Calendar. Neither fixture declares events. In a separate receipt case, verify that the [interruption barrier](../../packages/maxitor/maxitor-core/tests/events_host/failures/delivery.py#L80) reaches `NotesStorage.lock_mark` and a repeated invitation increments the count just once. For the reference cases, stop delivery after setup, keeping Notes' required extension installed. Verify that stalled event delivery never controls protection.

For a short, independent reproduction follow [one local author and operator check](../../docs/plugins/protected-references.md#run-one-local-author-and-operator-check) after the stand starts. It uses a fresh disposable database and checks the first refused deletion, publication after release, adoption and repair. Skip the full `--group references` run if you only need that walkthrough. It makes no change to an existing organization. Finish the check before stopping the stand.

## Evidence matrix

Use deterministic barriers and separate, genuinely concurrent transactions. Record observed IDs, decisions, row counts and committed revisions using sanitized identifiers. Tests may inspect each database independently. Plugin code cannot.

| Criterion | Exercise | Required observation |
| --- | --- | --- |
| SC-001 | Link task 42 and project 15 to published note 7. Edit and publish the text. Open both links in Now while both are active. Attempt deletion and inspect that first refusal separately. Remove the task link and retry. Disable Projects and retry. Re-enable Projects, remove the final link, wait for release and publish the deletion again. | Both panels focus the same note with its new text. Three refusals followed by one success. No partial publication, changed history or discarded draft on failure. Use separate cases for two slots, rollback, overwrite, bulk deletion, unpublished targets and historical copies. |
| SC-002 | Compare Notes wheel digest, installed code, normalized schema and effective configuration before and after connecting Calendar. Test both install orders and a plugin without declarations. | Four identical comparisons. Calendar alone blocks deletion. Legacy behavior is unchanged. A disconnected optional consumer cannot attach. |
| SC-003 | Pause a first reservation under lock, then start a deletion. Reverse the order. Race two replacements for the same version and for distinct slots. Delete a source, reopen a note with the old ID and deliver a delayed release after reattachment. | Only valid winners. No committed link points to a missing object. A stale decision changes zero later generations. |
| SC-004 | Interrupt before and after every local commit. Drop replies, duplicate steps, restart both sides and unlink during an outage. Run the [ordering cases](#ordering-cases). | One protection per saved use after reconciliation. No duplicates, late saves after a reported failure or stranded provable work. Unknown evidence stays protected. A separate healthy pair still works. |
| SC-005 | Use two organizations with identical keys. Try a forged origin, stale release, direct bearer, altered scope, revoked grant, wrong source and read-only Follow. Use a refusal locator, verify one of two sources, then revoke access or stop its visibility check. Replay the locator across organizations and after the lifetime closes. | No unauthorized change or disclosure. One visible detail becomes zero. No hidden count. A foreign or stale target yields the same opaque refusal. Still return a readable refusal. No private business text, titles or credentials in protection rows or logs. |
| SC-006 | Migrate populated data with a competing change. Disable each side when permitted. Switch forward and back with live and pending work. Restore one side and attempt destructive preflight on each participant and the organization. | Exact continuity or an explicit hold. Never switch to unverified data. Old selection survives refused changes. Other organizations remain unaffected. |
| SC-007 | Repeat each topology with 1 and 32 [independently installed consumers](#cost-comparison) in one organization. Use 1 and 16 concurrent workers against one contested target and then disjoint targets, with the same input sequence. | Compare throughput, median and p95 latency, lock wait, retries and footprint. No online consumer calls or unrelated installation scans on delete. Zero extra protection lookups for unrelated reads or edits. |
| SC-008 | A second author follows only the shipped owner and consumer guides. Exercise missing, stale, live and proven-cancelled operator interventions. | Reproduce a blocked and successful deletion. Exactly one repair succeeds. All four attempts have audit evidence. |

### Ordering cases

1. With no protection row, pause first reservation after the generation lock. Send proven cancellation, then let reserve finish. Reverse the order and repeat both calls. Expect zero active holds and no revival by replay. Preserve a different live generation.
2. Save 7 → 8 and delay confirmation of 8. Clear the slot, deliver the release of 8 first, drop its reply and restart. Verify the owner reports `released` and the consumer still proves both the save and the removal. Finish the release of 7 without reopening 8. Expect zero protections for the slot.
3. Repeat with 7 → 8 → 9. Confirm 9 and release 8 first. Expect only 9 to remain protected. Withhold the local proof or supply a cancellation or a response for another generation. The consumer must keep the earlier obligation pending until it has matching evidence.

### Cost comparison

Use the [private wheel builder pattern](../../packages/maxitor/maxitor-core/tests/events_host/optional_build.py#L118) on temporary copies of the Tasks template. Select a fresh organization for each case. Build and install 1 or 32 independently reviewed variants with distinct package and passport names, installation IDs and backend credentials. Reuse the approved interface. Keep variants outside the normal catalog and remove them with the test stand. The three interactive examples remain separate.

Before timing, attach through every participant. Compare the set of authenticated installation IDs recorded at the owner with the expected set in that organization. Reject a mismatch. Report the distinct count in `references.json`. Neither extra slots nor concurrent workers count as consumers.

For the cost comparison use a fixed seed, 100 warmup operations and 1,000 measured attempts per case. Count successful and refused operations separately. Report workload mix, reference density, database versions, host limits, evidence of indexed lookup on populated data and the command. Inspect query plans and gateway call counts, including a check with all consumers offline. Report timings without adding a latency threshold. Compare the [measured results](verification.md#sc-007--owner-decisions) with the same pool limit and workload mix. The measurements cover the owner's guard transaction, including pool checkout. They exclude HTTP and revision publication. Use separate end-to-end timings to estimate what a member experiences.

In isolation invalidate one invariant at a time, for example omit the pending-state check, ignore an old generation, or accept cancellation from a missing source record. Observe the intended focused failure, restore the condition and retain the green result. Keep private fault controls inside the harness. Do not publish a control route.

```bash
uv run --frozen --extra dev python "$HOST" stop --root "$RUN_DIR"
```

## Browser and release evidence

Use another dedicated checkout with a fresh `.core-stand` and available loopback ports. The [stand](../../scripts/core-stand.sh) must have a distinct name. Run this on the pushed commit with the approved mockups available.

```bash
export MAXITOR_STAND_CONTAINER=maxitor-references-140
export MAXITOR_STAND_DB_PORT=55540 MAXITOR_STAND_API_PORT=8140 MAXITOR_STAND_WEB_PORT=3140
export MAXITOR_STAND_MAIL=outbox
bash scripts/core-stand.sh events
```

In another terminal in the same checkout, wait for the application and run the focused journey. The disposable administrator belongs only to the two fresh organizations created on this stand.

```bash
export MAXITOR_STAND_CONTAINER=maxitor-references-140
export MAXITOR_STAND_URL=http://localhost:3140
export MAXITOR_STAND_OUTBOX="$PWD/.core-stand/outbox"
(cd packages/maxitor/maxitor-core/web && npx playwright install chromium)
node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --references
```

Install the private consumers through the marketplace. Run these checks with the approved desktop and phone flows, keyboard navigation, two accounts and Follow.

1. With both links live, publish a text edit. From Now, open the note from Tasks and Projects. Verify the same note, new text and focus in each case.
2. Try to publish a deletion with both links live. Inspect the retained draft and request details of that first refusal as the restricted reader. Verify one readable source, then none when verification is unavailable. Show no hidden count.
3. Continue the SC-001 deletion sequence as the authorized editor. Verify the second refusal after removing the Tasks link. Disable the private Projects release and wait for its two containers to stop. Verify the third refusal and the original comment. Re-enable Projects, remove its link, wait for the release receipt and publish the same draft once. Reopen the note under its old key and verify that the old link cannot open the new lifetime.
4. Start Follow on a task and check the next card read. It must use the new tab revision and return HTTP 200. Verify that the card stays visible and the editor, link controls and save button are read-only. Stop following and check that editing returns.
5. Use independent data for revoked read access, rollback with and without protection, interrupted editing, the reviewed operator journey and third-consumer installation. Verify no content is shown after revocation and no Notes reinstall is needed for the third consumer.

After each detach, the isolated test reads the matching operation and attachment generation in the private consumer's own read-only session. It waits for the owner to acknowledge that release. An empty list of visible links can appear earlier, including when the reader lacks access. The browser checks the list separately and makes one publication request per attempt.

The journey writes screenshots under `.core-stand/reference-evidence/<commit>-<time>/` for each viewport. Keep these private. Stop the foreground stand and run `bash scripts/core-stand.sh down` in the original shell with the same environment. The next run needs an unused stand name and a clean checkout. Keep the normal development database separate.

For Phase 5 validate the runnable documentation against built wheels and run the focused guide checks.

```bash
uv run --frozen --extra dev pytest tests/scripts/test_reference_guides.py tests/scripts/test_plugin_core_api.py tests/scripts/test_tutorial_quotes.py tests/scripts/test_event_guides.py
```

The private `maxitor-references-*` stand runs this journey as part of its full `check-core.mjs` suite too. Run one of those two entry points per stand. The focused journey is separate from `bash scripts/check_before_pr.sh`. Start that existing browser check immediately after each authorized push, alongside CI on the same commit. Keep evidence from each phase with the command, exact packages and pass or refusal outcome. Never attach credentials, raw stand state or private data.
