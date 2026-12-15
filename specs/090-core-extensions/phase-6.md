# Phase 6 stand results

[Procedure](quickstart.md) · [Tasks T075–T090](tasks.md#phase-6--demonstrate-the-five-stories-on-one-test-host) · [Acceptance criteria](spec.md#measurable-outcomes)

Run on 2026-12-15 with Python 3.12, PostgreSQL 16, Maxitor 4.22.0 and SDK 1.11.0.
The driver built three local core bundles and pinned 61 dependencies per target from the workspace lock and local wheels.
All three cores have the same version. Only the two test builds admit `probe`.
The approval build alone implements the second read.
The stand exercises the real core, PostgreSQL roles, HTTP requests, installation and deployment actions.
For plugin admission it supplies a successful frontend build record. It does not run a browser or build a frontend image.

## Graphs before publication

The [ownership test](../../packages/maxitor/maxitor-core/tests/test_extension_graphs.py) exported each graph in a fresh interpreter before updating the stored graphs.

| Export | Observed ownership |
| --- | --- |
| Core | `CoreExtensionRole`, `ReportExtensionRefusalAction`, `ExtensionMigrationsStorage` and the shared `ExtensionStorage`. No probe action or storage. |
| Installer | `InstallerRole`, `SetupAction`, `SetupController` and the shared `ExtensionStorage`. No probe action or storage. |
| Probe | One `RecordObservationAction`, one `ObservationStorage`, the observation entity and the built-in guest and common roles. No core implementation. |

The probe declares `env.MAXITOR_PROBE_LABEL` and `env.MAXITOR_PROBE_KEY`. Neither supplied value appeared in any graph.
Changing just one exported key failed the ownership test alone.
This supplies the graph evidence for SC-006. The independent author walkthrough remains open for phase 7.

## Installation and startup

The [main sequence](quickstart.md#prepare-start-restart-and-rebuild) used `prepare`, `run -- maxitor setup --profile`, `start`, `observe`, `restart` and `rebuild`.
The first visit succeeded with no extension. Author review of the installed test build reported only `probe-read.version`.
Setup created the `ext_probe` login and schema with an empty ledger and no observation table.
The core account owned the private file with mode `0600`. The installer could not open it.

| Operation | Probe | Observations | Committed migrations |
| --- | --- | ---: | ---: |
| Start | 1.0.0 | 1 | 1 |
| Restart without the bundle | 1.0.0 | 2 | 1 |
| Replace the application container without the bundle | 1.0.0 | 3 | 1 |
| Start the approved update | 1.1.0 | 4 | 2 |
| Restart | 1.1.0 | 5 | 2 |

The public passport returned `version` equal to `4.22.0` and `sdk` equal to `1`. The main socket returned only the version.
The first UUID remained `26b81b53-8d2b-4d0f-a8d9-a7970c15b54d`. The first three labels stayed null. The last two were `updated`.
The profile and the lock agreed on the manifest digest `2459d4b3b469167a285be7efbabb38bc3c375860d6bab61a2922e0d2c52868e3` and core wheel digest `0965e4e2aed98d8038a409431047b37fd68b270648b0f7c0fa220dd05e1021ac`.
No prompt, package write, installer credential in the server environment or serving-time role change was observed.
The offline comparison failed only on `observations.label` when the snapshot alone required a value. Restoring the nullable definition passed.

## Access and refusals

- `cases --group approvals` refused the missing initial right. With that right the 1.0 connection could read the version. The separate 1.1 wheel passed author review. Setup returned `permission_denied: probe requires probe-read.sdk, missing from profile`. The selected generation, prior observation, lock and server were unchanged. Granting only the missing right selected the same wheel. The old connection still received a denial on shutdown. After restart the version and SDK results matched the public passport.
- `cases --group refusals` rejected missing and mismatched targets, a private import, the ordinary core's missing socket and an unlisted caller. Setup rejected both ways of omitting an identity, incorrect hashes and missing or inline secrets. Eighteen rejected starts stayed unready, including the two missing-ledger starts. A failed first binding retained the committed first migration without activating the extension.
- With and without an enabled record, repeat setup and startup identified the missing `ext_probe.extension_migrations`. All four cases preserved the lock and database with no replay or replacement ledger. Qualified reads of the platform, plugin registry, plugin data and another private schema failed under the probe login.
- Setup review and startup preflight each saw both claimant orders at capacities one and two. All four capacity-one decisions named both eligible claimants. All four capacity-two decisions kept the version right on `probe` alone. The peer's read and a stale handle were denied. The [two T017 token checks](../../packages/maxitor/maxitor-core/tests/test_extension_authority.py) already verified that the account and service retain only their ordinary roles.

## Interruptions and recovery

`cases --group interruption` exercised setup and startup on disposable installations. The preparation failures below left the working release usable through a restart.

| Fault or race | Observed result |
| --- | --- |
| Failure just after creating the ledger | PostgreSQL rolled back the role, schema and ledger together. A retry created all three. |
| Process exit after provisioning, before publication | A missing or invalid protected record blocked reuse. With the original record, setup reused the login, password, schema and empty ledger. |
| Process exit immediately after publication | The selected release started without repeating setup. |
| Changed manifest, substituted ordinary wheel, damaged or missing dependency, omitted transitive pin | Setup identified each mismatch. It named `aiohappyeyeballs` for the dependency failures, including the missing pin required by `aiohttp`. |
| Conflicting requirements or failed payload write | Setup reported the failed dependency resolution or write. The previous selection, lock and data stayed intact. |
| Denied settings operation or interrupted reply | Both attempts failed before selection. Retrying applied the new label and secret while keeping the same database password. The installer could read neither settings file. |
| Concurrent setups and starts | One setup published and the stale candidate failed. Both starts became ready with one activation, two observations and one ledger entry per migration. |

In the recovery fixture, startup refused a failed `0002_label.sql` migration. A retry committed it once.
The next two refusals reported `requested 1.0.0 below release floor 1.1.0` and `missing enabled extensions: probe`.
Each stopped before readiness. Restoring 1.1.0 recovered the original observation `a27d634b-8625-4d59-88ca-40ea3ecd63f9` with version `4.22.0` and both ledger entries without editing the data.

## Compatibility

`cases --group compatibility` used the actual marketplace wheel check, signed tab-bound HTTP requests in two organizations and the installer worker. The minimal dependent has no database declaration. The mixed plugin includes a table and also needs Notes.

| Available probe | Author | Install request | Final state |
| --- | --- | --- | --- |
| Absent | `extension_missing` | HTTP 409 | No row |
| 1.0.0 | Accepted | HTTP 200 | Enabled |
| 1.1.0 | Accepted | HTTP 200 | Enabled |
| 2.0.0 | `extension_range` | HTTP 409 | No row |

Notes installed without an extension. With 1.1 active, the mixed plugin reported a missing dependency until Notes was enabled.
Duplicate requirements and an extension source failed review.
The widened Notes copy passed against the installed build. Core 4.7.0 refused navigation format 4. Core 4.21.1 refused plugin passport format 4 even with a compatible probe.
Omitting the required wheel exited 2 and supplying the wrong one exited 1. Both left the deployment unchanged.

The T057, T058 and T060 results from phase 5 agreed across SDK, CLI and installer.
The pair 1.1.0 and 2.1.0 passed. Omitting the second release returned `extension_missing` for `probe_aux >=2.0,<3`.
Changing the first to 2.0.0 returned `extension_range` for `probe >=1.0,<2`. No auxiliary extension was deployed.

The second organization's installed plugin blocked 2.0 when enabled and again when disabled.
When setup selected 2.0 first, a queued install failed both before and after activation, naming the selected or active version respectively.
No settings, role or schema were created for either failure. New requests and retries returned HTTP 409 without changing the rows.
The queued install succeeded with 1.2 selected and stayed enabled after activation. The initial observation and both ledger entries survived.
No organization request changed the active inventory or selected lock.
