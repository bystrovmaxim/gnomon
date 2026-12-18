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
