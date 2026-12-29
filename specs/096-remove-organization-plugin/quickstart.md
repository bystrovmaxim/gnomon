# Verification guide · Remove one organization installation

[Plan](plan.md) · [Outcomes](spec.md#measurable-outcomes) · [Review](contracts/administration.md) · [Admission](contracts/admission.md) · [Cleanup](contracts/cleanup.md)

The `removal` group exercises the packaged services. The `--removal` browser selection covers the approved Settings screens on a separate disposable stand. Record the commit, package versions, test selections, negative controls and observed results separately.

## Prepare

Use a clean checkout, Python 3.12, uv, Node 22, the pinned AOA submodule and local Docker with PostgreSQL 16. Clear database and host overrides. Use a fresh private stand bound to loopback. Never point a removal exercise at an existing demo, a shared database or the server.

```bash
git submodule status external/aoa
uv sync --frozen --all-extras --all-packages
export CORE=packages/maxitor/maxitor-core
export INSTALLER=packages/maxitor/tools/plugin-installer
export HOST="$CORE/tests/events_host/stand.py"
```

## Focused checks

Run each phase’s commands from the repository root in Bash or Zsh. The database cases use disposable PostgreSQL fixtures.

| Phase | Test boundary | Required observation |
| --- | --- | --- |
| 1 | Marketplace, proof, model and migration parity, guarded private checks, gateway and cutover | Rejected, cancelled or stale requests change no state or data. The authorized change makes exactly one installation inaccessible before the first deletion. |
| 2 | Physical layout, scope validation, indexed batches and progress | Exactly 1,000 + 1,000 + 501 for an isolated 2,501-row table. No unrelated row touched. Repeat with a smaller typed batch parameter supplied by the harness. Verify that only the owner commits or rolls back. |
| 3 | Installer scheduling, claims, crash recovery, lifecycle events and finalization | Start on boot, scan at one minute under a slow build, see one owner, one logical start and one finish. No false resume on a busy scan. Repeat the smaller limit and a custom pause through installer context providers. Verify both keys and no values in the graph. |
| 4 | Panel state, typed name, read-only tabs and history keys | Correct actions and accessible state at both sizes. Mixed and external storage explanations limit deletion to Maxitor-managed data and exclude backups. No confirm value shared through Follow. |

```bash
# Phase 1
uv run --frozen --extra dev pytest "$CORE"/tests/test_plugin_removal_{admission,acceptance,decisions,preflight}.py \
  "$CORE"/tests/test_removal_{dependencies,isolation,references,event_admission,migration}.py \
  "$CORE"/tests/test_{plugins_marketplace,plugins_tokens,reference_follow,reference_lifecycle,optional_event_admission,migration}.py
uv run --frozen --extra dev pytest "$INSTALLER"/tests/test_removal_{inspection,layout,separate,socket}.py
uv run --frozen --extra dev pytest packages/maxitor-plugin-sdk/tests/test_reference_{schema,owner_schema}.py
uv run --frozen --extra dev pytest packages/maxitor-plugin-template/tests/test_item_installation.py
uv run --frozen --extra dev python "$CORE/tests/removal_registry_postgres.py"

# Phase 2
uv run --frozen --extra dev pytest "$CORE/tests/test_plugin_removal_batches.py" \
  "$CORE/tests/test_plugins_ddl.py"

# Phase 3
uv run --frozen --extra dev pytest "$INSTALLER/tests/test_loop.py" \
  "$INSTALLER/tests/test_removal.py" "$CORE"/tests/test_plugin_removal_{completion,history,reactivation}.py

# Phase 4
(cd "$CORE/web" && npm ci && npm run typecheck && node --experimental-strip-types --test tests/plugin-removal.test.ts)
node scripts/sync-status-disks.mjs
node scripts/sync-mockup-icons.mjs
```

For each new invariant, temporarily break the specific production check in an isolated checkout. Verify that only the intended test fails and restore the change. Examples include omitting an installing dependent, accepting an obsolete review, ignoring a prior release, losing the organization predicate on a key collision, discarding the worker claim between batches and displaying a failed count as zero. Never exercise a destructive negative control outside a disposable fixture.

## Packaged exercise · Phase 5

Run the removal group on the [event test host](../../packages/maxitor/maxitor-core/tests/events_host/stand.py). Bind both optional and reference fixtures, prepare two compatible Notes releases, and start the real core, installer, events extension and plugins. Keep test controls private to this host. Install through ordinary marketplace actions and use authenticated writable tabs. Use a fresh installation for each destructive case.

```bash
export RUN_DIR="$(mktemp -d)"
(
  set -eu
  uv run --frozen --extra dev python "$HOST" prepare --root "$RUN_DIR"
  trap 'uv run --frozen --extra dev python "$HOST" stop --root "$RUN_DIR"' EXIT
  uv run --frozen --extra dev python "$HOST" run --root "$RUN_DIR" -- maxitor setup --profile "$RUN_DIR/events.yaml"
  uv run --frozen --extra dev python "$HOST" start --root "$RUN_DIR"
  uv run --frozen --extra dev python "$HOST" check --root "$RUN_DIR" --group removal
  test -s "$RUN_DIR/removal.json"
)
```

The report must identify each case, expected and actual outcomes, per-table counts, batch sizes, interruption points, claims, timestamps and redacted plan evidence. Omit row bodies, credentials and private identifiers. A missing case or skipped branch fails the exercise.

### Acceptance matrix

| Outcome | Arrange and exercise | Evidence to keep |
| --- | --- | --- |
| SC-001 | In Alpha and Beta install Notes, create matching business keys, drafts and revisions, then upgrade Alpha while retaining the first copy. Open Alpha's review, save another note with no new obligation and type the exact name once. Race a further write at the cutoff. Publish in Beta during cleanup. Repeat with a plugin storing business data externally. | All managed Alpha copies are empty including the last accepted edit. A delayed or new write fails. Beta's old rows and intended new publication survive. Backups, external rows and other plugins' results are unchanged. No external erase call occurs. |
| SC-002 | Exercise non-admin, wrong organization, revoked membership, wrong tab, incorrect names, cancellation, stale review and two simultaneous confirmations. Enter Follow and return, then confirm with the old revision. Replay a refused review after its blocker clears. Interrupt a separate reference store's admission after its first hold and after commit. Race Projects installing, succeeding, failing, disabled and removing through its last batch. Exercise two optional consumers, a link in both directions, a hidden use, pending release, unavailable participant, new use after preview, unrelated link and uncertain older storage. | No unintended transition, disclosure or deletion. Every mandatory dependent is named. Failure or final removal frees the provider only for a new review. A failed storage inspection preserves both releases. A new review is required after refusal. Recovery releases only the appropriate holds. Independent actions continue when an optional entry goes away. |
| SC-003 | With Optional observer subscribed to Notes, hold a delivery behind a different event, then in flight. Add another after review. Resolve through the existing controls and confirm again. Separately remove the subscriber, replay a late acknowledgement and exercise an independent journal grant. Crash between commit and `ended`. Reconcile twice after reinstall for ordinary and journal recipients. | Continuing subscribers retain pending work and completed effects. The departing recipient closes its own positions once. No implicit skip, replay or unrelated grant change. |
| SC-004 | Pause before the first batch. Use the 2,501-row fixture, multiple revisions of one key and many more rows in the other organization. Inspect representative selection, delete, FK and count paths with EXPLAIN (ANALYZE, BUFFERS) in disposable rollback transactions. Pause between commits and force one count failure. | Confirmation has returned before deletion. Each transaction touches one table within budget. Indexed searches are scoped to Alpha. Other writes complete between batches. Unknown and zero are distinct. |
| SC-005 | Interrupt after acceptance before deletion, inside a batch and after the last batch before completion. Restart core, installer and PostgreSQL independently. Start two competing installers. Simulate lost responses, a changed layout and an unavailable inspector. | Restarting only the core leaves a healthy worker running. A lost session rolls back just its open batch. Startup or the next minute discovers unfinished work. A busy peer skips the pair. One start, an actual recovery where applicable and one finish are attributable in history. An unverifiable scope remains held. |
| SC-006 | Try enabling, upgrading, cancelling and reinstalling while removing. Reinstall the same version after completion. Retry old requests, review proof, credentials, object links with reused keys, delayed receipts and delayed completion. Open the home bookmark with fresh authorization. | New identity with empty business data and fresh approvals. The old row appears once under Removed. No stale action reads or affects the new installation. Only the newly authorized home visit succeeds. Drop of a failed installation remains distinct. |

## Browser exercise · SC-007

Run alongside CI **only on a pushed commit**. Use a separate clean checkout with no previous local stand state. Reserve a unique container name and free loopback ports. Start the [core stand](../../scripts/core-stand.sh) from the root.

```bash
export MAXITOR_STAND_CONTAINER=maxitor-removal-94
export MAXITOR_STAND_DB_PORT=55594 MAXITOR_STAND_API_PORT=8194 MAXITOR_STAND_WEB_PORT=3194
export MAXITOR_STAND_MAIL=outbox
bash scripts/core-stand.sh events
```

In a second terminal in the same checkout, after the services are ready, run the focused selection. The new selection must provision only disposable test organizations. The five original marketplace cases and the [approved 22 scenarios](spec.md#design-approval) must be covered on both desktop and phone.

```bash
export MAXITOR_STAND_CONTAINER=maxitor-removal-94
export MAXITOR_STAND_URL=http://localhost:3194
export MAXITOR_STAND_OUTBOX="$PWD/.core-stand/outbox"
(cd packages/maxitor/maxitor-core/web && npx playwright install chromium)
node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --removal
```

As Alpha's administrator, open Settings → Plugins → Installed → Notes → Details, review removal, verify Alpha and the exact declared name, type `notes` and confirm. Expect the [committed response](contracts/administration.md#confirm), disappearance from navigation, visible progress, then a single historical entry with requester and completion time. Check that Beta still opens its copy. Repeat from the disabled state. Inspect each nested dialog, long text and 320 × 640 layout. Exercise keyboard-only input, Escape, return focus, past and comparison modes, Follow, expired authority and lost responses. Check that observers never receive the input or action and that the private sheet leaves the observer’s profile at its original size. Stop the foreground stand, then run `bash scripts/core-stand.sh down` with the original exports.

## Documentation exercise · SC-008

After the closing checks, give a second administrator only the published instructions and disposable credentials. They must reproduce a refusal, resolve the blocker, distinguish Disable from Remove and verify a clean reinstall. Have an author identify managed versions and external responsibilities. Have an operator verify a real resumption, no duplicated completion and a safe response to missing proof. Record discrepancies before finalizing documentation and the changelog.
