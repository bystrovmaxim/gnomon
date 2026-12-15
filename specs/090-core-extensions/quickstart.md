# Validate core extensions on the local stand

[Plan](plan.md) · [Acceptance outcomes](spec.md#measurable-outcomes)

The [phase 6 results](phase-6.md) cover SC-001 through SC-005 and the graph comparison for SC-006. The [phase 7 walkthrough](#observed-author-walkthrough) completes SC-006. Use the repository root and one shell unless indicated. Keep the usual [local stand](../../docs/how-to/run-the-core-locally.md) and its data separate.

## Prerequisites and baseline

Use Python 3.12 and uv for the offline checks. The isolated PostgreSQL 16 stand needs Docker. Plugin builds need the repository's Node and npm prerequisites. The pinned AOA checkout must be present. Use the test host's generated local credentials only. Never point this exercise at a production database.

```sh
git branch --show-current
uv sync --all-extras --all-packages
export CORE_VERSION="$(uv run --extra dev python -c 'from importlib.metadata import version; print(version("maxitor"))')"
uv run --extra dev maxitor plugin check packages/maxitor-plugin-template --core "$CORE_VERSION"
```

Expect the current format 3 Notes check to succeed without extensions. Run the relevant phase tests once as they land. For example, phase 1 exercises the new SDK passport and author checks.

```sh
uv run --extra dev pytest packages/maxitor-plugin-sdk/tests/test_extension_passport.py
uv run --extra dev pytest packages/maxitor/maxitor-web/tests/test_extension_check.py
```

## Check the observation model offline

**SC-004.** In phase 6, run the core suite's observation test with the development dependencies installed. It must pass without a database connection, Docker or a prepared stand.

```sh
uv run --extra dev pytest packages/maxitor/maxitor-core/tests/test_probe_schema.py
```

Compare the current observation entity with the [table snapshot](data-model.md) using the core suite's shared check. Expect a match, including the common fields, required `core_version` and nullable `label`. Temporarily change only the snapshot's `label` to `NOT NULL`. Only this comparison should fail. Its message must name `observations.label` and explain that the model allows null while the snapshot requires a value. Restore the nullable column. Keep historical migrations unchanged.

## Stand scenario owners

Each phase 6 stand check has one owner for a given condition and operation. Record the result once and reference it for every applicable criterion. Review, setup and startup are separate operations. Use the individual examples for a focused reproduction. When a group covers a command, record its result from the group run.

| Task | Owner | Cases |
| --- | --- | --- |
| T086 | Packaged review and `approvals` | Successful packaged review, then [first installation and update](#verify-update-approval) with missing and granted profile rights. |
| T087 | Main stand | Clean start, both secret sources, initial file permissions, setup with an empty ledger, restart, rebuild and a successful 1.0 to 1.1 upgrade. |
| T088 | `refusals` | Invalid extension inputs, [socket capacity](#verify-socket-capacity), rejected access requests, invalid startup payloads and missing prerequisites, including a [lost ledger](#verify-a-missing-migration-ledger) at repeat setup and startup. Check a missing approved right at startup here. |
| T089 | `interruption` | Failed preparation, [bundle verification](#verify-the-core-bundle), [settings transfer](#verify-settings-transfer), publication, competing deployments and [recovery](#verify-recovery-after-a-startup-refusal). |
| T090 | `compatibility` | Plugin passport errors, [historical targets](#check-a-plugin-against-an-older-core), extension requirements, blocked updates and [queued installations](#verify-queued-installations). |

## Prepare an isolated stand

Use an empty directory owned by your account. The [driver](../../packages/maxitor/maxitor-core/tests/extension_host/stand.py) builds the ordinary core and two test wheels at the same version. The main test wheel supplies the private version read. The approval variant adds the SDK read. Each [manifest](contracts/files.md#core-release-manifest) pins the target dependencies from the workspace lock and local AOA and SDK wheels. The first build needs network access for the base images and locked dependencies.

The driver also prepares two historical targets, the dependent and mixed plugins, private secret files and four complete profiles. Use 1.0.0 and 1.1.0 for the main upgrade and the [two additional releases](#probe-releases-for-compatibility) for plugin compatibility. The compatibility group supplies a ready frontend build record so it can test the actual marketplace, HTTP and installer paths without building an image for each plugin.

Each stand has its own PostgreSQL 16 container, application container and deployment volume. Only the core port is published, on a random loopback port. After bootstrapping the database, `prepare` visits the passport with no extension selected, prints the URL and stops the core process. The URL serves requests again after `start`. Each group uses disposable resources separate from the main installation.

```sh
export RUN_DIR="$(mktemp -d)"
export HOST=packages/maxitor/maxitor-core/tests/extension_host/stand.py
uv run --extra dev python "$HOST" prepare --root "$RUN_DIR"
export MAXITOR_EXTENSIONS_DIR="$RUN_DIR/deployment/current"
export PATH="$RUN_DIR/host/bin:$PATH"
export CORE_VERSION="$(cat "$RUN_DIR/core-version")"
maxitor extension check "$RUN_DIR/wheels/maxitor_extension_probe-1.0.0-py3-none-any.whl" --core "$CORE_VERSION"
```

Expect an accepted `probe`, a single `probe-read.version` request and no new deployment. Inspect the generated [profile](contracts/files.md) before setup. No default profile ships with Maxitor.

The `refusals` group checks the same release against the ordinary build. Its review must exit 1 naming `probe-read` and the requested version. This command reproduces that check.

```sh
maxitor extension check "$RUN_DIR/wheels/maxitor_extension_probe-1.0.0-py3-none-any.whl" \
  --core "$CORE_VERSION" --core-wheel "$RUN_DIR/ordinary/maxitor-$CORE_VERSION-py3-none-any.whl"
```

### Probe releases for compatibility

During `prepare`, build two extra wheels from separate temporary copies of the main `probe` 1.1.0 source. Keep its code, settings, `probe-read.version` grant and both migration files unchanged. Keep the `sdk` approval build separate. Verify the version in each passport and wheel metadata, compute the wheel's SHA-256 and copy the main 1.1.0 profile with only the extension version, wheel path and digest updated.

| Profile under `$RUN_DIR` | Wheel version | Expected result for a plugin requiring `probe >=1.0,<2` |
| --- | --- | --- |
| `probe-1.2.yaml` | 1.2.0 | The plugin remains compatible. |
| `probe-2.0.yaml` | 2.0.0 | An installed plugin blocks the update. A queued installation fails on recheck if setup selects 2.0.0 first. |

## Prepare, start, restart and rebuild

Author checks use the installed reviewer under `$RUN_DIR/host/bin`. For setup, `run` copies the selected profile, bundle, wheels and private inputs into the Linux stand. The installer and serving accounts are separate. Only the installer receives the installer DSN. The serving account runs the [settings operation](contracts/deployment.md#private-settings-operation) and the core. The main profiles pin the test build with `core.manifest` and `core.sha256` and refer to a secret file. The interruption group also tests an environment reference.

After successful setup the driver mirrors the selected lock under `$RUN_DIR/deployment/current`. Runtime files and private settings stay inside the stand. `start` launches the selected `maxitor-core serve` and waits for the public passport. `observe` compares its version with the private observation read as `ext_probe`. Both `restart` and `rebuild` hide the source bundle during startup. The latter replaces the application container from the same image and reuses the database and deployment volume.

**SC-004.** In T087 the driver checks the database after setup and before the first start. Expect the `ext_probe` login, its schema and an empty `ext_probe.extension_migrations` table. The `observations` table must still be absent. After the first start expect one committed migration and one observation. Restart and rebuild must leave the same single ledger entry.

```sh
uv run --extra dev python "$HOST" run --root "$RUN_DIR" -- maxitor setup --profile "$RUN_DIR/probe-1.0.yaml"
uv run --extra dev python "$HOST" start --root "$RUN_DIR"
uv run --extra dev python "$HOST" observe --root "$RUN_DIR"
uv run --extra dev python "$HOST" restart --root "$RUN_DIR"
uv run --extra dev python "$HOST" rebuild --root "$RUN_DIR"
uv run --extra dev python "$HOST" observe --root "$RUN_DIR"
```

**SC-001 and SC-003.** Preserve the selected generation and database on rebuild. Compare `core_manifest_sha256` and `core_wheel_sha256` in `extensions.lock` with the profile digest and the approved Maxitor wheel's digest. Restart and rebuild without the source bundle. The digests stay identical and each start records one observation of the expected version. Make the source bundle available again for the next setup. No prompts, installer DSN, package installs or role creation occur in the serving process. Confirm only the core user can read `probe.env` and the secret is absent from output, the lock and the graphs. Confirm the internal action has no public route. Use T088 for unauthorized callers and direct access to another schema.

## Verify update approval

**SC-003.** The following test uses a disposable installation with its own database, deployment directory, [socket contract](contracts/sockets.md#update-approval-test), host bundle and probe wheels. Leave the main stand, its profiles and the tutorial unchanged.

```sh
uv run --extra dev python "$HOST" cases --root "$RUN_DIR" --group approvals
```

1. Pin the same test core with both rights for the whole case. Start with the 1.0.0 passport requesting only `version`. Omit that approval once, expect setup to refuse, then grant it and start 1.0.0. Check that the version read succeeds and the SDK read is denied. Record the selected generation, lock, grants and original observation.
2. Check the separate 1.1.0 wheel requesting `[version, sdk]` against that core. Author review must pass. Update the package path, version and digest in the profile while keeping `probe-read: [version]`. Expect setup to exit 1 with `permission_denied: probe requires probe-read.sdk, missing from profile`. Verify that 1.0.0 still serves, the selection, lock and data are unchanged, and the SDK read remains denied.
3. Change only the profile grant to `probe-read: [version, sdk]`. Retry with identical core and extension digests. Expect exit 0, both approvals in the new lock and the old binding to retain only `version` until restart. After restart compare the two separate reads with `version` and `sdk` from `GET /api/v1/core/passport`. Confirm the original observation survived.

## Verify a successful upgrade

```sh
uv run --extra dev python "$HOST" run --root "$RUN_DIR" -- maxitor setup --profile "$RUN_DIR/probe-1.1.yaml"
uv run --extra dev python "$HOST" restart --root "$RUN_DIR"
uv run --extra dev python "$HOST" restart --root "$RUN_DIR"
uv run --extra dev python "$HOST" observe --root "$RUN_DIR"
```

**SC-004.** Compare the original observation's UUID and version. The original row keeps a null `label`. New rows use the configured label. Each migration appears once. Stop the test process before advancing the schema. The driver must stop the old process before it starts the new one.

## Prove the refusals

Use independent temporary copies or separate databases and one fault per case. Follow the [stand assignments](#stand-scenario-owners). Record the cause, verify the expected state and restore the fixture. Never edit the operator's live lock or roll a migrated schema backwards.

```sh
uv run --extra dev python "$HOST" cases --root "$RUN_DIR" --group refusals
uv run --extra dev python "$HOST" cases --root "$RUN_DIR" --group interruption
uv run --extra dev python "$HOST" cases --root "$RUN_DIR" --group compatibility
```

| Group | Expected evidence |
| --- | --- |
| `refusals` | SC-002 and SC-003. At extension review check missing or mismatched target wheels, forbidden imports and an unavailable socket. At setup check omitted extensions, missing or inline secrets, extension digest mismatch and the ordinary bundle without `probe-read`. At repeat setup and startup check the [lost ledger](#verify-a-missing-migration-ledger). At startup check changed wheels, broken locks, duplicate IDs, wrong payloads, missing packages, roles, schemas or settings, core range, socket, grant, import and binding errors. Check unlisted consumers at all three stages. Record the [eight capacity decisions](#verify-socket-capacity). Reuse the [two token checks](contracts/sockets.md#tokens-with-an-internal-role-name) from T017 for SC-003. Verify caller and data isolation at runtime. |
| `interruption` | SC-002 and SC-004. Verify settings transfer, core bundle integrity, dependency and file write failures, provisioning and [publication](contracts/deployment.md#crash-matrix). Fail the provisioning transaction after ledger creation and confirm that the role, schema and ledger all roll back. Interrupt on each side of publication. Test competing setups and starts. Verify the [three startup recovery cases](#verify-recovery-after-a-startup-refusal) here once. |
| `compatibility` | SC-002 and SC-005. Refuse a source or a repeated identifier in plugin extension requirements. Compare the author and actual organization install decisions on the four [inventory cases](contracts/compatibility.md#sdk-decision). Verify the [historical targets](#check-a-plugin-against-an-older-core) separately. Exercise the update with two organizations and a disabled blocker. Check [queueing and final enablement](#verify-queued-installations) in both orders. No incompatible pair becomes active. |

The `compatibility` group's fixture plugin needs only `probe >=1.0,<2`. These commands should return 0, 1 and 1 respectively. Use these examples only for a focused run.

```sh
maxitor plugin check "$RUN_DIR/dependent" --core "$CORE_VERSION" --extension probe=1.1.0
maxitor plugin check "$RUN_DIR/dependent" --core "$CORE_VERSION"
maxitor plugin check "$RUN_DIR/dependent" --core "$CORE_VERSION" --extension probe=2.0.0
```

## Verify socket capacity

**SC-002 and SC-003.** T088 owns these eight decisions in `refusals`. Use the [two test catalogs and requests](contracts/sockets.md#two-consumers-at-setup-and-startup). In the test process supply in-memory records where each stage reads the verified inputs. Run the real stage validator through its call to the shared policy and capture the result. Calling the shared policy alone cannot verify which approvals each stage uses.

| Stage | Inputs | Capacity 1, both orders | Capacity 2, both orders |
| --- | --- | --- | --- |
| Setup review (T029) | Target catalog, reviewed passports and profile approvals | Two capacity refusals | Two approvals with distinct grants |
| Startup preflight (T048) | Running catalog, verified passports and lock approvals | Two capacity refusals | Two approvals with distinct grants |

At each stage present `probe` first, then repeat with `probe_peer` first. Vary the input order in memory and leave the on-disk lock in canonical order. Keep only the appropriate approval source available to each stage. Require the same refusal naming `probe-read` and both eligible claimants in either order. An unknown consumer or missing permission fails this test. On success only `probe` may read the version. The peer may connect. Stop before staging, imports or migrations. Record each result once and confirm the packaged catalogs and deployment remain unchanged.

## Verify a missing migration ledger

**SC-002.** T088 uses disposable databases in `refusals`. Start from two states. In one, `probe` is enabled. In the other, its first migration committed but the first binding failed, so there is no enabled row. Confirm the original table and migration history exist before introducing the fault.

For each state, hide only `ext_probe.extension_migrations` in independent copies for repeat setup and startup. Keep the schema, role, settings, deployment and data intact. Both operations must name `probe` and the missing table. Verify no replacement table, no replayed SQL and no change to the selected lock, enabled records or data. Startup must refuse readiness before importing any extension. Discard the copies after recording the results.

## Verify queued installations

In the `compatibility` group, start each case independently with `probe` 1.1.0 active. The plugin requires `probe >=1.0,<2`. Use `maxitor setup --profile` with the [generated profile](#probe-releases-for-compatibility) for each selection. Restart the core to activate a selected release when indicated. Pause after each named commit. Compare the version and wheel digest in `extensions.lock` with the selected profile and the active release in `platform.enabled_extensions` with the running deployment. Record the plugin row and any failure reason. After each successful upgrade, verify the original observation survives and both migration records are unchanged.

| Order | Expected result |
| --- | --- |
| Queue the plugin, pause the installer, select 2.0, then resume before activation | Setup succeeds and leaves the row in `installing`. The installer records `failed` naming `probe`, the range and selected 2.0. No plugin settings, schema or role are created. |
| Repeat but activate 2.0 before resuming | The queued row does not block activation. The final check rejects the plugin against active 2.0 with the same range conflict. |
| Finish enabling the plugin before setup's final check | The installed version blocks 2.0. The selected release remains 1.1. |
| Select 2.0 before the initial request or a retry | Return HTTP 409 with `extension_range`. Create no new row and leave any prior failure unchanged. |
| Queue the plugin, select 1.2.0, resume the installer, then activate 1.2.0 | The plugin reaches `enabled` and remains enabled after the core starts with 1.2.0. |

## Verify recovery after a startup refusal

Run each case in `interruption` on its own fixture. For SC-002 record the precise refusal and lack of readiness. For SC-004 record recovery from that same attempt, including the original observation's UUID and version. Restore the compatible deployment files without reversing a migration.

| Fault | Refusal and recovery |
| --- | --- |
| Interrupt the second migration during the 1.0 to 1.1 upgrade | Startup stops. Retry the upgrade and verify one ledger entry per migration. |
| Attempt a downgrade to a valid 1.0 deployment after the schema reaches 1.1 | Startup names the requested version and the schema floor. Restore 1.1 and start successfully. |
| Simulate disappearance of an enabled extension by removing its entire deployment, including the lock | Startup identifies the missing extension from the platform record. Restore the compatible deployment and start successfully. |

A present extension with a missing package or a broken lock is a distinct validation case in `refusals`.

## Verify settings transfer

Use separate installer and core OS users in the isolated fixture. Run the following cases in the `interruption` group. Record only pass or fail for secret comparisons.

1. Prepare `probe` 1.0. Confirm the core user owns `probe.env` with mode `0600`. Verify that the installer account cannot open it and that the settings operation has no installer DSN.
2. Change the label and secret reference in the 1.1 profile. In separate attempts deny the settings launch and interrupt the operation before it acknowledges the candidate file. Expect a named refusal before provisioning or publication. Verify the previous file and lock are unchanged. Reconnect as `ext_probe` and restart 1.0 without repair.
3. Retry the update. Under the core account, compare the old and new files in memory. Only the role password must carry over. Confirm both new profile values, the same role login, no password change in PostgreSQL and denied installer reads of both files. Check that neither password nor verifier appears in recorded output, recovery data, locks or graphs.
4. Separately interrupt first setup after the provisioning transaction commits but before publication. Retry using the protected preparation record. Verify the same role, schema and empty ledger are reused. A missing or invalid proof must stop setup without resetting the password or rebuilding the ledger.

## Verify the core bundle

In the `interruption` group, start each attempt from a fresh copy of the working deployment. Keep the approved extension and rights unchanged. Run `maxitor setup --profile <file>` once per altered profile or bundle.

| Change | Expected refusal before installation or provisioning |
| --- | --- |
| Change one byte of the manifest without updating the profile | Manifest SHA-256 mismatch |
| Replace the test core wheel with the ordinary wheel of the same version | Maxitor wheel SHA-256 mismatch |
| Change a dependency wheel or remove it, in separate attempts | Name the dependency and the digest mismatch or missing file |
| Omit a required transitive dependency and recompute the manifest digest in the profile | Missing dependency pin |

A correctly pinned ordinary bundle passes these integrity checks. T088 verifies the missing socket separately. For each integrity failure compare the selected generation, lock and database with their original state. Restart the last working release without repair. Keep the original core version and socket observation.

## Check a plugin against an older core

**SC-005.** The `compatibility` group uses local test wheels in `$RUN_DIR/targets` with the original `maxitor-core.yaml` and package version from 4.7.0 (`49b64b8a`) and 4.21.1 (`b2d0bdc7b0`). Neither has a socket catalog. Keep them out of the deployment. In a disposable copy of Notes widen only `requires.maxitor` to `>=4.7,<5` so the format decision is visible. The format 4 dependent plugin's core range must include 4.21.1.

Run these checks individually. The first accepts the copy on the installed core. The second exits 1 because 4.7.0 reads navigation format 3 and the copy writes 4. The third exits 1 because 4.21.1 reads plugin passport format 3 even though `probe` meets the requested range.

```sh
maxitor plugin check "$RUN_DIR/targets/notes" --core "$CORE_VERSION"
maxitor plugin check "$RUN_DIR/targets/notes" --core 4.7.0 \
  --core-wheel "$RUN_DIR/targets/maxitor-4.7.0-py3-none-any.whl"
maxitor plugin check "$RUN_DIR/dependent" --core 4.21.1 \
  --core-wheel "$RUN_DIR/targets/maxitor-4.21.1-py3-none-any.whl" --extension probe=1.1.0
```

Repeat the 4.7.0 check without `--core-wheel`. Expect exit 2 naming the installed and requested versions and the missing option. Supply the 4.21.1 wheel for 4.7.0 and expect exit 1 naming the mismatch. Both checks must leave the host unchanged.

## Verify graph ownership

**Phase 6.** Complete SC-001 through SC-005. For the graph check of SC-006, record the results of T077 and T084 before updating the stored graphs. Compare the core, installer and probe exports from separate processes. The probe graph must contain all its actions and its resource, with zero copies in the other two graphs. Verify that the probe graph excludes the host implementation and lists declared setting names without values. Keep SC-006 open for the walkthrough.

## Verify the author guides

**Phase 7.** Start at the “Core extensions” section of the documentation index with an empty project and a fresh stand. Follow only “Writing an extension” to build, check and install the wheel. Record the permitted result, the refusal and the original observation after upgrade. Verify that the socket entry, diagram, passport and profile describe the same grant. Redact secrets from the evidence.

Reference the [phase 6 graph comparison](#verify-graph-ownership) alongside the walkthrough results. Complete SC-006 only when both pass. The expected results here do not count as observed evidence.

```sh
uv run --extra dev python "$HOST" stop --root "$RUN_DIR"
```

Stop only the fixture-owned services. Keep the stand data for inspection. The ordinary stand's reset command is never part of this check.

## Observed author walkthrough

On 2026-12-15 the [Core extensions index](../../docs/README.md#core-extensions) led to [Writing an extension](../../docs/extensions/tutorial/index.md). The shell blocks ran in order from a new project on a fresh PostgreSQL 16 stand. Both profiles pointed into `wheels/tutorial/`. The reference packages from `prepare` stayed separate. No prebuilt probe wheel or source file supplied the implementation.

| Step | Observed result |
| --- | --- |
| Build and review 1.0.0 | Installed and explicit test builds accepted the same wheel. SHA-256 `d11621979614ca2e31042951da0ad46431cf71691de0b9c911ff5b33a9babe7c`. Both listed only `probe-read.version`. |
| Change only the review target | The ordinary 4.22.0 build reported the missing socket. Requesting 4.21.1 without a wheel exited 2. A 4.22.0 wheel for 4.21.1 exited 1. The 4.21.1 target itself lacked the catalog. |
| Prepare and start | The empty ledger preceded the observation table. The first successful `read_version()` returned `4.22.0`. The deliberate `read_version("extra")` raised `invalid_arguments: probe probe-read`. One migration and one observation committed. |
| Review and select 1.1.0 | New wheel SHA-256 `b18262803803b903079b59f308e69314ee222aea0edd0566159bf8a06fc705e2`. Both releases pinned core manifest `a3aec9df937cdef02002cbca46c58e6cbc65d865daf9a5e184b00d5411b13ba8`. |
| Restart and observe | Two ledger rows. The original `6d86f917-87c4-4004-ac96-0d7ae14d3b8f` still held `4.22.0` with a null label. The new row `5ec8b62e-8c7b-4fff-a314-6ec5311e6b12` held `4.22.0` and `updated`. PostgreSQL confirmed both values. The bad call was still refused. |

The [socket list](../../docs/plugins/concept.md#socket-list), [diagram](../../docs/extensions/making-a-socket.md#7-publish-one-consistent-description), both built passports, both profiles and the selected lock agree. The sole consumer is `probe`, capacity is one and the only right is `version` on `probe-read`. Together with the [phase 6 graph comparison](phase-6.md#graphs-before-publication), this completes SC-006.

A separate run of the [operator guide](../../docs/how-to/run-the-core-locally.md#run-a-core-extension) verified the profile and selected core fingerprints after replacing the application container. It preserved `e2dbf143-2042-4aa0-bdd2-7f840dfdeb2b` across three observations with two completed migrations. Both stands were stopped.

The unmodified Notes project passed against installed 4.22.0 and the explicit 4.21.1 target. The latter without a wheel exited 2. A missing file and a 4.7.0 wheel for that request each exited 1.

### Release checks

After an authorized push run `scripts/check_before_pr.sh` for the pushed commit alongside CI. The [core Chromium walkthrough](../../docs/how-to/run-the-core-locally.md#check-it-in-a-browser) also needs the separate ordinary web stand with a local outbox and isolated ports. Check the real Notes card before and after the two browser-only refusal fixtures. Record the actual results before marking T092 complete.

### Browser results on 2026-12-15

The client layout passed in Chromium, Firefox and WebKit on `56992ede`. On the isolated web stand the real Notes offer allowed installation before and after both simulated responses. The card and its details showed `Requires probe >=1.0,<2, missing` and `Requires probe >=1.0,<2, installed 2.0.0` in turn. Each response disabled installation on the card and removed the installation action from the details.

The first direct Notes fixture write returned HTTP 403 because it had no tab binding. The walkthrough now obtains a binding from `POST /api/v1/presence/bind` in each writing context and supplies the initial revision. All 58 Chromium scenarios passed, including a real Notes installation, publishing from a second tab and opening the New note dialog on a phone-sized screen. The [checks on the current revision](https://github.com/bystrovmaxim/gnomon/pull/137/checks) determine release readiness.

A subsequent run exposed a race when Notes sent the Published history before the window changed address. The scale lost the second publication. The [regression test](../../packages/maxitor/maxitor-core/web/tests/panel-history.test.ts) covers both message orders and Back. With the fix, three consecutive Chromium runs of the publication and rollback scenario passed with a 700 ms delay on the shell's navigation response.
