# Implementation plan — Maxitor core extensions

**Branch** `feature/issue-127-core-extensions` · **Date** 2026-12-14 · **Baseline** `b2d0bdc7`

[Issue #127](https://github.com/bystrovmaxim/gnomon/issues/127) · [Clarified specification](spec.md) · [Requirements review](checklists/requirements.md)

## Summary

A platform administrator prepares a complete deployment with `maxitor setup --profile`. The running core keeps its existing environment until restart. The new process validates all packages, contracts and plugin dependencies before loading an extension. It migrates each extension's data as its own role and becomes ready only after the entire set connects.

One working example, `probe`, reads the running core's version through a private test socket. A separate test plugin requires that extension. This proves the lifecycle without shipping a general-purpose socket, Marketplace installation of extensions, event delivery or a new web setup page.

| Agreed decision | Where it is enforced | Acceptance evidence |
| --- | --- | --- |
| Any incompatible installed plugin blocks an update, including a disabled one | Per-organization SDK decisions in setup and startup, coordinated with plugin writes | Two organizations, one disabled blocker, then a compatible update |
| The profile names the entire set | Compare against both the selected lock and enabled registry before changing anything | A profile with `extensions: []` cannot omit an existing `probe` |
| A failed preparation preserves the working installation | Build an isolated release, then switch a single selection link | Restart and retry after failure before publication |
| The operator approves rights explicitly | Compare profile grants with the passport and store approvals for startup | An approved new digest alone cannot add a read |
| The core chooses consumers and capacity | Check the core-owned catalog and bind rights per identity | Test [two listed consumers](contracts/sockets.md#two-consumers-at-setup-and-startup) in both orders at setup and startup. Keep the single working probe and test an unlisted caller separately. |
| A plugin version may require several distinct extensions | Evaluate every declared requirement of that version | Two matches pass. A missing match on either side fails. |
| Both author checks use the requested build | The SDK selects the matching installed core or an explicit local wheel | The 4.7.0 passport rejects navigation format 4. Two builds with the same version can expose different sockets. |
| The administrator selects one core bundle in the profile | Verify the manifest digest, then the exact local core and dependency wheels. Review sockets against that core. | Substitution of another build with the same version fails its digest check. An approved ordinary build fails the socket check for `probe`. |
| Only the core user may read an extension's settings | A [separate settings operation](contracts/deployment.md#private-settings-operation) preserves the role password while the installer handles provisioning. | With different OS accounts, the installer cannot read either file. A failed transfer leaves the old login usable. A retry applies the updated profile. |
| Only the update approval test adds `sdk` | Isolate the [variant of `probe-read`](contracts/sockets.md#update-approval-test) that supports both rights. Keep its core build and 1.1 wheel fixed across both attempts. | Refuse `probe-read.sdk`, keep 1.0 running, then grant only `sdk` and compare the result with the core passport. |
| An `installing` request does not block an extension update | The [installer rechecks compatibility](contracts/deployment.md#queued-installation-and-final-enablement) before provisioning and enablement. | Selecting an incompatible extension first leaves the queued install `failed` with a reason. Enabling the plugin first blocks the update. |
| Check `observations` in the existing core suite | Reuse the [offline model and snapshot comparison](quickstart.md#check-the-observation-model-offline) for the probe. | A snapshot-only change to `label` nullability fails with `observations.label` and both definitions. |
| Each stand scenario has one owner per stage | Follow the [stand assignments](quickstart.md#stand-scenario-owners) in T086–T090. | The same run demonstrates refusal and recovery for a downgrade or missing enabled extension. The unlisted consumer is checked independently at review, setup and startup. |
| Setup creates the migration ledger with the new role and schema | [Provision all three atomically](contracts/deployment.md#publication-boundary). Startup checks the ledger before imports. | An empty ledger permits the first migration. A missing ledger blocks repeat setup and startup even before the first successful activation. |

## Technical Context

| Aspect | Choice |
| --- | --- |
| Language and platform | Python 3.12 baseline, 3.14 CI coverage, PostgreSQL 16, POSIX stand and server. Existing TypeScript/Next.js components for plugin compatibility messages. |
| Dependencies | Pinned AOA from `external/aoa`, existing SDK, PyYAML, JSON Schema, packaging, SCRAM and PostgreSQL resources. Standard library for wheel inspection and process launch. Provision pip in the isolated environment. SQLAlchemy Core for offline snapshot checks as a development dependency. |
| Storage | Deployment directory selected by `MAXITOR_EXTENSIONS_DIR`, private settings per release, stable platform registry, versioned plugin requirements and per-extension ledgers. No changes to the protocol package. |
| Tests | pytest, an offline comparison of the observation model and snapshot, recording connections, a real local stand with generated wheels and two organizations, existing core web tests and browser checks. |
| Project type | Existing Maxitor distribution and plugin SDK with one separate test extension. No independent service in #127. |
| Performance and reliability | No installation or dependency resolution at startup. One inventory read per set of versions rather than one per card. No extension work on ordinary page requests. Each committed migration runs once. Measure SC-001–006 instead of adding a latency target. |
| Scope | One selected release per identity across all organizations. Preserve format 3 while adding 4. Use one working probe, an isolated test of its update permissions and synthetic policy cases. Deployment cutover assumes one shared selection and coordinated restart. |

## Constitution Check

**Before research.** The [decisions in spec 090](spec.md#clarifications) are requirements. The [constitution](../../.specify/memory/constitution.md) and [repository rules](../../AGENTS.md) govern the work. The pre-design checks identify two boundaries to preserve. Maxitor already deploys into separate database namespaces, and a private read must run under AOA without entering the public adapter. No production edits precede tasks and analysis.

| Gate | Design check after research and contracts |
| --- | --- |
| I–V, 23 | [Data model](data-model.md) fixes the identifiers, optional relationships, capacity and lifecycle. The file layout and synchronization choices remain design decisions. Each acceptance outcome has a comparison. |
| 1–14, 17–22, 31–32 | Keep complete current definitions and domain descriptions for new data. Compile the snapshot offline in the canonical namespace. Map to existing runtime namespaces during deployment following [spec 072](../072-maxitor-core/research.md) and [spec 073](../073-plugin-marketplace/plan.md). Keep generated installation SQL and forward changes separate from the snapshot. Never edit historical SQL. Verify model, snapshot, fresh install and upgrade agree. |
| 24–30, 41–54, 59, 62 | AOA actions own decisions and declared dependencies. Resources expose typed operations and return entities. Use direct framework storage bases, transaction-safe wrappers and explicit fields. One new class per named file with the action's immutable parameters and result. Keep CLI parsing, transport and domain rules separate. |
| 55–58, 61, 63–66 | The internal role never comes from a token. Both recipients retain the registered role when the internal name is also present. Typed settings, explicit connection lifetimes and declared context keys keep secrets out of outputs, graphs and actions' ambient state. Check ASCII keys and granted access at each boundary. |
| 60, 67 | Fresh exporters isolate core, installer and probe. `./update-graphs.sh` alone writes stored graphs after green phase tests. Include changes in the phase that changes the model, actions, roles or resources. |
| Workflow, 68–71 | One numbered issue phase per authorized commit. Keep package versions and dated changelogs aligned. CI owns closing checks, browser checks follow an authorized push and the documentation and final changelog follow the closing check in house order. |

**Post-design disposition.** The design preserves the existing Maxitor deployment model and adds no new privilege to the serving role. The snapshot is authoritative for structure and the ledger for applied changes. Check the namespace mapping and access grants in the migration review. There is no outstanding product question for task breakdown. These are design checks only. Runtime acceptance is still pending.

## Project Structure

### Documentation for this feature

| Artifact | Purpose |
| --- | --- |
| [research.md](research.md) | Phase 0 decisions, evidence and alternatives |
| [data-model.md](data-model.md) | Identities, relationships, records, grants and migration floor |
| [contracts/files.md](contracts/files.md) | Passport, profile, release manifest, lock, wheel and command interfaces |
| [contracts/sockets.md](contracts/sockets.md) | Core authorization, author API and example read |
| [contracts/deployment.md](contracts/deployment.md) | Publication, interruption, concurrent writes and readiness |
| [contracts/compatibility.md](contracts/compatibility.md) | Format 4, shared decisions and Marketplace behavior |
| [quickstart.md](quickstart.md) | Future stand checks and expected evidence |

### Source code at the repository root

The paths below locate the proposed changes. Create files during implementation. Keep package extras lazy so `pip install maxitor` alone still supports the graph tool.

```text
packages/
  maxitor-plugin-sdk/src/maxitor_plugin_sdk/
    schemas/                     extension passport, setup profile, core manifest, lock, plugin format 4
    checks.py, compat.py         format dispatch and shared compatibility decisions
    core_target.py               select the installed core or read a local Maxitor wheel
    extensions/                  safe archive inspection, catalog and grant checks
  maxitor/
    pyproject.toml               console entry, extras and SDK lower bounds
    maxitor-core/
      maxitor/cli/               thin dispatcher for maxitor commands
      maxitor/core/
        extension_api/           public types and binding lifetime
        extensions/              catalog, internal role, settings operation, actions and runtime
        storage/                 platform registry and deployment resources
        migrations/              platform/0003, plugins/0009 and plugins/0010
        plugins/                 requirements, admission and administrator results
        launch.py, server.py     select runtime, then validate before readiness
      tests/schema_parity.py     shared offline model and snapshot comparison
      tests/test_probe_schema.py standalone probe check in the core suite
      tests/extension_host/      isolated host build and stand driver
      web/                       existing Plugins page and tests
    maxitor-web/maxitor/web/     plugin author check and combined graph exporter
    tools/plugin-installer/      setup command and final admission checks
  maxitor-extension-probe/       test distribution, version.toml, migrations and graph
scripts/                         package boundaries, stand reuse and check coverage
graph-builder.toml               separate probe export
docs/                            documentation index, author guides and operator reference
```

**Structure decision.** Point the distribution's `maxitor` entry at a small dispatcher in the already packaged `maxitor-core/maxitor` tree. Delegate existing web and plugin commands to [the existing launcher](../../packages/maxitor/maxitor-web/maxitor/web/launch.py). Route author checks to the SDK with the `plugins` extra and setup to the installer with `plugin-installer`. Give only the dispatcher the necessary imports in `scripts/package_boundaries.toml`. Keep the web layer independent of privileged setup code. Exercise missing-extra hints and the installed wheel in packaging tests.

## Requirements trace

| Requirements | Delivery phases | Primary checks |
| --- | --- | --- |
| FR-001–003 | 1, 3, 5, 6 | SC-001–003, SC-005, packaged CLI and offline target selection |
| FR-004–007 | 3, 6 | SC-001–004, verified core bundle, permissions, failed publication and restart |
| FR-008–010 | 4, 5, 6 | SC-001–004, lost deployment, migration history and downgrade |
| FR-011–014 | 2, 6, 7 | SC-002, SC-003, SC-006, grants, graph boundaries and worker rules |
| FR-015–016 | 5, 6 | SC-005, version matrix and concurrent decisions |
| FR-017–018 | 6, 7 | Phase 6 completes SC-001 through SC-005 and records graph ownership for SC-006. Phase 7 completes SC-006 with the author walkthrough. |

## Delivery sequence

The following seven increments correspond to the [issue phases](https://github.com/bystrovmaxim/gnomon/issues/127#2-phases). They are inputs to the next Spec Kit command. Execute each phase's focused tests once, introduce one targeted fault per new behavior to prove detection and restore the fault. Use fixture inventories until later production paths are available. Do not release a partial branch.

| Phase | Implementation boundary | Focused proof |
| --- | --- | --- |
| 1. Passport and check | SDK schema, safe wheel reader, [shared core selection](contracts/files.md#target-core-for-author-checks), socket catalog and `maxitor extension check`. | Compare installed and explicit builds of the same version without executing a sentinel. Reject missing and mismatched targets, hidden private imports, unknown or unlisted sockets and excessive requests. Preserve the base wheel command. |
| 2. Internal API | Define public contracts, immutable bindings, internal dispatch and role. Keep the catalog tied to the host build. | AOA role checks, permitted read, malformed result, route absence, [user and service role checks](contracts/sockets.md#tokens-with-an-internal-role-name), unlisted caller, capacity in both orders and independent grants. |
| 3. Setup | Complete profile, [core bundle verification](contracts/files.md#core-release-manifest), secret references, private files written under the core account, release builder, lock, installer-owned provisioning and publication protocol. Define the private ledger snapshot and create the empty table only when provisioning a new schema. Introduce the registry in `platform/0003` and its installer projection in `plugins/0009`. Update the migration order test in this phase. Use an injected inventory for compatibility cases until phase 5. | Missing or substituted core inputs, missing extension entry, both secret sources, separate OS users, interrupted transfer, package conflict, stale publication, rollback of the role, schema and ledger, reuse after interrupted publication, refusal on a missing ledger and old-environment restart. |
| 4. Startup | Pin the release before importing the server. Perform the full check in lifespan, verify each existing ledger before imports and migrate under restricted roles and bind only after the data is ready. | Empty deployment, tampering, missing role, setting or ledger, failed second migration, repeated startup, floor and binding failure. Enter the application lifespan in tests. |
| 5. Persistence and plugins | Write enabled identities after connection. Add format 4 and the separate version requirements in `plugins/0010`. Route `maxitor plugin check` through the phase 1 target selection. Wire real compatibility into setup, activation, request, retry, enable and final deploy. Show refusals in the existing plugin list and details. | Navigation format 4 against 4.7.0, passport format 4 against 4.21.1, two organizations, disabled blocker, four version cases, coexistence with Notes, direct-call isolation, queue insertion and both orders of final enablement and setup. Update the ordered migration assertions and the core passport tests. |
| 6. Demonstration | Build `probe`, separate ordinary and test bundles of the same core version, and the dependent plugin outside shipped packages. Register its independent exporter. Check the observation model offline before the stand exercises in the [quickstart](quickstart.md). | Record SC-001 through SC-005, including the [eight capacity decisions](quickstart.md#verify-socket-capacity), failure injection and recovery. Record the [graph comparison](quickstart.md#verify-graph-ownership) for SC-006 and leave it open. Verify the ordinary distribution cannot use the private test socket. |
| 7. Documentation and release | Deliver the author and operator references below. Reconcile changed levels, graph files, package metadata, lockfiles and changelogs. | Complete SC-006 using the phase 6 graph results and the [author walkthrough](quickstart.md#verify-the-author-guides) from an empty project on a fresh stand. Confirm no sample profile is installed by default. |

### Author and operator documentation

Add **Core extensions** alongside Plugins in [the documentation index](../../docs/README.md). Link to `docs/extensions/tutorial/index.md`, a standalone “Writing an extension” guide, and `docs/extensions/making-a-socket.md` for core authors. The first takes a new author from an empty project through packaging, access approval, an allowed read, a denied read and a forward update. The second covers all eight points in section 1.4 of #127 and both capacity cases. Include a socket list, permissions and data-flow diagram. The only runnable example in this issue uses the test host.

Update the [plugin concept](../../docs/plugins/concept.md), [compatibility page](../../docs/plugins/compatibility.md), [Core API](../../docs/plugins/core-api.md), [responsibility split](../../docs/plugins/responsibilities.md), [core README](../../packages/maxitor/maxitor-core/README.md) and [local guide](../../docs/how-to/run-the-core-locally.md). Show how to prepare a local bundle, pin its manifest in a profile, diagnose a mismatch and confirm both digests in the lock. Document the host permission to launch the settings operation as the core user, a denied launch and safe recovery. Make the future `events` profile visibly illustrative. Show both installed and local wheel checks in the extension guide, [plugin tutorial](../../docs/plugins/tutorial/02-a-copy-of-the-template.md) and [SDK README](../../packages/maxitor-plugin-sdk/README.md). Update the [command overview](../../packages/maxitor/README.md). Explain the new requirement for a different version and how to diagnose a wrong wheel. Keep `plugin build` tied to its installed core. Explain which plugin states block an extension update, how to diagnose a failed queued install, what survives a failed setup and what to restore after committed migrations.

### Versions and checks

At the baseline, Maxitor is 4.21.1 and the SDK is 1.10.2. Target the next compatible minors, 4.22.0 and 1.11.0, and align both `core` and `plugins` SDK requirements to `>=1.11,<2`. Verify the actual baseline again before release. Keep SDK major 1 and the existing template bounds. Track changes to `maxitor-web`, `maxitor-core/web` and `tools/plugin-installer` with their own `version.toml` files and corresponding manifests. The probe gets its own package metadata and graph. Do not ship it in the ordinary workspace installation.

Keep the test host outside production wheel paths. Build the main host with only `version`. Give the update approval test its own isolated build of the same host with `version` and `sdk`, matching handlers and its own pinned manifest. Keep both variants out of the ordinary distribution. Use no production switch. Include its tests in the existing core suite and install the probe only into the fixture's target environment. Load setup actions in the installer exporter and runtime actions in the existing combined exporter. Add a probe graph build command with its own source path in a fresh process. Check that the combined graph, installer graph and probe graph contain only the expected owners. The plugin runner changes only if its own behavior or graph changes.

## Complexity Tracking

| Boundary | Why it exists | Simpler approach considered |
| --- | --- | --- |
| Immutable release and selection link | Failed dependency resolution must preserve a restartable installation. | In-place installation changes the working interpreter before validation. |
| Enabled registry, selected lock and private ledger | A missing deployment, a staged update and a partially migrated schema have distinct recovery rules. | A single version cannot distinguish these cases. |
| Application schemas and forward deployment SQL | Preserve the mandatory isolated roles in #127 and existing core schema mapping while retaining canonical snapshot review. | A shared runtime namespace would invalidate the extension isolation test. |
