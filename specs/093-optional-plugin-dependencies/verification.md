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
