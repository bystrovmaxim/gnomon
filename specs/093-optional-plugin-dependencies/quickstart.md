# Verification guide · Optional plugin dependencies

The [phase evidence](verification.md) records the scenarios already exercised with Dashboard and the unchanged Notes provider. Run each check in its assigned phase once. Record a failure and its fix before repeating that check.

## Prepare

Use a checkout with the pinned `external/aoa`, Python 3.12+, uv, Node 22 with npm, Docker and PostgreSQL 16 test containers. Work from the repository root. Use a separate local checkout and unused ports. Leave existing demos and production alone.

```bash
git submodule status external/aoa
uv sync --frozen --all-extras --all-packages
export CORE_DIR=packages/maxitor/maxitor-core
export SDK_DIR=packages/maxitor-plugin-sdk
export CORE_VERSION="$(uv run --frozen python -c 'from importlib.metadata import version; print(version("maxitor"))')"
```

## Focused evidence

The commands below identify the targeted suites. Use explicit new test node IDs for phase checks where other cases already ran. The closing CI suite runs on the PR.

```bash
uv run --frozen --extra dev pytest "$SDK_DIR/tests/test_compat.py" "$SDK_DIR/tests/test_navigation_format.py" "$SDK_DIR/tests/test_event_subscriptions.py"
uv run --frozen --extra dev pytest "$CORE_DIR/tests/test_passport.py" "$CORE_DIR/tests/test_plugins_check.py" "$CORE_DIR/tests/test_tree_builder.py"
uv run --frozen --extra dev pytest "$CORE_DIR/tests/test_plugins_storage.py" "$CORE_DIR/tests/test_plugins_deploy.py" "$CORE_DIR/tests/test_plugins_page.py" "$CORE_DIR/tests/test_event_handover.py"
uv run --frozen --extra dev pytest "$CORE_DIR/tests/test_plugins_tokens.py" "$CORE_DIR/tests/test_frame_tree.py" "$CORE_DIR/tests/test_plugin_networks.py"
uv run --frozen --extra dev pytest "$CORE_DIR/tests/test_optional_access.py" "$CORE_DIR/tests/test_optional_isolation.py" "$CORE_DIR/tests/test_optional_connections.py" "$CORE_DIR/tests/test_plugin_availability.py"
uv run --frozen --extra dev pytest tests/scripts/test_plugin_core_api.py tests/scripts/test_tutorial_quotes.py
node --experimental-strip-types --test "$CORE_DIR"/web/tests/*.test.ts
```

| Evidence | Inputs and expected result |
| --- | --- |
| Passport and compatibility | Older required examples retain their outcomes. Verify format 6 with API only, multiple attachments, omitted and false flags, a name different from the ID suffix and two independent optional providers. Reject malformed data, undeclared and duplicate bindings, cycles and optional subscriptions. Compare Python requirements and local package selection with and without the optional edge. Check known distribution conflicts offline and unrecognized secondary plugin distributions in the isolated image. |
| Storage | Compare offline generated SQL, snapshot and entities. Use disposable containers as in [registry parity](../../packages/maxitor/maxitor-core/tests/event_registry_postgres.py). Compare fresh and populated upgrade, including custom schemas, identical old required rows, grant restrictions and rollback on a failed insert. Check effective privileges as the real installer. Require denial on raw grants and their history. Check the restricted view before, during and after an attempt, including an unrelated grant and a revoked and reissued grant. |
| Lifecycle | Verify both orders, provider absent and incompatible, compatible replacement on either side and return using the [controlled harness](../../packages/maxitor/maxitor-core/tests/events_host/handover.py) with prepared stateless releases. Compare the internal effects before switching with the selected release, actual availability and refreshed marketplace state. No browser update command is needed. Include a pending-delivery refusal, a failed change after staging, concurrent commands, a change while building and loss of selection. The previously working pair survives failure. |
| Authorization | Compare SDK, gateway, direct link, panel and actual provider reads. Include wrong ID with the right name, undeclared and transitive callers, attempted reads across organization boundaries (deny every request and reveal no data), revoked roles and grants, read-only tabs, old tokens after a same-second re-enable and a release round trip. Confirm zero unauthorized reads or writes. Allow the same user to open a destination directly and refuse a panel request from an undeclared source. Repeat after switching tabs or changing the source page during a list read. |
| Partial availability | Remove one attachment target or inherited key. The branch and descendants disappear. Test stale links, separately declared grandchildren, a valid sibling, unchanged API calls and one restored entry. Replacing package IDs throughout the test must preserve outcomes. |
| Diagnostics | Capture discovery for absent, disabled, incompatible and approval-blocked providers. The running consumer sees four identical unavailable responses, the administrator four distinct explanations. No inventory, reason or address in the consumer response. Alter a connection between consent preview and submission. Expect a conflict with no grant or installation written. Confirm a fresh review, then revoke and check the first protected request. |
| Regression | Required prerequisites, existing events, journal approval, tree order, service credentials, Follow and tab restrictions retain their behavior. Test an item beyond the first page and an individually denied object with a restricted test double. Use a comparison-capable shell fixture for clearing both comparison frames. Exercise one contextual page on the packaged consumer without enabling history. |

For each new check, temporarily break its protected behavior, observe the intended failure in isolation, restore the code and record the passing result. Examples include accepting a short name alone, skipping the final activation check, dropping a valid sibling or leaking a diagnostic. Keep secrets and live tokens out of evidence.

## Review the mockup

To inspect the approved mockup, run the checks below, open [the local preview](http://127.0.0.1:8842/) and follow the [design walkthrough](contracts/marketplace.md#design-review-before-the-new-plugin).

```bash
node scripts/sync-status-disks.mjs
node scripts/sync-mockup-icons.mjs
python3 -m http.server 8842 --bind 127.0.0.1 --directory specs/093-optional-plugin-dependencies/mockup
```

## Reproduce the author guide

From the repository root, prepare a fresh directory with the distributions from this checkout. Reuse the reviewed provider wheel from the stand if available. Keep it out of `kit/` so the consumer install cannot discover it there.

```bash
work=$(mktemp -d)
mkdir -p "$work/kit" "$work/provider"
for project in external/aoa/packages/aoa-action-machine external/aoa/packages/aoa-fastapi-adapter \
               packages/maxitor-plugin-sdk packages/maxitor
do
  uv build --wheel --out-dir "$work/kit" "$project"
done
uv build --out-dir "$work/kit" packages/maxitor-plugin-dashboard
provider=packages/maxitor-plugin-template/dist/maxitor_plugin_template-0.21.0-py3-none-any.whl
if test -f "$provider"; then
  cp "$provider" "$work/provider/"
else
  uv build --wheel --out-dir "$work/provider" packages/maxitor-plugin-template
fi
cd "$work"
```

In this directory, follow [chapter 17](../../docs/plugins/tutorial/17-depending-on-another-plugin.md#check-the-packages) in order. Save `required.yaml`, `check_api.py` and `refused.yaml` as indicated. Use the same shell for all the commands. The required variant must exit with status 1 and a missing dependency before the provider catalog exists. Both optional variants pass without it. With the catalog, all three pass. The in-memory API example checks two member outcomes. The last two probes should report `format` and an invalid subscription, respectively.

Rebuild the three practice wheels from the extracted sources. The copies have the same version, so keep the directories separate. Do not publish or install the practice builds on the stand.

```bash
uv pip check
for folder in required api-only maxitor_plugin_dashboard-1.0.0
do
  uv build --no-sources --wheel --out-dir "dist/$folder" "$folder"
done
```

Compare the passports and `navigation.yaml` in each wheel to the chapter. The API-only copy keeps just the overview. None should require the provider as a Python distribution. Start the next section from the repository root in a separate terminal.

## Reproduce the marketplace journey

For the [example packages](contracts/marketplace.md#local-demonstration), check Dashboard without a provider catalog. Both author commands must succeed without downloading or enabling a provider. Use the [local events profile](../../docs/how-to/run-the-core-locally.md) because the existing provider requires it.

```bash
uv run --frozen maxitor plugin check packages/maxitor-plugin-dashboard --core "$CORE_VERSION"
uv run --frozen maxitor plugin build packages/maxitor-plugin-dashboard --core "$CORE_VERSION"
export MAXITOR_STAND_MAIL=outbox
export MAXITOR_STAND_CONTAINER=maxitor-optional-142
export MAXITOR_STAND_DB_PORT=55542 MAXITOR_STAND_API_PORT=8142 MAXITOR_STAND_WEB_PORT=3142
bash scripts/core-stand.sh events
```

1. Open [local Maxitor](http://localhost:3142). Use file mail under `.core-stand/outbox/`. Create two organizations and separate member sessions. Both offers must be visible in Settings → Plugins → Marketplace. Nothing has been installed for either organization.
2. In the first organization install the consumer alone. Verify its overview and an absent provider reason. In the second install the provider alone and create two named items. Verify its original pages.
3. Preview the second installation in each organization. Cancel once, then confirm the unchanged preview. Create two items wherever the provider was just installed. After activation each readable item gains one page. Check two distinct titles and the unchanged independent overview. Confirm ordinary members cannot open administrator diagnostics.
4. Save a contextual link in two tabs. Disable the provider in the first organization. In one tab request data and in the other refresh the tree first. Both paths must clear the old page on the first indication of loss. Reopen the link and verify the standard missing-page state. Check the second organization and the independent overview still work.
5. Re-enable the provider and check the page returns once. Disable the consumer and verify the provider's original pages remain. Use the controlled process test for a stopped provider. Expect Retry and recovery on the same release. Never stop a shared demo container to simulate a fault.

## Browser and release checks

On the pushed commit run the extended local browser suite against the stand in a second terminal. Include desktop, phone, keyboard and both stale-tab paths. The [core browser runner](../../packages/maxitor/maxitor-core/web/scripts/check-core.mjs) already accepts the stand URL and mail folder.

```bash
export MAXITOR_STAND_URL=http://localhost:3142
export MAXITOR_STAND_OUTBOX="$PWD/.core-stand/outbox"
(cd packages/maxitor/maxitor-core/web && npx playwright install chromium)
node packages/maxitor/maxitor-core/web/scripts/check-core.mjs
```

For the focused development journey use `node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --optional-plugins` with the same environment. The full run above already includes that journey.

Record the commit, release IDs, outcomes by scenario and affected phase. Confirm the guide works from the distributed wheels. Keep local browser evidence separate from CI results. End the stand with Ctrl+C. The database is retained.
