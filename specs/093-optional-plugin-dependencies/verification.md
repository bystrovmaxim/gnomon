# Verification · Optional plugin dependencies

## Phase 1 · Declarations and compatibility

Checked on 2026-12-18 with Python 3.12.4, uv 0.10.11 and the pinned AOA checkout at `5036ae06`. The design commit is `205704e2`. All inputs came from this checkout, local wheels and disposable fixtures.

### Before implementation

The initial source and wheel runs rejected passport 6 as unreadable. The compatibility parser dropped the expected name, the old core advertised only 3–5, and an optional writer was admitted for both named and wildcard selectors. A wheel without an event projection bypassed the SDK 2 evidence check. The old Maxitor wheels allowed SDK 2.1 in both extras.

The focused runs used these commands. For the initial failures, select the new cases with `-k format6`, plus `-k versioned_sdk` for the SDK matrix and `-k action` for the core passport. The six wheel boundary cases require built wheels in their package directories.

```bash
uv sync --frozen --all-extras --all-packages
SDT=packages/maxitor-plugin-sdk/tests
CT=packages/maxitor/maxitor-core/tests
MW=packages/maxitor/maxitor-web
.venv/bin/python -m pytest -q "$SDT"/{test_passport_3,test_passport_4,test_passport_6,test_compat,test_navigation_format,test_event_subscriptions,test_event_passports,test_event_compatibility,test_sources}.py
.venv/bin/python -m pytest -q "$CT"/{test_passport,test_plugins_check,test_tree_builder}.py
.venv/bin/python -m pytest -q "$MW/tests/test_plugin_check.py"
.venv/bin/python -m pytest -q tests/packaging/test_event_contracts.py -k format6
for project in maxitor maxitor-plugin-sdk maxitor-plugin-template maxitor-plugin-event-log maxitor-plugin-diagram-a maxitor-plugin-diagram-b
do
  uv build --wheel --package "$project" --out-dir "packages/$project/dist"
done
.venv/bin/python -m pytest -q tests/packaging/test_wheel_install_smoke.py -k event_sdk_boundary
```

### Adversarial checks

Replaced one condition per behavior in temporary module copies. The SDK run used `-o "pythonpath=$COPY ."`. The packaging run used `PYTHONPATH="$COPY"`. The core and web pytest configurations put their checkout first, so the final two runs explicitly imported the copied module before calling `pytest.main` and checked its path. For example, with the copied source trees under `$COPY/maxitor` and `$COPY/maxitor_plugin_sdk`, the core run used the following command.

```bash
PYTHONPATH="$COPY" .venv/bin/python -c 'import maxitor.core.plugins.actions.check_version_action as c, os, pathlib, pytest, sys
assert pathlib.Path(c.__file__).is_relative_to(os.environ["PYTHONPATH"])
sys.exit(pytest.main(sys.argv[1:]))' -q "$CT"/{test_passport,test_plugins_check,test_tree_builder}.py
```

| Deliberate change | Expected failures observed |
| --- | --- |
| Accept a duplicate optional name | Source and wheel duplicate-name cases |
| Ignore the short name in the active graph | Matching-edge cycle case |
| Accept a repeated local key below an unavailable branch | Separately attached descendant case |
| Allow optional writers in ordinary subscriptions | Named and wildcard cases |
| Skip the SDK 2 evidence requirement for format 6 | Missing projection case |
| Ignore Python requirements across catalog wheels | Both catalog orders |
| Insert an optional edge among required rows | Mixed release storage case |
| Select optional offers from the local catalog | CLI independence case |

Exactly 11 cases failed and 289 passed. During the first exercise an invalid legacy extension also raised `KeyError`. The metadata reader now defers malformed locators to schema validation. The simulated current core wheel now uses the new reader list while the historical fixture stays intact. Removed the altered copies and verified that imports resolved to the checkout.

### Restored results

| Group | Passed |
| --- | ---: |
| SDK | 186 |
| Core | 90 |
| Author CLI | 21 |
| Format 6 wheel evidence | 3 |
| Package SDK bounds | 6 |
| **Total** | **306** |

With the installed wheel, `maxitor plugin check "$EXAMPLE/optional" --core 4.25.0` printed `the plugin fits maxitor 4.25.0` and exited 0. The same project without the declaration also passed. The required variant exited 1 and named the missing `org.example.inventory` provider. All three projects had identical Python requirements. Two matching optional edges produced `org.example.digest → org.example.inventory → org.example.digest` in either input order.

The [isolated admission run](../091-plugin-events/quickstart.md#prepare-the-isolated-installation) passed on PostgreSQL 16, including fresh setup, upgrade and 13 CLI checks. Use an empty, normalized temporary path for `RUN_DIR`. A doubled separator in the first setup command triggered the harness profile check. Repeating the command with the normalized path succeeded. The final run used `UV_OFFLINE=1` and the same pinned historical Git object `a8c282dd`.

| Resolved release | SDK |
| --- | --- |
| Maxitor 4.22.0 with either extra, template 0.18.0 | 1.11.0 |
| Maxitor 4.25.0 with either extra, template 0.21.0, Event Log 1.3.0 | 2.2.0 |

Both invalid selections were refused. The stand stopped and its containers and volumes were removed. The core passport, schema and changed production modules in the final wheels matched the checkout. `uv lock --check --offline`, Ruff, mypy, Pylint, Radon and `git diff --check` passed on the affected files. `./update-graphs.sh` reported ten unchanged graphs.

This phase checks declarations and proposed release sets. The required dependency table excludes optional providers. T017 adds durable optional rows and T018–T022 apply the organization lifecycle. Live page and API authority follow in phase 3. CI and browser checks remain assigned to delivery.

## Phase 2 · Organization registry and lifecycle

Base commit `4683714d`. The first run could not import the resolver. With those cases excluded, 13 focused cases failed. The PostgreSQL exercise first failed on the missing `plugin_optional_dependencies` relation.

### Focused checks

Run these commands from the repository root in the development environment with Docker available.

```bash
tests=packages/maxitor/maxitor-core/tests
python -m pytest -q "$tests"/test_{optional_connections,plugins_check,plugins_page,plugins_storage,plugins_deploy,event_admission,extension_admission,journal_grants,event_handover,counter_upgrade}.py
python -m pytest -q packages/maxitor/tools/plugin-installer/tests/test_loop.py
python "$tests/optional_dependencies_postgres.py"
```

The core group passed 179 cases. The installer loop passed 6. The core run reported one Starlette warning about the FastAPI test client. Fresh and populated PostgreSQL 16 databases passed with the custom schema `catalog_142`. The upgrade preserved the required declaration and its history byte for byte in their JSON representation. The test also rejected overlapping history and rolled back a release with a duplicate declaration.

### Deliberate failures

An isolated import path loaded a copy of the core with the following checks removed. Exactly 8 cases failed and the other 171 passed. The restored run imported the working tree.

| Removed behavior | Cases that failed |
| --- | ---: |
| Ignore selections in a different organization | 2 |
| Persist optional declarations during review | 1 |
| Compare incoming and outgoing effects at activation, including a restored peer with a new period | 3 |
| Require the same approval generation across the build | 1 |
| Recheck the proposal after the sender pauses | 1 |

A separate copy of migration 0013 overwrote the version range of an existing required declaration. Only the populated upgrade failed, at the comparison with the original rows. Both paths passed with the generated migration restored.

### Observed behavior

The [HTTP test](../../packages/maxitor/maxitor-core/tests/test_plugins_page.py) signed one administrator into two organizations. A required provider was enabled in the first. The request below created no installation in the second.

```http
POST /api/v1/plugins/install
Content-Type: application/json

{"code":"second-workspace","passport_id":"run.aoa.maxitor.tasks"}
```

```http
HTTP/1.1 409 Conflict
Content-Type: application/json

{"error":"missing_dependency","missing":["run.aoa.maxitor.notes"]}
```

For an optional provider in another organization, the [resolver](../../packages/maxitor/maxitor-core/tests/test_optional_connections.py) returned no connection and omitted the attached page. Selecting both compatible plugins in the same organization restored the page. The installer saw no local consent when only the other organization had approved the very same release. Revoking and reissuing consent within one second changed the generation. The approval view returned no rows before or after the attempt.

The [stateless handover exercise](../../packages/maxitor/maxitor-core/tests/events_host/handover.py) started with Board 1 and Catalog 1. Switching Catalog to 2 disconnected the optional link. Switching Board to 2 restored it. Returning Catalog and then Board to 1 produced the same sequence. The selected versions, pages and connections matched the proposal after each switch. Removing a peer between review and confirmation prevented the switch.

Ruff, mypy, Pylint and Radon passed on the affected scope. Graph generation updated Maxitor, the installer and the runner. The runner version change covers its generated model. The other seven graphs stayed unchanged. Live SDK, gateway, panel and tree checks belong to phase 3. Attempts to use another organization's data must be denied.

## Phase 3 · Discovery, delegation and attached pages

Base commit `0661c71c`. Checked locally on 2026-12-18. All organizations, credentials and lists were disposable fixtures. The phase uses the independent `org.board` and `org.catalog` test releases. Marketplace installation and browser walkthroughs remain separate checks.

### Reproduction

```bash
core=packages/maxitor/maxitor-core
tests="$core/tests"
panel=packages/maxitor-panel
sdk=packages/maxitor-plugin-sdk
.venv/bin/python -m pytest -q "$tests"/test_{optional_connections,tree_builder,frame_tree,plugins_tokens,plugin_availability,plugin_networks,plugins_running,frame_tokens,plugins_storage,plugins_page,plugins_deploy,event_handover,event_processes,journal_grants,presence,presence_registry,presence_relay,presence_wire,follow,follow_walkthrough,shared_anchors}.py
.venv/bin/python -m pytest -q "$sdk/tests/test_optional_availability.py"
(cd "$core/web" && npm ci --prefer-offline --no-fund --no-audit && npm run typecheck)
node --experimental-strip-types --test "$panel"/tests/{protocol,version,router}.test.ts "$core"/web/tests/{optional-page,panel-history,presence-tabs,levels,address,event-access}.test.ts
.venv/bin/python -m pytest -q tests/scripts/test_plugin_core_api.py tests/scripts/test_tutorial_quotes.py
```

The core group covered 272 cases. The first integrated run passed 270. Two handover cases exposed a missing registry connection in the isolated event fixture. After registering that connection and sharing the registry's existing transaction for service and organization reads, the 36 affected cases passed. Additional checks on plugin access, active tabs and service identities passed in groups of 58 and 41. These counts overlap. SDK discovery passed one test, the web and panel group passed 50, and the reference and tutorial group passed 51 after adding the missing SDK module entries. Python emitted pytest-asyncio and Starlette deprecation warnings.

TypeScript, Ruff, mypy, Pylint and Radon passed for the affected code. `./update-graphs.sh` regenerated Maxitor and the installer. A subsequent generation reported every graph unchanged.

### Observed behavior

Before this change the proxy retried some 422 responses with fewer fields. It now submits the method, page or exact scope and tab context once. The proxy test observed one decision per refused request. Worker redirects kept the organization. No external request reached a private decision route.

Using `GatewayClient("atlas", bearer).availability("org.catalog")` against the core ASGI application gave the following results. The bearer came from the test organization's signed member request.

| State in Atlas | SDK result | Board tree |
|---|---|---|
| Catalog enabled | `{"available":true,"attachments":{"summary":true,"other":false}}` | Home, summary and detail |
| Catalog disabled | `{"available":false,"attachments":{"summary":false,"other":false}}` | Home |
| Only the item key lost | `{"available":true,"attachments":{"summary":false,"other":false}}` | Home, with authorized API access |

Disabling Catalog left the second organization's connection intact. A request during disable received 404. After restoring Catalog the branch returned once. Exchanging the earlier bearer returned 401 and a new original bearer returned 200. A foreign organization and a nonexistent organization both returned 401. An independently authorized member could follow a direct link that an unrelated source panel could not open.

The live tab test used the existing presence socket. It changed the view during the second page of an authorized item lookup. The host refused navigation. Items on the first and second pages caused the same count of dependency queries. The comparison fixture rendered both sides and checked removal of both frames and their titles on denial. A temporary failure offered Retry.

The image test installed synthetic wheels in two disposable Python images. The runner accepted an ordinary support library and rejected a second plugin under an unrelated distribution name. The ASGI test recorded zero verification calls on an ordinary bearer and stopped delegated dispatch on verifier failure. The PostgreSQL 16 exercise used the [isolated registry setup](../../packages/maxitor/maxitor-core/tests/optional_dependencies_postgres.py) with schema `catalog_142`. Through the core role it read two selections, two releases, the member's one-microsecond timestamp, a missing member, the service-key match and the running backend.

### Negative controls

The new tests initially failed on missing SDK discovery, page checks, delegated admission and panel behavior. In temporary copies only, removed the final view check, ignored recipient release identity, reported every attachment as present on an available connection and allowed a verifier outage through. All 11 expected assertions failed across 65 cases. In the web copy, dropping the signed query, ignoring the active view and retaining comparison frames produced four expected failures across 18 tests. Disabling the SDK retry flag failed its test. The checkout remained intact. The clean checks above passed after the fixes.

## Phase 4 · Marketplace and Dashboard

Checked on 2026-12-18 from `7307144c`. The maintainer [approved the revised single plugin description](mockup/review.md) before work on T038–T048. The prototype walkthrough covered 35 named scenarios, including embedded pages, dialogs, keyboard navigation, desktop and phone states. The structured description checks passed 86 assertions.

### Local releases

The isolated events stand ran Maxitor 4.25.0, PostgreSQL 16 and events 1.4.0. Both offers were built locally. No existing demo, server catalog or remote installation was changed.

| Plugin | Version | Local release ID |
|---|---|---|
| Dashboard | 1.0.0 | `31a45524-fffb-40bf-9bab-b5035170c50b` |
| Notes | 0.21.0 | `53665735-371c-424c-a952-98589e19a0ac` |

```bash
uv run --frozen maxitor plugin check packages/maxitor-plugin-dashboard --core 4.25.0
uv run --frozen maxitor plugin build packages/maxitor-plugin-dashboard --core 4.25.0
export MAXITOR_STAND_MAIL=outbox MAXITOR_STAND_CONTAINER=maxitor-optional-142
export MAXITOR_STAND_DB_PORT=55542 MAXITOR_STAND_API_PORT=8142 MAXITOR_STAND_WEB_PORT=3142
bash scripts/core-stand.sh events
```

The author check returned `the plugin fits maxitor 4.25.0`. Dashboard declares one optional provider in passport 6, uses SDK 2 and navigation 4, and works without that provider installed. Docker's automatic address pool was exhausted on this machine. The two private release networks used temporary subnets `10.245.142.0/26` and `10.245.142.64/26`. The shared networks were left alone.

### Manual installation and browser checks

The [local journey](quickstart.md#reproduce-the-marketplace-journey) used separate owner and member sessions. Neither offer installed automatically. Cancelling and reopening an unchanged preview left the selections and review proof unchanged. Confirmed installs went from `installing` to `enabled`.

| Organization and action | Expected effect | Observed |
|---|---|---|
| delta142 installs Dashboard first | Inactive → missing | Overview returned 200. The contextual page was absent and the item request returned 404. |
| delta142 adds Notes | Missing → connected | One Dashboard page appeared after Draft and Published on each readable item. |
| atlas142 installs Notes first | Original pages only | Both items had Draft and Published. No Dashboard page appeared. |
| atlas142 adds Dashboard | Inactive → connected | Each item gained a single attached page with order 120. Overview remained first. |
| delta142 disables Notes | Connected → disabled, visible → hidden | Both open member tabs cleared the frame, retained the requested URL and showed one missing-page message. The old request and saved link returned 404. Overview and the other organization's titles stayed available. |
| delta142 restores Notes and disables Dashboard | Connected → inactive on disable | The attachment came back once on restore, then disappeared. Both Notes items and their original pages remained. Re-enabling Dashboard restored one attachment per item. |
| review142 opens Marketplace directly | Five offers and no automatic choices | The direct `?tab=market` link selected Marketplace. Cancelling Notes, Dashboard and Event Log reviews left zero installations and no approvals. |

The two member sessions received 404 for administrator plugin listings. Each connected Dashboard request returned only the item key and title. The four observed titles were `delta142 Cedar`, `delta142 Maple`, `atlas142 Cedar` and `atlas142 Maple`. One authenticated request and its 200 response were as follows.

```http
GET /p/dashboard/api/delta142/item?item_id=8080d9af-de06-4f28-b181-8da124481753
```

```json
{"key":"8080d9af-de06-4f28-b181-8da124481753","title":"delta142 Cedar"}
```

The first two-tab run sent both tabs home on provider loss. After fixing the host's presence refresh, Chromium showed **No such page** in each tab, no previous frame and a working **Back to the organization** link. A data request and a tree refresh were exercised. Live invalidation can arrive first. The deterministic ordering checks for the two paths remain in phase 5.

Stopping only the isolated Notes backend produced a 502 for the item, **Page temporarily unavailable** with Retry, and 200 for Overview. A manual restart left a stale port mapping. The stand's runner recovered the same release and the original title returned. Both installations ended enabled in each of the two test organizations.

Chromium exercised the compact cards, the title and Details entry points, the single description and confirmation dialogs. At 1366 × 925 and 390 × 844, Notes and Dashboard showed the page paths, requirements, optional connections, access, installation, package and database facts without horizontal overflow or a nested disclosure. Access follows declared roles and subscriptions. The Dashboard installation preview named the missing plugin on each side. The legacy, missing and incompatible extension fixtures passed after synchronizing search with the debounced catalog response.

### Focused checks

```bash
core=packages/maxitor/maxitor-core
(cd "$core" && python -m pytest -q tests/test_plugins_marketplace.py tests/test_journal_grants.py tests/test_plugins_page.py tests/test_plugins_tokens.py::test_no_direct_edge_or_stopped_provider_and_no_scope_downgrade)
python -m pytest -q packages/maxitor-plugin-dashboard/tests tests/packaging/test_optional_plugin.py tests/scripts/test_core_stand_events.py
(cd "$core/web" && node --experimental-strip-types --test tests/{plugin-requirements,event-access,administration,presence-tabs,optional-page}.test.ts && npm run typecheck)
(cd packages/maxitor-plugin-dashboard/web && npm run typecheck)
uv lock --check --offline
node specs/093-optional-plugin-dependencies/mockup/refresh.mjs
node scripts/sync-mockup-icons.mjs
node scripts/sync-status-disks.mjs
python scripts/make_npm_list.py --check
UV_INEXACT=1 ./update-graphs.sh
```

The core group passed 57 cases, the package and stand group passed 11, and the web group passed 26. The 18 affected web cases and the core type check passed again after the confirmation labels changed. Ruff and mypy passed on the affected Python sources. Eleven graph exports completed. Only Maxitor and Dashboard changed.

The offline resolver test used two locally built Dashboard wheels with and without the optional declaration and attachment. Minimal local metadata wheels represented the pinned direct libraries. `uv pip compile --offline --no-index --no-cache` selected the same packages in both runs, with no provider distribution. The stand exercised the actual installation separately.

### Negative controls

In disposable source copies, replaced the tab in the signed preview with a constant and omitted the final item attachment check. Running the affected suites against those copies via `PYTHONPATH` and `pytest --asyncio-mode=auto` produced exactly two failures and 58 passes. `test_optional_preview_rechecks_tab_operation_organization_and_period_before_any_write` saw 200 instead of 409. `test_history_follows_every_cursor_and_current_access_is_checked_again` saw 200 instead of 404. The originals passed. The pre-fix presence handling failed only the new frame invalidation check in its 16-test group. Removing individual profile fields from the prototype also failed its corresponding checks.
