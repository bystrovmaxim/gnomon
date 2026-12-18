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

## Phase 5 · Member and item access

Checked on 2026-12-18 against the changes following `89043fe8`. The local events stand at [localhost:3142](http://localhost:3142) used its own PostgreSQL container, file outbox, Maxitor 4.25.0, Dashboard 1.0.0 and Notes 0.21.0. The runner used separate labelled bridge networks for these two releases because Docker had exhausted its automatic address pools. The process interruption tests used their own loopback servers.

### Results by acceptance outcome

| Outcome | Evidence | Observed result |
| --- | --- | --- |
| SC-001 · Either order | Chromium, two fresh organizations, one administrator and two independent members | Dashboard opened Overview alone. Notes alone offered Draft and Published. Cancelling the second install kept one selection. Confirming it added exactly one Dashboard after the original pages on each of two different items in both organizations. |
| SC-002 · Effective connection | `test_optional_isolation.py`, `test_plugin_availability.py` and `test_optional_connections.py` | SDK, administrator details, preview, panel, tree and gateway agreed for two unrelated pairs of package identities. Disabled, incompatible version, missing approval and missing release yielded the same unavailable result for the caller. Losing a key hid the affected branch while the API remained usable. |
| SC-003 · Changes and failures | Two competing previews, installer checks and the PostgreSQL handover harness | In both submission orders one confirmation succeeded and the stale one returned 409. Switching Catalog to 2, Board to 2, Catalog to 1 and Board to 1 produced the predicted edges, pages and versions each time. Changing a peer during preparation left the source release selected. Outstanding incompatible deliveries blocked the switch. |
| SC-004 · Access and revocation | Signed requests, guarded provider, restricted lists and two Chromium tabs | The first stale read and write failed without reaching the provider handler. The list check reached item 201 and distinguished a complete refusal from an interrupted, malformed or cyclic result. A different organization, an unknown key and a forbidden key disclosed no title. The two tabs cleared the page, kept the URL and discarded an earlier successful read. |
| SC-005 · Recovery | `test_retry_rechecks_permission_after_provider_and_verifier_interruptions` and the packaged retry exercise in phase 4 | A closed provider port, a missing process address or an unavailable verifier returned 502. The connection and independent page survived. The same version worked after restart. Revoking membership before retry returned 404 with an empty body at the guard. |
| SC-006 · Compatibility and limits | Earlier passport and cycle checks, current resolver, approval, subscription and deployment tests | An API-only dependency preserved the complete ordered tree. Subscription and foreign key attempts failed. The installer emitted the same grants and references as a standalone installation. A separate journal approval did not authorize delegation. Removing the provider item left the connection intact and made its saved link unreadable. |
| SC-007 · Reproducible example | Approved prototype from phase 4, wheel, graph, check registration and local marketplace | A fresh environment discovered Dashboard and its packaged frontend without Notes installed. The saved graph contained Dashboard's own nodes. The three plugin frontend builds cannot overlap. The author walkthrough remains in phase 6 and release verification in phase 7. |

### What changed after observing failures

- Ordering roots by the full dependency graph moved a provider ahead of its caller even for API-only access. Navigation now orders required dependencies and optional providers named by attached nodes. Authorization and cycle checks still use the complete graph.
- After re-enabling Notes the administrator saw the new state while a member at the organization root could not find Notes. Both provider and consumer restoration tests saw no refresh. Enabling a plugin with optional effects now invalidates the affected organization's presence sessions after the successful transaction. A rejected confirmation from another tab leaves them alone. The regenerated Maxitor graph includes this connection.
- Chromium held the real access-change notification in one tab until the outstanding data request received 404. The other tab processed the tree change before a previously successful response was released. Both showed **No such page** with no remaining panel frame. The saved link also failed in a new tab. The other organization's item remained readable. After re-enabling Notes, the member followed the tree to the same title with unchanged `performance.timeOrigin`. Disabling and restoring Dashboard preserved the original Notes pages and brought its attachment back once. The run included keyboard navigation, a panel open and Back, icon checks, desktop at 1366 × 925 and phone at 390 × 844.

### Reproduction

Run from the checkout with the workspace environment active. The first group passed 120 tests. The two PostgreSQL tests passed separately. The registration group passed four tests and the wheel and graph group passed four more. Ruff, mypy on the changed actions and check runner, and the two JavaScript syntax checks passed. All eleven graphs were generated. Only Maxitor changed.

```bash
core=packages/maxitor/maxitor-core
(cd "$core" && python -m pytest -q \
  tests/test_optional_access.py tests/test_optional_isolation.py \
  tests/test_plugin_networks.py::test_retry_rechecks_permission_after_provider_and_verifier_interruptions \
  tests/test_optional_connections.py tests/test_frame_tree.py tests/test_plugin_availability.py \
  tests/test_plugins_marketplace.py tests/test_plugins_deploy.py)
(cd "$core" && UV_OFFLINE=1 UV_INEXACT=1 python -m pytest -q tests/test_event_handover.py -k 'stateless or compatible_switch')
python -m pytest -q tests/scripts/test_check_run.py -k 'only_group_packaging or plugin_frontend_builds or dashboard or speed_tests'
uv build --offline --package maxitor-plugin-dashboard --out-dir packages/maxitor-plugin-dashboard/dist
UV_OFFLINE=1 python -m pytest -q tests/packaging/test_wheel_install_smoke.py tests/scripts/test_graph_files.py -k dashboard
UV_INEXACT=1 ./update-graphs.sh
```

On the [isolated events stand](quickstart.md#browser-and-release-checks) with the reviewed packages, this focused development run completed both journeys.

```bash
MAXITOR_STAND_URL=http://localhost:3142 MAXITOR_STAND_OUTBOX="$PWD/.core-stand/outbox" \
  node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --optional-plugins
```

A call to `POST /api/v1/gateway/availability` under the fixture's Board identity with `{"organization":"atlas","provider_id":"org.catalog"}` returned 200 and `{"available":true,"attachments":{"summary":true,"other":false}}`. After disabling the provider, a fresh caller received 200 and `{"available":false,"attachments":{"summary":false,"other":false}}`. The item endpoint independently rejected the unavailable item.

### Negative controls and remaining checks

The registration tests initially failed on the missing package, frontend and batch. In a disposable Python copy, omitted the selection period, restored the old API-only ordering and let an unavailable verifier pass a request. Exactly six same-second return cases, the tree comparison and the interruption case failed, with 15 other tests passing. The copy was outside the checkout. Both new restoration cases also failed independently before the presence fix. All these cases passed on the working sources.

The local scenario is part of `check-core.mjs`. The full browser run on a pushed commit, PR checks and release review are pending. No browser result here certifies a pushed revision.

## Phase 6 · Reproducing the author guide

Checked on 2026-12-18 after `618b5121`. The [author procedure](quickstart.md#reproduce-the-author-guide) uses [chapter 17](../../docs/plugins/tutorial/17-depending-on-another-plugin.md#check-the-packages). The examples use a real provider without importing its implementation into the consumer.

### Distributions and migration

Built the kit locally. Ran all eight shell blocks from the chapter in order in a fresh Python 3.12 environment outside the checkout, with the three named example files copied from the text. Used the local uv cache offline. The installed distributions reported Maxitor 4.25.0, SDK 2.2.0 and Dashboard 1.0.0. The panel was 0.19.0. The illustrated core passport matched the YAML in the Maxitor wheel with its version added. The preparation commands in the verification guide produced byte-identical distributions.

| Check | Observed result |
| --- | --- |
| Original optional declaration without a catalog | `the plugin fits maxitor 4.25.0`. The consumer wheel had a contract and no Python dependency on Notes. |
| Required provider, no catalog | Exit 1 with `dependency` naming the missing provider. |
| API-only copy, no catalog | Passed with only the overview. The installed gateway resource saw `available=true` and an empty attachment map for both test members. The in-memory HTTP transport returned Cedar to one member and 404 to the other. |
| Catalog with Notes 0.21.0 and events 1.4.0 | All three source checks passed. The matching edge accepted the provider and rejected a changed ID with the same name, a changed name and version 1.0.0. |
| Older reader and invalid event source | The simulated reader without passport 6 returned `['format']`. The SDK rejected the example with `events: optional dependency io.github.bystrovmaxim.notes cannot supply a subscription`. |
| Rebuilt practice wheels | `uv pip check` passed for 40 distributions. The SDK reviewed all three wheels. Navigation validation passed for two nodes in the required and attached variants and one in the API-only variant. The provider module remained absent. |

The Notes wheel had the same SHA-256 before and after the exercise, `d9bf9a6d458afbe6b8693331a9f4ac76c4726bc8898e85f1757a458f91a8be0b`. The copy used for the catalog matched it byte for byte. No provider source changed.

### Connected read on the local stand

Used the existing [isolated events stand](quickstart.md#reproduce-the-marketplace-journey) with the original releases. Created a fresh local organization and installed Dashboard, then Notes. The authorized member created an item named Cedar. The same public request was issued with current credentials at each step.

```http
GET /p/dashboard/api/author-5778ffe53/item?item_id=2ff09034-5aeb-4573-a52e-24ecf451c701
```

| State | HTTP status | Response |
| --- | --- | --- |
| Connected | 200 | `{"key":"2ff09034-5aeb-4573-a52e-24ecf451c701","title":"Cedar"}` |
| Notes disabled | 404 | `{"error":"unavailable"}` |
| Notes enabled again | 200 | `{"key":"2ff09034-5aeb-4573-a52e-24ecf451c701","title":"Cedar"}` |

The live call used the attached page's backend. The API-only example used a controlled transport. The [phase 5 scenarios](#phase-5--member-and-item-access) covered both installation orders and two stale tabs. The practice wheels were kept outside the marketplace.

### Documentation checks

```bash
python -m pytest -q tests/scripts/test_plugin_core_api.py tests/scripts/test_tutorial_quotes.py --tb=short
ruff check tests/scripts/test_plugin_core_api.py tests/scripts/test_tutorial_quotes.py
```

Before documentation edits, five checks failed on the missing route, discovery and authorization guidance and examples. In a disposable copy of the completed guide, changed the positive attachment flag to false and replaced the forbidden optional writer with the core. Exactly the two corresponding checks failed, with 60 passing. The working files passed all 62 tests and Ruff. The local paths and Markdown anchors in the edited pages were checked separately. The release review, full browser run on a pushed commit and CI remain pending.

## Phase 7 · Release review

Reviewed on 2026-12-18 after `5e1f8329` against the branch point `a1898307`. No release has been published.

### Versions and packages

The local build of version-gate v0.1.1 from `e0052e7d`, the same revision as CI, reported `every required version grew`. The workspace keeps `require_bump = false`. Only a test host changed in the events extension. The two new levels belong to Dashboard.

| Level | Before | Release |
| --- | --- | --- |
| Maxitor | 4.24.0 | 4.25.0 |
| Maxitor web | 1.31.0 | 1.32.0 |
| Core web | 1.22.1 | 1.23.0 |
| Plugin installer | 1.7.0 | 1.8.0 |
| Plugin runner | 1.4.5 | 1.4.6 |
| Plugin SDK | 2.1.0 | 2.2.0 |
| Panel | 0.18.0 | 0.19.0 |
| Dashboard and Dashboard web | New | 1.0.0 each |

The following checks use the pinned submodule and a populated local build cache. The release directory is outside the checkout.

```bash
version-gate check --base a1898307
uv lock --check --offline
UV_INEXACT=1 UV_OFFLINE=1 UV_FROZEN=1 graph-builder check
release=$(mktemp -d)
uv build --offline --package maxitor-plugin-dashboard --out-dir "$release"
uv build --offline --wheel --package maxitor --out-dir "$release"
uv build --offline --wheel --package maxitor-plugin-sdk --out-dir "$release"
```

- The lock resolved 100 packages. Only the workspace, Maxitor, the SDK and the new Dashboard entry changed. Dashboard requires Maxitor `>=4.25,<5` and SDK `>=2.2,<3`. The core and plugins extras use the same SDK range. The wheel also carries that range through the installer, runner and all extras.
- The [historical build fixture](../../packages/maxitor/maxitor-core/tests/events_host/build.py) still pins `a8c282dd`. Its Maxitor 4.22.0, SDK 1.11.0 and Notes 0.18.0 versions match the earlier admission results. No files changed under Notes, Event Log or either diagram plugin.
- A comparison of the two new frontend locks with the local packages caught Dashboard recording tokens 0.5.2. Running `npm install --package-lock-only --offline --ignore-scripts --no-audit --no-fund` in its web directory changed just that version. Both locks now resolve panel 0.19.0 and tokens 0.6.0. A clean Dashboard install and type check passed with its corrected lock.
- Checked the five packaged plugin frontends outside the checkout with the libraries from the Maxitor wheel. Running plain `npm ci` on extracted Notes initially failed because the wheel omits its checkout's `.npmrc`. Using the builder's `--install-links` option installed the copies correctly. The [core preparation step](../../packages/maxitor/maxitor-core/maxitor/core/plugins/frontend_build.py) verified and resolved all five locks. Notes, Event Log, Diagrams A and B and Dashboard passed `npm run typecheck` with the released libraries.
- Rebuilt Dashboard from its source archive and inspected its wheel. It carries the corrected lock and the reviewed navigation. In another clean environment without Notes, `uv pip check` accepted all 40 packages. Running `maxitor plugin check maxitor_plugin_dashboard-1.0.0 --core 4.25.0` returned `the plugin fits maxitor 4.25.0`.

### Graphs, checks and remaining delivery steps

All eleven registered graphs matched their exporters. Four changed from the branch point. Maxitor has 2,150 nodes and 2,956 edges, the installer 796 and 1,020, the runner 669 and 802, and Dashboard 28 and 25. The complete event contracts in the Maxitor and Dashboard wheels matched the projections of the saved graphs. The SDK wheel includes the format 6 schema.

Reviewed SC-001 through SC-007 against the [phase 5 outcomes](#results-by-acceptance-outcome) and [completed author walkthrough](#phase-6--reproducing-the-author-guide). The check runner selects the Dashboard tests, frontend build and type check once per applicable run, separates the three builds that share a directory and schedules the wheel before the CI packaging tests. The local browser journey stays outside CI.

The [local guide](../../docs/how-to/run-the-core-locally.md#start-it) describes the five offers. The package notes cover [Maxitor](../../packages/maxitor/CHANGELOG.md), [the SDK](../../packages/maxitor-plugin-sdk/CHANGELOG.md), [the panel](../../packages/maxitor-panel/CHANGELOG.md) and [Dashboard](../../packages/maxitor-plugin-dashboard/CHANGELOG.md). All four new entries have the release version and a timestamp. Dashboard's source archive includes its changelog. Older entries are byte-identical to the baseline, including historical headings without a time. See [PR #150](https://github.com/bystrovmaxim/gnomon/pull/150) for the checks on the current commit.

### Findings from the first pushed revision

- The packaging check assumed that every action runs in one service. The core and the installer both call `ReviewPluginChangeAction` and `ResolvePluginConnectionsAction`. The check now derives the exact service set from each plugin action's declared roles and requires a local caller in each graph for shared actions. Removing the resolver from the installer, copying the review action to the runner and dropping the core's call all failed independently. The contract in the Dashboard wheel also matched its graph and source archive.
- With the first presence binding held back, opening Settings showed Organization, Users and Plugins. Releasing the request used to replace the tree and clear all three rows. Starting at the tab's initial access revision kept the same tree and rows. The initial revision assertion failed on the old state alone. All eight presence and access tests passed after the fix, including card removal on revoked access.
- The browser journey now confirms Enable in Plugin settings, as it already did for Disable. The focused runs covered both transitions, desktop and phone navigation, invitations and sign-in.
- Both Python versions reported the same missing registry in the intake fixture and the same missing migration in the expected sequence. Supplying the fixture's registry restored the original success and refusal responses. The migration test now checks migration 0013 and all thirteen plugin schema selections.
- The plugin details action reads the authorized snapshot under one guard. A separate aspect now derives the pages and required relationships from that snapshot without further database reads. The focused Python runs and the checks for complexity, types and lint passed on the changed modules.
- The approved mockup uses a secondary Disable button to open the review. The panel tests distinguish that control from Enable and check the new mockup alongside the existing examples. The delivery control remains confined to the enabled subscriber's details. Both fixture credentials are generated for the run. The scanner needed no new exceptions.
