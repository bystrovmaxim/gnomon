# Core extensions — design decisions

[Specification](spec.md) · [Plan](plan.md) · Baseline `b2d0bdc7`, 2026-12-14

The recorded decisions in the specification constrain this design. The choices below describe how to meet them. All examples and proposed commands target the implementation of [#127](https://github.com/bystrovmaxim/gnomon/issues/127).

## 1. How can an author check a core that is not running?

**Decision.** Use [one target selection rule](contracts/files.md#target-core-for-author-checks) for plugin and extension checks. Read the installed build when its version matches, or inspect the local Maxitor wheel the author supplies. An explicit wheel takes precedence. Read the core passport and version from the same build. The extension check also requires its versioned socket catalog. The plugin check works with older core passports alone.

**Rationale.** [The plugin checker](../../packages/maxitor/maxitor-web/maxitor/web/plugin_check.py) substitutes a version into the local core passport. For example, Maxitor 4.7.0 reads navigation format 3. Substituting `4.7.0` into a passport that reads 3 and 4 incorrectly accepts a plugin using 4 when its version range includes 4.7.0. Keep socket contracts distinct from the public core passport. Verify that the catalog and the actual registered contracts agree in both directions. A published build for #127 has no production sockets. A stand-only build supplies the test contract and its matching implementation.

**Alternatives.** Loading an extension to learn its requests would execute the package under review. Downloading a runtime catalog from an arbitrary site would couple a local author check to the network. A static catalog and wheel inspection avoid both.

## 2. What does the fingerprint establish?

**Decision.** Validate the exact wheel the administrator selected. Compare its metadata and embedded passport with the selected release, check archive paths and inspect imports without execution. On startup also compare the loose passport and the installed distribution against that wheel. Pin the selected generation once per process. Keep the administrator's approvals in the generated lock, separately from the requests in the passport.

**Rationale.** Hashing a saved wheel alone says nothing about a different package found on the import path. For the extension's importable payload, compare installed file bytes to the archive, reject shadowing and reject undeclared code in its package directory. Treat installation metadata separately from executable payloads. Resolve the entry point only inside the selected environment. A private import, changed passport, extra executable module or a mismatch in the installed payload must fail before extension registration.

**Alternatives.** Trusting the package name and version misses substitutions. A static source check can diagnose unsupported imports. It cannot confine arbitrary code in the core process. Only trusted packages and dependencies belong here.

## 3. How can setup fail without damaging the running core?

**Decision.** Assemble a complete release in a new directory at its permanent absolute path. It contains a fresh core environment and a sibling deployment folder. Use the [local release manifest](contracts/files.md#core-release-manifest) pinned in the profile. Check the manifest digest before reading its records. Verify the exact core and dependency wheels and use that core for both socket review and installation. Install all selected extension wheels together, verify resolution and run [pip check](https://pip.pypa.io/en/stable/cli/pip_check/) inside that environment. Do this before publishing anything. Switch one directory link only after the other work has succeeded.

**Rationale.** The ordinary core and the stand with `probe-read` can share a version number. Selecting the verified wheel by digest makes that distinction reproducible on a second server. [Python's environment documentation](https://docs.python.org/3.12/library/venv.html#how-venvs-work) explains why moving a built environment can break its executables. The selected link and its temporary replacement share a parent filesystem so a successful [POSIX replacement](https://docs.python.org/3.12/library/os.html#os.replace) selects one complete release. The running process keeps its original resolved path, including for lazy imports. A restart follows the link again. Use the same target path in a rebuilt image or build its environment at the new path during preparation.

**Alternatives.** In-place package upgrades can leave a changed dependency behind after an unsuccessful check. Replacing only the lock can mix files from two releases. One pointer covers the environment, settings and approved wheels together. Image builds may prepare package layers ahead of time. Installation-specific credentials and database preparation stay at deployment time.

## 4. Which operation commits a deployment?

**Decision.** Setup publishes files. Successful core startup enables extensions. The two operations have different failure boundaries. Setup creates the role, private schema and empty migration ledger for each new extension in one transaction before switching the link. Save the protected preparation record and candidate settings durably before committing that transaction. On retry, the installer verifies the existing ledger, ownership and grants. The core account proves the saved login before setup reuses a provisioned role. Existing passwords and data stay untouched. See the [publication and recovery protocol](contracts/deployment.md).

**Rationale.** The [bootstrap grants](../../packages/maxitor/maxitor-core/maxitor/core/bootstrap.sql) already let the installer create roles and schemas. The core has neither privilege. A filesystem rename and a database commit have no shared rollback. A provisioned role, schema and ledger can survive an interruption before selection. A migration can also commit before the first successful binding. Absence from the enabled registry cannot establish that a schema is new. Creating the ledger only alongside a new schema prevents automatic replay after loss of the table. The recovery test interrupts setup after provisioning commits and before selection, then retries without operator cleanup.

**Settings ownership.** Setup uses a [separate operation under the core OS account](contracts/deployment.md#private-settings-operation) to create the private file, preserve an existing login and apply the new settings. For a new role it supplies the installer with a [SCRAM verifier](../../packages/maxitor/maxitor-core/maxitor/core/plugins/scram.py). Group read access would expose earlier passwords. Rotating one during preparation would prevent the previous generation from reconnecting after a failed update.

**Alternatives.** Publishing first could point a restart at a missing role. Granting the serving core permission to repair roles would defeat the installer boundary. Reversing an applied migration conflicts with forward-only data handling.

## 5. What stops a plugin racing an update?

**Decision.** Use one installation-wide PostgreSQL advisory lock for decisions that change compatibility. Setup and startup take the exclusive form on a dedicated connection. Admission writers take the shared transaction form before their existing row, version and organization locks. Use only `enabled` and `disabled` as installed states. An `installing` row queues work and reserves no extension version. After setup and before activation, a new dependency must fit both the active inventory and the published candidate. Check again before migrations and [before the installer provisions or enables the queued version](contracts/deployment.md#queued-installation-and-final-enablement).

**Rationale.** [RequestInstallAction](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/request_install_action.py) checks dependencies before its write transaction. [DeployAndInstallAction](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/deploy_and_install_action.py) enables later. A check at request time can become stale while a frontend builds. Treating a queued request as installed would let a stalled build delay platform updates for every organization. [PostgreSQL advisory locks](https://www.postgresql.org/docs/16/explicit-locking.html#ADVISORY-LOCKS) let the deployment guard span multiple commits and keep a plugin writer's guard scoped to its transaction. Use one shared publication location for writers. Re-read its non-secret lock under the guard. No shared writable mount is required for normal serving.

**Alternatives.** An organization-only lock misses other tenants. Holding a database transaction while resolving packages or building a frontend would block unrelated progress. Prepare expensive work outside the guard and repeat the decisive reads inside it.

## 6. How do dependency kinds stay separate?

**Decision.** Parse formats 3 and 4 through one SDK dispatcher. Keep plugin dependencies and extension requirements in separate collections. Add extension inventory to `compat.decide` and `decide_change` with an empty default. Extract the range and extension-edge check so setup, the installer and the author check use the same decision without synthesizing unrelated plugin edges.

**Rationale.** [SDK checks](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/checks.py) and [marketplace inspection](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/check_version_action.py) both select format 3 today. [The SDK](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/compat.py) assumes every dependency has `id`. The [plugin store](../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/plugins_storage.py) uses ordinary dependencies for routes, token exchange and lifecycle decisions. An extension requirement grants none of these. Store it against the plugin version even on an installation where the extension is absent.

**Alternatives.** Inventing a plugin source for an extension could accidentally authorize cross-plugin calls. Rejecting a marketplace release forever on account of today's inventory would require republishing a valid wheel after the administrator added the missing capability.

## 7. Where do internal calls and graphs meet?

**Decision.** Export only typed contracts through `maxitor.core.extension_api`. The core binds rights to an approved extension identity, calls internal actions with an internal role and passes only typed results across the socket. Build the extension execution machine after imports. Keep the web adapter's registered route set and coordinator independent. Generate each persisted graph in a fresh process.

**Rationale.** [The installer loop](../../packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/loop.py) already creates its own AOA context. A nested call inherits its caller's context. The extension needs a new internal root, with declared reads reached through `box.run`. [The server](../../packages/maxitor/maxitor-core/maxitor/core/server.py) constructs the adapter before its lifespan. [The existing exporter](../../packages/maxitor/maxitor-web/maxitor/web/build_graph.py) covers both the viewer and the core. Loading the probe there would pollute graph history.

**Alternatives.** A public route for an internal read or a role added to the user token registry would expose the wrong authority. A global extension registry would hide dependencies from the action graph. Use explicit per-application bindings and declared resources.

## 8. What is shipped now?

**Decision.** Give `probe` its own versioned test distribution and graph. Keep the main host and tutorial limited to the private version read. Only the [update approval case](contracts/sockets.md#update-approval-test) adds a separate `sdk` read to the same socket in an isolated build. Additional eligibility and capacity cases are input data for the same checker. Publish neither a default profile nor a switch that turns a production core into this host.

**Rationale.** The first real consumer, [event delivery](https://github.com/bystrovmaxim/gnomon/issues/95), owns its three sockets. The probe lets an author verify identity, permission, isolation, migration and recovery independently. Keeping both operations available throughout the isolated update makes the failed check specific to the missing profile approval. A request for an unsupported right would fail even with approval. The worker lifecycle belongs in the socket author's guide here. Its first running service belongs to #95.

**Alternatives.** Implementing event delivery to validate the infrastructure would reverse the issue dependency. A general socket catalog populated in anticipation of other features would grant capabilities without a named consumer.
