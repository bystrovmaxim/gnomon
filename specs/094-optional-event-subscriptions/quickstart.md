# Verification guide · Optional event sources

[Plan](plan.md) · [Declaration examples](contracts/subscriptions.md) · [Queue contract](contracts/delivery.md) · [Administrator contract](contracts/marketplace.md)

This is the validation procedure for the implementation. The optional observer package, `--group optional` and `--optional-events` browser journey are planned test additions. The existing host and required observer remain available. An unrecognized option or skipped Docker suite does not constitute a pass.

## Prepare

Use an isolated checkout with the pinned submodule, uv, Python 3.12+, Node 22, npm, local Docker and disposable PostgreSQL 16. Use a local Unix-socket Docker context, file mail and unused ports. Clear database and remote deployment overrides. Keep the baseline Git object `a8c282dd674bdd177494a5b2ebc020c0e528fdf3` required by [the host builder](../../packages/maxitor/maxitor-core/tests/events_host/build.py) available. Do not run against a shared demo, existing user installation or production database.

Run commands from the repository root in Bash. Keep per-phase logs outside the worktree. Run each focused file in the phase shown. The groups below cover T002–T005, T011–T015 and T029–T034 once each. Keep projects with their own pytest configuration in separate invocations.

```bash
git submodule status external/aoa
uv sync --frozen --all-extras --all-packages
export CORE=packages/maxitor/maxitor-core
export WEB=packages/maxitor/maxitor-web
export SDK=packages/maxitor-plugin-sdk
export EVENTS=packages/maxitor-extension-events
export HOST="$CORE/tests/events_host/stand.py"
export RUN_DIR="$(mktemp -d)"
```

## Focused checks

```bash
# 1. Passport, local errors, catalog absence and CLI/installer parity
uv run --frozen --extra dev pytest "$SDK/tests/test_passport_6.py" "$SDK/tests/test_event_subscriptions.py" "$SDK/tests/test_optional_event_rules.py" "$SDK/tests/test_event_compatibility.py"
uv run --frozen --extra dev pytest "$CORE/tests/test_event_admission.py" "$CORE/tests/test_optional_event_admission.py" "$CORE/tests/test_optional_isolation.py" "$CORE/tests/test_event_registry.py"
uv run --frozen --extra dev pytest "$WEB/tests/test_plugin_check.py"
uv run --frozen --extra dev pytest tests/packaging/test_event_contracts.py

# 2. Periods, persistence, public projections, deduplication and cost
uv run --frozen --extra dev pytest "$CORE/tests/test_events_schema.py" "$CORE/tests/test_optional_connections.py" "$CORE/tests/test_optional_event_periods.py" "$CORE/tests/test_event_intake.py" "$CORE/tests/test_extension_dispatch.py"
uv run --frozen --extra dev python "$CORE/tests/event_registry_postgres.py"
uv run --frozen --extra dev python "$CORE/tests/optional_dependencies_postgres.py"
uv run --frozen --extra dev pytest "$EVENTS/tests/test_schema.py" "$EVENTS/tests/test_event_upgrade.py" "$EVENTS/tests/test_event_periods.py" "$EVENTS/tests/test_event_routing.py"
uv run --frozen --extra dev pytest "$EVENTS/tests/test_event_acceptance.py" "$EVENTS/tests/test_event_retention.py"
uv run --frozen --extra dev pytest "$EVENTS/tests/test_postgres_intake.py" "$EVENTS/tests/test_event_intake_cost.py" "$EVENTS/tests/test_intake_round_trips.py"

# 3. Pending work, dispatch, selective closure and administrator commands
uv run --frozen --extra dev pytest "$CORE/tests/test_event_handover.py" "$CORE/tests/test_event_operations.py" "$CORE/tests/test_optional_event_skip.py" "$CORE/tests/test_event_preview.py" "$CORE/tests/test_plugins_marketplace.py" "$CORE/tests/test_optional_marketplace.py"
uv run --frozen --extra dev pytest "$CORE/tests/test_events_binding.py" "$CORE/tests/test_plugins_deploy.py" "$CORE/tests/test_optional_deploy.py" "$CORE/tests/test_event_delivery.py"
uv run --frozen --extra dev pytest "$CORE/tests/test_event_delivery_access.py" "$CORE/tests/test_extension_lifespan.py"
uv run --frozen --extra dev pytest "$EVENTS/tests/test_delivery_token.py" "$EVENTS/tests/test_delivery_worker.py" "$EVENTS/tests/test_skip_event.py"
uv run --frozen --extra dev pytest "$SDK/tests/test_handled_events.py"
node --experimental-strip-types --test "$CORE/web/tests/event-access.test.ts" "$CORE/web/tests/event-status.test.ts" "$CORE/web/tests/plugin-requirements.test.ts"
```

For the registry checks, verify both role-prefixed links share the organization key and resolve both inverse collections. Traverse the loaded inventory entities, then try reading an unloaded field. Verify the same wrapper class and the owner's connection at two nesting depths. Check owner rollback on both stores. Nested attempts to control a transaction must fail. Inspect the admission and pending-work paths for declared action calls and directly readable aspects.

Check offline storage/model parity, actual role grants, a fresh database and an upgrade from the populated registry and events 1.4.0. Retain the historical submission recovery case. Compare partitioned deliveries, saved receipts, grant generation, pending attempts, original IDs and acknowledged marks before and after upgrade. Keep the existing warmed core intake at 20 driver calls for its two-recipient case. Keep the private extension call count equal for one and five destinations and at most nine. Measure optional rule fanout separately on the same setup.

## Packaged proof

Extend the [existing driver](../../packages/maxitor/maxitor-core/tests/events_host/stand.py) with the isolated optional group. Build two immutable test releases of `io.test.optional-observer` from one fixture under the host. Keep their versions, wheel digests and generated evidence distinct. Both use real SDK credentials, a transactional counter, receipts and a read-only result. Keep them private. Leave the [required format 5 control](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/notes_observer/maxitor-plugin.yaml) unchanged.

| Variant | Source declarations | Expected validation and use |
| --- | --- | --- |
| Standalone | The two optional Notes rules in the [example](contracts/subscriptions.md#author-input) and no required plugin. | Valid before Notes is listed. Use for both installation orders and the two CLI calls below. |
| Mixed | Optional Notes, a core event and a public event from a different, required test writer. | Reject without that required writer. Supply its verified wheel and install it before the mixed variant. All three sources use one queue and one receipt mark in this organization. |

The driver builds both variants before the checks. It must verify the mixed release separately with and without its required writer. Use separate installations for the two variants. Keep the same subscriber installation throughout each switch scenario.

```bash
uv run --frozen --extra dev python "$HOST" prepare --root "$RUN_DIR"
export CORE_VERSION="$(cat "$RUN_DIR/core-version")"
export EVENTS_VERSION="$(uv run --frozen python -c 'import sys, tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["project"]["version"])' "$EVENTS/pyproject.toml")"
export OBSERVER="$CORE/tests/events_host/fixtures/optional_observer"
"$RUN_DIR/host/bin/maxitor" plugin check "$OBSERVER" --core "$CORE_VERSION" --extension "events=$EVENTS_VERSION"
"$RUN_DIR/host/bin/maxitor" plugin check "$OBSERVER" --core "$CORE_VERSION" --extension "events=$EVENTS_VERSION" --event-catalog "$RUN_DIR/catalog.json"
uv run --frozen --extra dev python "$HOST" run --root "$RUN_DIR" -- maxitor setup --profile "$RUN_DIR/events.yaml"
uv run --frozen --extra dev python "$HOST" start --root "$RUN_DIR"
uv run --frozen --extra dev python "$HOST" check --root "$RUN_DIR" --group optional
```

Check both CLI exits are zero for the standalone subscriber. The first reports pending verification. The second compares actual writer evidence. A release with an invalid route fails both. Run the same matrix with the installer. Use a different test writer identity and two immutable additive releases for the partial compatibility cases. In that scenario the writer is optional. In a separate mixed run it supplies the required source. Use distinct reviewed artifacts for each declaration change. Keep the [current Notes contract](../../packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml) intact.

### Required observations

Use a controlled UTC clock for the actors and original writing times. Record the exact identities and positions. Synchronize races with barriers, never a guessed sleep.

| Scenario | Observable pass condition |
| --- | --- |
| 1. Atlas and Birch | Start Atlas with the optional observer alone and no Notes catalog entry. It works with no copies. List Notes and keep it disabled until review. In Birch install Notes first, then the observer. Confirm only approved changes in each organization. A different subscriber, a distinct required writer and the independently approved Event Log keep working. |
| 2. Grouping | For two distinct rules and one available type, active count is 1. For one list of the same two names, active count is 0. With both types supported the counts become 2 and 1. Verify exactly one copy for overlapping authorized routes to the same action. A competing action is rejected. Test payload incompatibility, missing pairs and no public offers. |
| 3. 10:00 acceptance | Connect at 10:00. Submit distinct events written just before and exactly at 10:00. Expect 0 and 1 optional copies. Lose the reply after the second commits locally. A disconnect attempt shows one affected position and changes nothing. Restart. The same ID and position finish with one saved effect. |
| 4. 10:10–10:20 gap | Confirm withdrawal of the observer rule at 10:10 while the writer remains enabled. Restore at 10:20. Submit a previously unseen event written at 10:15, then a fresh one written at 10:20. Expect 0 and 1 copies. Replay all four IDs, including both empty decisions. No new positions or effects. Use currently authorized credentials for delayed writes. |
| 5. Planned loss | Hold one actual call before its reply and enqueue two more. Request provider disablement. Expect three affected positions, one in flight, no change and no confirmation token. Drain and restart. It stays enabled. Submit one more and expect one blocker. After recovery only a new confirmed request succeeds. Test arrival between preview and confirmation. |
| 6. Revocation | Through the trusted test authority confirm loss with three optional positions followed by two core positions. Observe exactly three “Access revoked” outcomes, zero skips and both core effects in order. Crash just after the registry commit and again after the extension commit before its acknowledgement. Recover without a new submission. Late replies and reapproval never reopen old positions. |
| 7. Mixed queue | Put core, optional and required at 41, 42 and 43. Block 41, revoke 42. The mark stays 41. Resolve 41 and observe 43 next. Repeat by disabling the whole subscriber and expect all three old positions closed. Verify no interruption in Birch or another subscriber. |
| 8. Switch and recovery | Compare planned incompatible withdrawal with a compatible repair, new wildcard coverage, rule reorder, actual receiver failure and a failed copy. Preserve original inputs and positions across repair. A delayed eligible event survives continuous access. A lost final approval cancels the change. Worker death permits immediate recovery, duplicate replies cannot apply twice, and a transient outage closes nothing. |
| 9. Protection | Try a stale position, a different organization, an ordinary member, a read-only tab and a fabricated skip of an unattempted head. All fail with no change or private content. A confirmed failed-head skip produces one decision even on repeat. Test the journal's independent grant loss and restoration. |
| 10. Required ↔ optional | In both directions, keep the same subscriber, writer and receiver path. With one affected position, refuse and count one. After lawful resolution, leave unrelated work pending. Verify a fresh review counts zero affected, then switch. A delayed earlier write creates zero new copies and a distinct write at the new start creates one. A missing mandatory provider still blocks. |
| 11. Competing endings | In the mixed queue, hold 41, revoke 42, interrupt notification and disable the subscriber. Restart and deliver notices in reverse order. Compare 1 revoked and 2 whole-period endings against 0 revoked and 3 whole-period endings when disabling first. Require zero pending positions, zero skips and unchanged results on repeat. |
| 12. Authority | Refuse an untrusted loss or grant. An outage, recovery, reevaluation and a stale decision cannot replace a revoked grant. On a fresh core grant observe a new ID, one new delivery at its start and zero from the gap. Repeat the grant and the old loss. The successor remains the only open period. |

Record queue proofs inside the fixture using its own read-only assertions. The public evidence consists of administrator diagnostics, counter changes and check results without event contents, authorization headers or keys. Stop only the owned stand.

```bash
uv run --frozen --extra dev python "$HOST" stop --root "$RUN_DIR"
```

## Browser proof

Use a fresh stand checkout with its own `.core-stand` directory. Have the browser journey build both observer variants and install them through the existing private plugin flow in separate isolated organizations. Install the required writer before the mixed variant. Keep the normal offer list unchanged. Use the host group above for the empty-catalog case. The browser stand may already list Notes.

```bash
export MAXITOR_STAND_MAIL=outbox
export MAXITOR_STAND_CONTAINER=maxitor-optional-143
export MAXITOR_STAND_DB_PORT=55543 MAXITOR_STAND_API_PORT=8143 MAXITOR_STAND_WEB_PORT=3143
bash scripts/core-stand.sh events
```

In a second terminal in that checkout, run the focused journey against the live API and file outbox.
Allow four private Docker networks on a fresh stand. Each repeat needs room for three more test versions.
The driver builds unique private identities because an uploaded ID and its short name belong to just one
organization. It supplies the writer first in the mixed organization. Its controls require the local Docker
socket and check the runner, version, image and wheel digest before operating a fixture backend. The application
has no control endpoint. A restart exercises the runner's replacement of that exact observer.

```bash
export MAXITOR_STAND_URL=http://localhost:3143
export MAXITOR_STAND_OUTBOX="$PWD/.core-stand/outbox"
export MAXITOR_STAND_CONTAINER=maxitor-optional-143
(cd packages/maxitor/maxitor-core/web && npx playwright install chromium)
node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --optional-events
```

1. Open Settings → Plugins. Install the standalone observer first. Confirm the independent result and inactive reason in details. Install Notes after inspecting the new access. Create and rename an item. Check the saved result.
2. Use the test fixture's controlled failure and reply barriers. Inspect disable from both sides with three affected positions. Cancel a skip, recover, confirm only an eligible failed-head skip and retry disable explicitly. Use the mixed installation to verify a source behind another head and retained closure counts. Recheck the dialog after invalidating a confirmation from another tab.
3. Repeat with a second administrator session, a restricted member and a read-only tab. Check keyboard, focus, narrow widths, long names and the absence of sensitive data. Preserve the existing Dashboard and Event Log journeys. The full `check-core.mjs` journey includes this path. Keep the stand result with its own command and commit. The separate `scripts/check_before_pr.sh` run after a push does not launch this stand or prove this journey.

Stop the foreground stand with Ctrl+C. With the same dedicated container environment run `bash scripts/core-stand.sh down`. Never reset the shared demo.

## Evidence and release

For each new behavior temporarily break that condition, verify only its intended focused check fails, restore and record the result. Useful faults include accepting any one named event, using installation time for a restored rule, closing all ordinary sources, acknowledging a late result and issuing a proof despite a pending blocker.

Keep phase checks separate from the PR suite. Record commit, command, package identities, comparison and outcome. Run the documentation examples from built wheels and check `tests/scripts/test_event_guides.py`, `test_plugin_core_api.py` and `test_tutorial_quotes.py`. The final CI and local browser status must refer to the same pushed commit.
