# Maxitor core extensions

**Feature branch** `feature/issue-127-core-extensions` · **Created** 2026-12-14 · **Status** Clarified

[Issue #127](https://github.com/bystrovmaxim/gnomon/issues/127) · Step 12.1 of [Maxitor plugins](https://github.com/bystrovmaxim/gnomon/issues/72)

A platform administrator can add a trusted capability to an entire Maxitor installation, inspect its permissions before installing it and reproduce the same installation after a rebuild. An organization administrator can then install a plugin that needs that capability. Installing the plugin cannot change what runs inside the core.

An **extension** runs inside a core process. A **socket** is a point where the core allows an extension to do one named job. Its contract names the extensions that may connect, whether they may share the socket, what they may ask for and what the core returns or refuses. Each socket exists to meet a specific extension's need.

## Clarifications

### Session 2026-12-14

- Q: May an extension update break compatibility with an installed plugin? → A: No. Any incompatible installed plugin in any organization blocks the update, even if the plugin is disabled.
- Q: Must the setup profile list every extension on the platform? → A: Yes. Each profile describes the complete set. Setup refuses a profile that omits any previously installed extension.
- Q: What happens if setup fails while preparing an update? → A: The existing installation must keep working and restart on its previous release without manual repair.
- Q: How does the platform administrator approve extension permissions? → A: The profile explicitly lists the permitted sockets and rights for each extension. On first install and on updates, setup refuses any request outside that list.
- Q: May another extension use a socket created for a particular extension? → A: Only if the core lists that extension in the socket contract. Each contract also specifies whether several listed extensions may connect at once. Profile approval cannot override either rule.

**Follow-up after the consistency review**

- Q: How many extensions may one plugin version require? → A: Zero or more distinct extensions. Every declared requirement must be met for installation. Each plugin version declares its own requirements.
- Q: Which core should an author check against? → A: Both `maxitor plugin check` and `maxitor extension check` use the installed core when its version matches `--core`. To check another version, supply its local wheel with `--core-wheel`. An explicit wheel selects the build even when the versions match.
- Q: Where does `maxitor setup` get the exact core build and its dependencies? → A: The administrator selects a local release bundle through `core.manifest` and `core.sha256` in the profile. The manifest pins the Maxitor wheel and all core dependencies by version and SHA-256. Setup uses only those verified files for the core.
- Q: How can setup preserve a database password when the installer and core run as different OS users? → A: A separate operation within `maxitor setup` runs as the core user. It carries the existing extension role password into the new settings file without giving it to the installer, changing it in PostgreSQL or widening file access.
- Q: How do we test an update asking for a new right when the example socket offers only `version`? → A: Use an isolated variant of `probe-read` offering `version` and `sdk` only for this approval test. The same `probe` extension requests `version` in 1.0 and both rights in the test update to 1.1. The main example keeps only `version`.
- Q: Does an installation waiting in `installing` block an extension update? → A: No. Only installed versions in `enabled` or `disabled` block an incompatible update. The installer rechecks compatibility before completing a queued installation. A conflict leaves the plugin in `failed` with the reason.
- Q: Where do we check that the probe's model matches its table? → A: Add a dedicated offline test to the existing Maxitor core suite. Reuse the core's model and snapshot comparison for `observations` without starting PostgreSQL or the stand.
- Q: When is SC-006 complete? → A: Keep six success criteria. Phase 6 completes SC-001 through SC-005 and records the graph comparison for SC-006. Phase 7 completes SC-006 after a developer follows the completed tutorial from an empty project on a fresh stand.
- Q: Which stand group owns refusals that also require recovery? → A: Run each scenario once at each required stage. `refusals` checks rejected inputs and access. `interruption` checks interrupted preparation, migration failure, downgrade and disappearance of an enabled extension through recovery. Reuse the result for every applicable success criterion.
- Q: How can we check a plugin that requires two extensions with one working `probe`? → A: Use `probe_aux` only in test data. Compare the SDK, `maxitor plugin check` and installer decisions when both requirements match, when `probe_aux` is missing and when `probe` is out of range.
- Q: How does the stand obtain `probe` 1.2.0 and 2.0.0 for compatibility checks? → A: Build installable wheels from isolated copies of the main 1.1.0 source. Give each its own version, SHA-256 and complete setup profile. Use the same code, permissions, settings and migrations.
- Q: How can a first start distinguish a new schema from a lost migration ledger? → A: Setup creates the empty `extension_migrations` table in the same transaction as the new role and schema. If the table is missing from an existing schema, both setup and startup refuse to continue, even before the first successful activation.

## User Scenarios & Testing

The test extension `probe` asks a private test action for the running core's version through one exclusive socket. It records the answer in its own data. The operator can compare that observation with the public core passport. The test supplies one ordinary setting and one secret. It needs no production extension.

### User Story 1 — Review an extension before trusting it (P1)

An extension author wants to check a release against the operator's chosen core version. The operator wants to see the access that release requests before it runs.

**Independent test.** Check the same release against a core with the test socket and one without it. No installation or database access is needed for this comparison.

1. **Given** a compatible release, **when** the author checks its passport and package, **then** the check succeeds and the operator can identify the requested read and all required settings, including which are secret.
2. **Given** a core without that socket, **when** the author checks the release, **then** the refusal names the missing socket and target core version.
3. **Given** a release asking for a read absent from the target socket contract or importing a private part of the core, **when** checked, **then** the author can identify the forbidden request or import. The check does not enable the extension.
4. **Given** a valid `probe` package and a profile that omits permission to read the core version, **when** the administrator runs setup for the first time, **then** setup names the unapproved socket or right and installs nothing. Adding the missing permission to the profile lets the same package pass.
5. **Given** a separate test host where `probe-read` supports both `version` and `sdk`, **when** the administrator selects the 1.1 update requesting both rights but keeps the 1.0 approval for `version` alone, **then** setup names the missing `probe-read.sdk` approval. Version 1.0 keeps running with its original rights. Adding only `sdk` to the profile lets the same 1.1 wheel install. After activation it can read the SDK major version.

### User Story 2 — Prepare a deployment and start it unattended (P1)

The platform administrator prepares the installation once. Restarting or rebuilding the stand must reproduce the approved capabilities without a web setup step.

**Independent test.** Start an empty installation. Prepare `probe` from a profile selecting the test core over an ordinary build of the same version. Compare the approved build and the recorded observation on first start, restart and rebuild.

1. **Given** an installation that has never enabled an extension, **when** it starts with no extensions configured, **then** the existing site works and the first visitor cannot configure the platform.
2. **Given** the approved package, settings and secret reference, **when** the administrator runs setup, **then** it prepares the package, private settings and data area without prompting. Before the first start, `ext_probe.extension_migrations` exists with zero rows and `observations` does not exist. Startup applies the first migration and enables the extension.
3. **Given** the prepared deployment, **when** the core restarts without installer credentials, **then** the same release records the running version again. Startup installs nothing and asks no questions.
4. **Given** a profile containing the secret value itself or a package that conflicts with the core's dependencies, **when** setup runs, **then** setup refuses the deployment and explains what to correct without printing the secret.
5. **Given** a secret supplied first through an environment variable and then through a referenced file, **when** the operator prepares each deployment, **then** both succeed. A different unprivileged local user cannot read the settings file.
6. **Given** an installation with only `probe`, **when** the administrator submits a profile that lists no extensions, **then** setup names the missing `probe` and leaves the installation unchanged. The complete profile selects the core and lists `probe` as its only extension.
7. **Given** two builds of the same core version and only one with `probe-read`, **when** the profile selects the test build, **then** setup uses its socket catalog and installs its exact wheel and pinned dependencies. Selecting the ordinary build with its own valid manifest refuses `probe` for the missing socket.

### User Story 3 — Keep the socket private and enforce its limits (P1)

A core maintainer can grant one read without handing an extension the rest of an action or opening a new public route.

**Independent test.** Exercise the permitted read through the test socket. Try the same internal operation without extension authority, with a person's credentials and with a plugin's credentials.

1. **Given** an enabled `probe` on the main test host, **when** it requests the permitted read, **then** it receives only the version. A request outside the grant fails even if the extension omits its own checks.
2. **Given** a signed-in administrator or a plugin, **when** either tries to reach the socket from the network, **then** no such route exists. A direct internal call without the required role is also refused.
3. **Given** the extension's data access, **when** it stores an observation, **then** it can read it back. Attempts through the same access to read or change core, plugin or other extension data fail.
4. **Given** a free socket and an extension outside its permitted list, **when** the profile approves every requested right, **then** the core still refuses the extension and identifies the socket and extension.
5. **Given** two permitted identities in test data with individually approved requests, **when** setup and startup each check both request orders, **then** capacity one rejects the pair and capacity two accepts it. Only the identity approved for the read receives it.
6. **Given** an otherwise valid user or service token that names both a registered role and the internal extension role, **when** its recipient authenticates it, **then** the caller keeps the registered role and cannot perform the private read. The same read succeeds in an authorized context created by the core.

### User Story 4 — Update in place and recover from a bad deployment (P1)

An operator can upgrade a release without losing its data. If the deployment is incomplete, the operator needs a precise reason to repair it before serving traffic.

**Independent test.** Keep a known observation from `probe` 1.0. Deploy 1.1 with a new field for the observation, start it and restart once. Try the old release and then omit the extension entirely.

1. **Given** data written by 1.0, **when** 1.1 first starts, **then** it advances its own data and can still read the observation. The next start repeats no completed change.
2. **Given** the data now requires 1.1, **when** the operator supplies a valid, correctly locked 1.0 deployment, **then** startup stops and identifies both versions. The data stays at 1.1.
3. **Given** a previously enabled extension, **when** the operator omits its entire deployment or substitutes another identifier, **then** startup names the missing extension. Restoring its compatible release lets the core resume with the same data.
4. **Given** two organizations on the same platform where only the second has a plugin requiring `probe >=1.0,<2`, **when** the operator proposes an update from 1.1 to 2.0, **then** setup refuses it both with that plugin enabled and with it disabled. The operator can identify the affected organization, plugin and version conflict. An update to a compatible 1.2 passes the same check.
5. **Given** a working `probe` 1.0 deployment, **when** setup fails after preparing the 1.1 package but before completing setup, **then** the running core continues to serve the original release. Restarting without repair still loads 1.0 with its original settings and observations. The operator can retry the same update.
6. **Given** separate installer and core OS accounts, **when** the administrator updates `probe` from 1.0 to 1.1 with a changed setting and a new secret reference, **then** 1.1 uses the new values and the same `ext_probe` password. The installer cannot read either `probe.env`. If the transfer fails, 1.0 can still reconnect and restart with its original settings.
7. **Given** a model that allows a null `label` for observations created in 1.0, **when** a developer makes `label` mandatory in the 1.1 snapshot alone, **then** the offline check identifies `observations.label` and reports the difference in nullability. Restoring the nullable column makes the check pass.
8. **Given** an existing `ext_probe` schema whose `extension_migrations` table is missing, **when** the operator repeats setup or starts the core, **then** each operation names the missing table and stops. The existing data and selected release remain unchanged. This also applies when a migration committed but the first connection failed before activation.

### User Story 5 — Install a plugin that needs an extension (P2)

An organization administrator can tell whether a plugin will work on this installation and what the platform administrator would need to supply.

**Independent test.** Evaluate an otherwise compatible plugin requiring `probe >=1.0,<2` on four separate installations. Keep all ordinary plugin dependencies the same.

| Enabled version of `probe` | Expected decision |
| --- | --- |
| Absent | Refuse the plugin and name the missing extension and range. |
| 1.0 | Accept the inclusive lower bound. |
| 1.1 | Accept the compatible update. |
| 2.0 | Refuse the plugin and report the installed version and required range. |

1. **Given** either refusal, **when** the organization administrator requests installation, **then** the plugin stays uninstalled and the extension set does not change.
2. **Given** a suitable extension, **when** a plugin also needs another plugin, **then** both requirements must hold. A plugin with a matching name cannot satisfy an extension requirement.
3. **Given** the current Notes template with no extension requirement, **when** checked on a core with no extensions, **then** its existing compatibility decision is unchanged.
4. **Given** a plugin version that requires [two extensions](#checking-two-extension-requirements), **when** only one meets its required range, **then** the version remains visible in the Marketplace and installation is refused with the unmet requirement. When both match, the otherwise compatible version can be installed.
5. **Given** an installed version and a newer offer of the same plugin with different requirements, **when** setup checks an extension update, **then** it uses only the requirements of the installed version.
6. **Given** a plugin whose version range includes two cores but whose navigation format only the newer one reads, **when** its author checks the older core by supplying its wheel on the newer installation, **then** the check names the unsupported format and the older version. The same plugin passes on the newer core.
7. **Given** a plugin requiring `probe >=1.0,<2` queued on 1.1, **when** setup selects 2.0 before the plugin is enabled, **then** the update proceeds. The installer rechecks the queued version and marks it `failed` with the required range and conflicting version. No part of the plugin is installed for the organization.
8. **Given** the same request, **when** the plugin reaches `enabled` before setup selects 2.0, **then** setup refuses the incompatible update and preserves 1.1. The plugin remains protected if later disabled.

#### Checking two extension requirements

Use one otherwise compatible format 4 plugin version requiring both `probe >=1.0,<2` and `probe_aux >=2.0,<3`. Keep both requirements in its passport for every case. Change only the available versions in the test data. The SDK, `maxitor plugin check` and the installer must agree on each row.

| `probe` | `probe_aux` | Expected decision |
| --- | --- | --- |
| 1.1.0 | 2.1.0 | Accept the installation. |
| 1.1.0 | Absent | Refuse with `extension_missing` for `probe_aux >=2.0,<3`. |
| 2.0.0 | 2.1.0 | Refuse with `extension_range` for `probe >=1.0,<2` and report version 2.0.0. |

Both refusals leave the plugin version visible in the Marketplace and create no installation request. `probe_aux` exists only in the test passport and simulated inventories. The stand still runs only `probe`.

### Edge Cases

Change one condition at a time in an otherwise valid deployment. A startup refusal prevents the whole core from becoming ready. Each failure must identify the affected extension or file and the reason, without exposing credentials.

| Condition | First check exercised | Expected outcome |
| --- | --- | --- |
| The requested core differs from the installed version and no wheel is supplied | Both author checks | Name the requested and installed versions and explain how to supply `--core-wheel`. |
| A supplied core wheel is unreadable, belongs to another package, has the wrong version or lacks a valid core passport | Both author checks | Explain the error even if the installed core would pass. Never fall back to the installed build. |
| Missing core selection, unreadable manifest or incorrect manifest SHA-256 | Setup | Identify the profile field or manifest and stop before installing packages or provisioning roles. |
| A required package is unpinned, its wheel is missing or its digest or metadata differs from the manifest | Setup | Name the affected package and reason. Leave the previous selection intact. No fallback to another build. |
| A profile omits an installed extension, even one prepared for its first start | Setup | Name every missing identifier before changing packages, files or data. |
| Missing secret source or literal secret in the profile | Setup | Identify the setting by name. Write no secret into the profile, lock or diagnostic. |
| The settings operation cannot run as the core user, fails mid-transfer or cannot verify the previous settings | Setup | Identify the extension and failed step. Stop before provisioning or publication. Do not change the old file, relax permissions or reset the role password. |
| Supplied package differs from the approved fingerprint | Setup | Refuse that package before installation. |
| Dependency verification fails after package installation, or writing the prepared lock fails | Setup | Keep the previous deployment usable both immediately and after restart. A retry must not require manual cleanup. |
| Wheel changed after setup, lock missing or inconsistent, or duplicate extension identity | Startup | Stop before loading extension code. No unlisted package joins the deployment. |
| The test extension has an incompatible core range, unknown socket, excessive request or missing setting | Startup | Reject the deployment before importing the extension. |
| The deployed passport requests a right the socket supports but setup did not approve | Startup | Refuse the request before loading the extension and identify the missing approval. |
| An unlisted extension requests a free socket with profile approval | Passport check, setup and startup, tested separately | Refuse the unlisted identity at each stage. Name the socket and extension. |
| Two individually permitted test identities claim the same socket | Setup and startup, tested separately | At capacity one, name the socket and both claimants in a stable refusal. At capacity two, accept both with separate grants. Reversing the order changes neither result. |
| Installed release differs from the lock, or the package, role or schema is missing | Startup | Report the mismatch or missing prerequisite. Do not repair it with elevated privileges. |
| A provisioned schema has lost its migration ledger, with or without an enabled record | Repeat setup and startup, tested separately | Name the extension and the missing table. Do not recreate it, publish a candidate, import an extension or replay SQL. |
| Package import or socket connection fails | Startup | Identify the failed step. Do not report the release as newly enabled. |
| A migration fails | Startup | Stop before connecting the affected extension. A retry must not skip the failed change or repeat a completed one. |
| All extension files and the lock disappear after first enablement | Startup | Detect the missing extension from the platform record even when the folder looks unused. |
| An extension requirement also specifies a download source | Plugin passport check | Refuse the declaration. No package is fetched. |
| One plugin version names the same extension twice, even with different ranges | Plugin passport check | Refuse the passport and name the repeated extension. |

## Requirements

### Functional Requirements

#### Review and deployment

- **FR-001 — Ownership.** Only the platform administrator with server access can prepare extensions. Marketplace actions, plugin passports and web visitors MUST have no way to add, replace or remove them. Maxitor ships no default profile.
- **FR-002 — Passport.** The plugin SDK MUST publish a JSON Schema for `maxitor-extension.yaml` alongside the plugin passport schema. Each passport declares the extension identifier, version, supported core range, location of its forward SQL migrations, every required setting with its secret flag, and each socket with the rights requested. The core determines the extension's schema name.
- **FR-003 — Review.** Both `maxitor extension check` and `maxitor plugin check` MUST use the passport of the build selected by `--core <version>`. Without `--core-wheel`, the installed version MUST match. An explicit `--core-wheel <path>` MUST select a local Maxitor wheel of that version, even when the installed version matches. Refuse an unavailable or mismatched target with the reason. Neither check may fetch, install or run the supplied code.
  - `maxitor extension check` MUST validate the extension passport and wheel against the selected core. Check the extension's core range and imports. Use that build's socket catalog to verify socket availability, eligibility and requested rights. The only permitted imports from the core are through `maxitor.core.extension_api`. Before installation, the administrator can inspect the package, version and fingerprint in the profile and compare the approved permissions with those requested in the passport.
- **FR-004 — Setup.** `maxitor setup --profile <file>` MUST be the sole writer of the deployment folder and lock.
  - Each profile MUST give the path to a local release manifest in `core.manifest` and its SHA-256 in `core.sha256`. The manifest MUST identify one Maxitor wheel and every direct and transitive dependency of `maxitor[core]` for the target environment by package, exact version, local wheel and SHA-256. Before installation or provisioning, verify the manifest, completeness of the dependency set, wheel metadata and digests. Use the verified core's passport and sockets for all setup decisions and install the same verified files. Never substitute the installed core or fetch replacements for these files.
  - The profile MUST list every installed extension and every proposed addition. Before any changes, setup MUST check it against the current lock and the platform's record of enabled extensions. Refuse omissions by name without modifying the deployment.
  - For each extension, the administrator MUST explicitly list the permitted sockets and rights in the profile. On first installation and every update, setup MUST check the complete set against the core's socket contracts and the profile before changing the deployment. Refuse any violation and name the socket, affected extensions and violated rule or missing permission. Approving a package fingerprint alone grants no rights.
  - For a complete profile, setup verifies each extension against the profile's version and SHA-256, installs the approved wheels and dependencies into the core environment or image, and checks the resulting environment with `pip check`. A dependency conflict fails setup. No interactive input is required.
  - If preparation fails or is interrupted, the previous deployment MUST remain usable without repair. Preserve its packages and dependencies, settings, credentials, passports, wheels, lock and data. An incomplete release must never become active. This guarantee covers setup. Forward migrations begin at core startup under FR-009.
- **FR-005 — Secrets.** A profile supplies ordinary values directly and secrets by reference to an environment variable or file. Setup MUST reject inline secret values and unresolved references. Only the core's operating-system user may read the generated `<id>.env`, including the extension role's password.
  - During an update or retry, a separate settings operation within `maxitor setup` MUST run as the core user. It MUST preserve the existing role password for that extension, take all application settings from the new profile and write a fresh private file. Leave the previous file and database password unchanged.
  - Setup MUST keep existing role passwords and private files inaccessible to the installer. The settings operation and serving core MUST receive no installer credentials. If the transfer cannot be verified, stop before provisioning or publication. Never widen access or generate a replacement password as a fallback.
  - Core credentials, schema names and connection settings stay in the core environment. Logs, refusals, locks and graphs MUST contain no secret values.
- **FR-006 — Deployment.** `MAXITOR_EXTENSIONS_DIR` identifies one deployment folder. Each extension has its own directory containing its passport, wheel and settings file. The shared `extensions.lock` records the selected core version, manifest and core wheel digests, and each extension package, version and wheel SHA-256. The prepared deployment can be supplied with the image or mounted on the stand. Only extensions in this deployment may load.
- **FR-007 — Data ownership.** For a new identity, setup MUST create the `ext_<id>` role, its private schema and an empty `extension_migrations` table in one transaction using the installer credentials. Failure rolls back all three. Setup runs no extension migrations. Updates and retries MUST preserve the existing ledger and refuse publication if it is missing. The extension's own resource uses its restricted role. The core's ordinary role gains no provisioning rights. An extension may read core data only through the actions explicitly offered to it.

#### Startup and continuity

- **FR-008 — Check the entire set.** Before importing extension packages, the core MUST reconcile the folders, passports, lock, installed releases and previously enabled identities. Verify each wheel fingerprint, the core range and all required settings in each `<id>.env`. Recheck permitted identities, simultaneous use and requested rights against the running core's socket contracts and the approvals recorded by setup. Check that every provisioned schema has its migration ledger even if the extension has never been enabled. A missing ledger MUST stop startup before any extension import or extension migration. An installed package outside the deployment is insufficient to enable an extension.
- **FR-009 — Enable.** Startup MUST load the already installed release, run only outstanding migrations under the extension's own role and connect it to its declared sockets after its data is ready. Each migration and its ledger entry MUST commit together. Retry begins at the first unapplied file. Startup MUST NOT install packages, create roles or schemas, or create or rebuild the ledger. A failed check, import, migration or connection stops startup with a specific reason.
- **FR-010 — Remember.** The core MUST record every successfully enabled extension in `platform` independently of the deployment files. Once enabled, that identity is required on every start. Updating the same identity moves its schema forward in place. Refuse any release older than the version its schema has reached. Removal, replacement and reverse migrations are outside this feature.

#### Socket contracts

- **FR-011 — Purpose and rights.** The core adds a socket only for a named extension's demonstrated need. Its contract MUST specify its purpose, typed actions, inputs, results and events, permissions, limits and response to each violation.
  - The core MUST list the permitted extension identifiers for each socket. It refuses any other identity even when the socket is free and the profile approves access.
  - Each contract MUST specify how many extensions may connect at once. An exclusive socket accepts at most one listed extension. A shared socket accepts listed extensions up to its stated limit. If a set exceeds that limit, reject the set regardless of order.
  - At runtime the core enforces all limits for each extension and grants only rights that its passport requests, its profile entry approves and the socket contract permits. Sharing a socket never transfers rights between extensions.
- **FR-012 — Internal calls.** Only the core can grant `CoreExtensionRole` to an internal call. User and service tokens cannot confer it. If the internal role name appears alongside a registered role, the recipient MUST ignore the internal name and preserve the registered role of the otherwise valid token. Reads reserved for extensions MUST require `CoreExtensionRole`, stay out of the public routes and receive only the inputs declared for the read. The socket must never expose the calling action's parameters, intermediate state or context. Any network operation offered for an extension is a separate core action with its own role check.
- **FR-013 — Background work.** A socket that supports long-running or background work MUST assign it to a separate core process started by `maxitor-core worker <id>`. A stalled worker must leave the site usable. Its service restarts after failure and with a core update. This is a rule for authors of such sockets. [Issue #95](https://github.com/bystrovmaxim/gnomon/issues/95) introduces the first production worker socket.
- **FR-014 — Version and graph.** Adding a socket raises the core's minor version. Changing or removing one raises its major version. Each extension has its own `version.toml` and graph. Its actions and resource appear only in its graph. Declared setting names appear without their values.

#### Compatibility and acceptance

- **FR-015 — Plugin passports.** A plugin version using format 4 MAY declare zero or more extension requirements. Each entry MUST contain exactly `extension` and `version`, with no `source`. The same extension identifier MUST NOT occur twice among that version's requirements. Ordinary plugin dependencies keep their own form. The core continues to read format 3. An extension requirement grants no socket rights and never triggers setup.

  ```yaml
  dependencies:
    - extension: probe
      version: ">=1.0,<2"
  ```

- **FR-016 — One compatibility decision.** The shared SDK compatibility check MUST treat an enabled extension as a versioned node distinct from the core and plugins. Use the existing version-range rules for both extension-to-core and plugin-to-extension checks. The SDK and the installer's decision MUST agree for the same inputs. A refusal names the plugin, extension, required range and actual version or absence.
  `maxitor plugin check` MUST use the selected core's supported formats and SDK major under FR-003. It MUST work with a valid core passport from before socket catalogs existed. A simulated extension inventory cannot change what the core can read.
  The Marketplace MAY list a valid plugin version even when a required extension is absent or out of range. Installation MUST satisfy every extension requirement of the version being installed, together with its ordinary plugin dependencies. Different versions of the same plugin may declare different requirements.
  - Before changing the deployment, setup MUST check the proposed extension version against the exact plugin versions in `enabled` or `disabled` in every organization. Only those states count as installed. On conflict, report the affected organizations, plugins, required ranges and proposed version. Preserve the current release and each plugin's state.
  - An incompatible request or retry MUST be refused before queueing. A queued request or retry in `installing` MUST NOT block setup or activation. Setup leaves the request in its current state. Before provisioning or enabling the queued plugin, the installer MUST recheck its requirements against the active extensions and any selected release awaiting activation. If either conflicts, mark the queued installation `failed` with a reason visible to the organization. Leave no partial installation. An extension update and final plugin enablement MUST never commit an incompatible pair.
- **FR-017 — Demonstration.** Provide a test extension, a test socket and a dependent test plugin. Each socket requires a test extension and a test for every refusal. Demonstrate the successful lifecycle and the refusal cases on the local stand, including an invalid caller, competing claims and a failed update. The example is reproducible without installing the future event delivery service.
  - Assign each stand scenario at each required stage to one task. The `refusals` group checks invalid extension packages, socket contracts, access and startup inputs. Keep the paired profile approvals in `approvals` and plugin decisions in `compatibility`. The `interruption` group owns the complete refusal and recovery sequence for a failed migration, a downgrade or the disappearance of an enabled extension. It also covers core bundle integrity and failures during preparation or publication. Keep distinct checks at passport review, setup and startup wherever the contract requires all three.
  - Exercise the [two-consumer cases](contracts/sockets.md#two-consumers-at-setup-and-startup) with test data at the socket checks used by setup and startup. Keep `probe` as the only working extension. The test must leave the packaged catalogs and deployment unchanged.
  - The update approval test MUST use an isolated variant of `probe-read` that supports both `version` and `sdk` from the first installation through the retry. Only the isolated 1.1.0 approval wheel requests `sdk`. All other stand releases and the author tutorial MUST keep the single `version` read. The ordinary core ships neither test contract.
  - For the [compatibility checks](quickstart.md#probe-releases-for-compatibility), the stand MUST build `probe` 1.2.0 and 2.0.0 from the main 1.1.0 source during preparation. Change only the version in the extension passport and package metadata. Preserve the identity, code, core range, `probe-read.version` permission, settings and migration files. Compute each finished wheel's SHA-256 and pin its path, version and digest in a separate complete profile using the same core build. Use `maxitor setup` and core startup to exercise selection and activation.
  - The core test suite MUST include a separate test comparing the probe's current observation model with the `observations` snapshot without a database connection. Use the same comparison as for core entities. Report missing or unexpected columns, incompatible types and differences in nullability with the affected table and field.
- **FR-018 — Guides.** “Making a socket in the core” MUST walk core authors through the test socket, including the permitted extension identifiers, sharing rules, rights, security, refusals, tests, diagram and version rules. The documentation index (`docs/README.md`) MUST have a dedicated “Core extensions” section alongside “Plugins”. Link it to a separate “Writing an extension” tutorial that walks an author from an empty project to a working test extension. Show how the passport requests socket rights, how the administrator approves them in the profile and how to diagnose an unapproved request. Cover settings and secret references, data migrations, packaging, checks, installation, an allowed and a refused call, and an in-place update with expected results. The plugin and extension guides MUST each show how to check the installed build and a different release offline, including the refusal when its wheel is missing. The plugin concept must compare plugins and extensions, list sockets and illustrate data ownership, trust and dependencies. The core README and local stand guide must show how to prepare the release bundle, pin the manifest in a profile, diagnose a digest mismatch and verify the selected build. Cover setup, the deployment folder, lock, recovery and updates. Explain how to run the settings operation under the core account and diagnose a failed transfer without exposing credentials. Label the `events` profile as a future example until #95 ships. Review the Core API and responsibilities pages under #72.

### Key Entities

| Term | Meaning and relationships |
| --- | --- |
| Extension | One identity for the whole installation. One release at a time owns the identity's data. |
| Passport | One release's declaration of compatibility, migrations, settings and socket requests. |
| Profile | The administrator's selection of one core build and all extensions for an installation. It pins the release manifest and one release per extension, lists approved sockets and rights, and supplies ordinary values or secret references. |
| Core release manifest | The list of local wheels, exact versions and digests for the core and its dependencies, prepared before setup. |
| Lock | One record of the approved packages, versions and fingerprints for the deployment. |
| Socket | A named core capability. An extension may request several sockets. Each socket lists one or more permitted extension identities and limits how many can connect at once. A listed identity need not be connected. |
| Enabled extension | The platform records the last successfully activated release of each required identity. |
| Migration ledger | Each private schema records its committed migrations in `extension_migrations`. These records set the minimum release that may run, even when activation has yet to succeed. |
| Extension requirement | A plugin version has zero or more requirements. Each belongs to exactly one plugin version and names exactly one extension identifier and one version range. Multiple plugins and versions may require the same extension. The target can be absent from the installation. |

## Success Criteria

### Measurable Outcomes

- **SC-001 — Repeatability.** On the local stand, one setup followed by an initial start, a restart and a rebuild gives the expected version on all three occasions, with zero prompts and zero additional installations at startup. The core wheel and manifest digests in the lock match the approved bundle throughout. Substituting the ordinary wheel at the same version fails before installation. Its own correctly pinned bundle fails the socket check for `probe`.
- **SC-002 — Refusals.** Exercise each invalid case once at each indicated operation and record the reason. Reuse refusal evidence from SC-004 for cases that also require recovery. No rejected deployment serves traffic and no diagnostic contains the test secret. In Story 2 the incomplete profile names `probe` and leaves the installed packages, files and data unchanged. With the ledger missing from an existing schema, repeat setup and startup each identify `ext_probe.extension_migrations`. Verify zero replacement tables, zero replayed migrations and no change to the selection or data.
- **SC-003 — Access.** The two requests lacking profile approval in Story 1 fail before deployment changes. Each passes the permission check once the missing approval is present. The main example returns only the core version. In the isolated update test, the refused attempt preserves the 1.0 release, lock, data and `version` grant. The `sdk` read is denied until the approved 1.1 release starts. Its result then equals the SDK major in the core passport.
  An unlisted identity with matching profile approvals fails even on a free socket. The [eight capacity checks](quickstart.md#verify-socket-capacity) produce four refusals at capacity one and four approvals at capacity two. Only `probe` receives the version read.
  Both [tokens with an internal role name](contracts/sockets.md#tokens-with-an-internal-role-name) authenticate with exactly their registered role. All attempts to make the private read as a person, a plugin or an unauthorized internal caller fail. The authorized core call succeeds. Attempts through the extension's own data access produce zero reads or writes outside its area.
- **SC-004 — Continuity.** Starting from a working deployment, verify that each preparation failure leaves the previous release usable before and after restart without manual repair. With two OS accounts, verify that the installer cannot read either settings file, the role password stays unchanged and the previous release reconnects after an interrupted transfer. A successful retry applies the new profile. After two starts the original observation remains readable and each change has run once. A downgrade or missing extension blocks startup. Restoring the compatible release recovers the observation without manual data repair.
  Fresh setup leaves an empty ledger. A provisioning failure leaves no new role, schema or ledger. Retrying after a provisioning commit reuses all three. Verify one ledger entry per committed file after the first start, a failed migration and its retry.
  The offline comparison passes for the current model and snapshot. Changing only the snapshot to require `observations.label` fails the check and names that column. The stand verifies that the 1.0 observation still has a null label after upgrade.
- **SC-005 — Compatibility.** The author and installer agree on all four single-extension cases in Story 5. For all three [two-extension cases](#checking-two-extension-requirements), the SDK, `maxitor plugin check` and the installer agree on the decision and identify the same unmet requirement on refusal. The passport check rejects a repeated extension identifier. The unmodified Notes template passes on the installed core. A copy of Notes with only its core range widened passes on the installed core. The 4.7.0 target rejects its navigation format 4 because it reads only 3. No plugin request changes the platform's extensions. In Story 4, both incompatible update attempts leave the deployed release, lock, data and plugin states unchanged. The compatible update passes.
  In Story 5, pause the installer after queueing the plugin on 1.1.0. Select 2.0.0 and resume the installer before activation in one case and after activation in another. Both attempts end in `failed` and name `probe`, the required range and 2.0.0. Enabling the plugin first prevents selection of 2.0.0. With 1.2.0 selected, the queued plugin reaches `enabled` and stays enabled after activation. Verify each selection against `extensions.lock` and each activation against the enabled record. Upgrading from 1.1.0 to either release preserves the original observation and applies no further migrations.
- **SC-006 — Author guidance.** Both checks must pass. Record the graph result in phase 6 and complete this criterion in phase 7.
  - **Phase 6.** Compare the core, installer and extension graphs. The extension graph contains every `probe` action and its resource. The core and installer graphs contain zero copies of them. The extension graph shows declared setting names without values.
  - **Phase 7.** Starting at the documentation index with an empty project and a fresh stand, a developer follows “Writing an extension” to build, check and install the test extension, reproduce one permitted and one denied read, then upgrade it with the original observation intact. The socket entry, diagram, passport and profile agree on the exact permission granted.

## Assumptions

- This step uses the [compatibility check from #73](https://github.com/bystrovmaxim/gnomon/issues/73) and [installer from #82](https://github.com/bystrovmaxim/gnomon/issues/82). It can be verified independently of the remaining stand configuration in #73.
- The administrator trusts the code selected by the approved fingerprint. The fingerprint identifies the package. Import checks and data permissions limit mistakes. Sharing the core process provides no sandbox against malicious code.
- [#127 §§1.2 and 1.8](https://github.com/bystrovmaxim/gnomon/issues/127) narrow the earlier wording in #72. Only setup writes the folder and lock. An operator can copy the prepared deployment into a rebuilt stand.
- Format 3 stays available alongside format 4. The [compatibility rules](../../docs/plugins/concept.md#34-what-breaking-means) classify withdrawing a supported format as a breaking change.
- The name `probe`, its version read and the versions in the examples are test choices. Only one working test extension is needed. Test data supplies additional identities, inventories and contract variants for admission, the additional right on update, socket sharing and checks involving multiple extension requirements. The test socket is confined to the test setup. No general-purpose production sockets are reserved in advance.
- Event delivery and its three sockets belong to #95. Corporate sign-in and licensing belong to [#135](https://github.com/bystrovmaxim/gnomon/issues/135) and [#136](https://github.com/bystrovmaxim/gnomon/issues/136). Audit and file storage are plugins. None of these capabilities is delivered here.
