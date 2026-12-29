# Research · Remove a plugin from one organization

[Issue #94](https://github.com/bystrovmaxim/gnomon/issues/94) · [Approved product decisions](spec.md#clarifications) · [Plan](plan.md)

The observations below describe commit `78ae017d`. The decisions describe the proposed implementation. They are testable in the [verification guide](quickstart.md).

## R1 · What is being removed?

**Decision.** Address the installation by organization and installation UUID. Keep its identity through upgrades and rollbacks. Accept only the current enabled or disabled installation. Reuse `removing` and `removed`. Keep the old row and its administrative history after cleanup. A later installation gets a fresh UUID even when the name, version and package digest all match.

**Evidence.** [The existing lifecycle](../../packages/maxitor/maxitor-core/maxitor/core/datamodel/plugins/organization_plugin_core_entity.py) has both transitions. [Migration 0001](../../packages/maxitor/maxitor-core/maxitor/core/migrations/plugins/0001_plugins.sql) already enforces one non-removed installation per organization and plugin. The name confirms intent. It cannot identify an installation. [Dropping a failed installation](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/drop_failed_install_action.py) also ends in `removed` without erasing any business data.

**Alternative considered.** Reusing Drop would skip the review and erase the distinction between an unsuccessful install and a completed cleanup. A request addressed only by passport could destroy a later installation.

## R2 · What invalidates confirmation?

**Decision.** Extend the [existing change review](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/inspect_plugin_change_action.py) with removal as a distinct operation. Bind the proof to the administrator, session, writable tab, exact installation and reviewed effects. Bind a one-use review ID to the existing process-local tab and verified revision. Repeat admission under the commit guards. Comparing only the current consequences cannot distinguish a replay after a temporary blocker clears. An ordinary edit is included up to the durable transition. A new protection, loss of a delivery right, different installation or changed consequences invalidate the old decision.

**Evidence.** [Disable](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/disable_plugin_action.py) only needs to stop enabled dependents. Removal must enumerate mandatory dependents in `installing`, `enabled`, `disabled` and `removing`. An accepted installation wins the race. A failed installation ceases to block. A removing dependent ceases to block only after verified completion. Neither outcome replays a previous refusal. The [installer](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/deploy_and_install_action.py) rechecks before activation. Check request and retry as well so a concurrent install cannot claim a departing provider.

**Alternative considered.** A timestamp or count of business records in the proof would make confirmation expire on ordinary writes and could miss changes with the same count. A sequence of disable, then remove would produce observable changes even when the second operation failed.

## R3 · Which other plugins matter?

**Decision.** Compare current and proposed availability using the existing resolution actions. Validate mandatory dependencies separately from optional capabilities. Apply [delivery obligations](../094-optional-event-subscriptions/contracts/delivery.md) and [protected references](../095-protected-plugin-references/contracts/lifecycle.md) independently, in both directions. For a separate reference store use its SDK maintenance hold at confirmation and recovery. Keep private inspection read-only. Reconstruct missed subscriber and journal closures from the old installation's history separately from optional revocations. Close an outgoing dependency only at acceptance. Keep independent work and previously saved effects elsewhere.

**Evidence.** The current [pending work check](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/check_pending_events_action.py) inspects losing subscribers. A recipient being removed needs a separate count of its closing positions. [Reference preflight](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/check_reference_change_action.py) already accepts `remove` and checks evidence against participant identity, epoch and operation. It needs evidence scoped to the installation being removed. For example, Tasks linking to Notes must block removal of either. A different link from Calendar to Tasks alone must not prevent removing Notes.

**Alternative considered.** A dependency graph alone misses reservations, unacknowledged releases and deliveries waiting behind a different event. Checking whether every participating plugin is empty would block unrelated work. A user-visible list can hide private objects, so an empty list cannot authorize removal.

## R4 · Which versions have to be checked?

**Decision.** Reconstruct the release history using the stable installation identity, starting with the selected release. Compare that set with every deployed release of the same plugin, including withdrawn releases. Inspect only the selected organization. A positive match outside proven ownership blocks acceptance. Verify identities, layout, grants and keys again before using a release. Retain the immutable deletion scope across recovery. Keep external storage, backups, other installations and shared package artifacts outside it.

**Evidence.** [The copy routine](../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/registry_handover.py) inserts organization rows into a verified destination and compares the sets. Its source may still have rows. The [deployment DDL](../../packages/maxitor/maxitor-core/maxitor/core/plugins/ddl.py) keys ordinary tables by organization and application keys. It does not put an installation ID on every business row. An older copy and a row from a previous installation can look identical. [Reference maintenance](../095-protected-plugin-references/contracts/lifecycle.md) also distinguishes active versions from isolated backups.

**Alternative considered.** Cleaning only the latest schema leaves copies. Deleting everywhere a matching organization ID appears can destroy an unrelated installation. A name prefix cannot prove ownership. If evidence is insufficient, refuse the operation instead of broadening the filter.

## R5 · Who drives deletion?

**Decision.** Run removal inside the existing installer under `InstallerRole`. Keep discovery independent of slow builds. Use a session claim per organization and plugin across short, separately committed batches. Revisit unfinished work on startup and every minute. A crash loses only the uncommitted batch. The remaining records are the source of progress. Record lifecycle facts separately from progress.

**Evidence.** The current [loop](../../packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/loop.py) processes installs, builds and upgrades sequentially. The [installer configuration](../../packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/settings.py) has a configurable poll period. A long build or an operator changing that period must not delay removal discovery. The installer alone owns the version tables. The core already [polls the installed list](../../packages/maxitor/maxitor-core/web/components/PluginsPage.tsx) when an installation is being removed.

**Alternative considered.** Deleting in the request would couple completion to the browser. A transaction lock released at every commit cannot establish one worker across pauses. A progress counter would need a second recovery protocol. Deleting a schema would also destroy Beta's data.

## R6 · How will an administrator use it?

**Decision.** Keep removal in the existing plugin details panel and reuse the approved dialog, cancellation, progress and history patterns. Separate the exact plugin name from its title and passport. Distinguish an unavailable count from a verified zero. Render history keyed by installation. Keep access and recovery controls in their existing screens.

**Evidence.** The [approved prototype](mockup/index.html) covers 22 scenarios in two sizes. The [web contract](../../packages/maxitor/maxitor-core/web/app/plugins.ts) has both lifecycle values and a removed list. It lacks a stable row identity, removal metadata and the removal operation. [WriteAuthCoordinator](../../packages/maxitor/maxitor-core/maxitor/core/presence/write_auth.py) checks the authenticated tab before an organization mutation. It cannot alone guarantee that a review remains valid until acceptance.

**Alternative considered.** A second administration page, an extra destructive shortcut on every card or mirroring confirm input in Follow would duplicate the existing workflow or expose a sensitive control. Use the existing approved error states for changed conditions and unavailable evidence.

## R7 · How should the evidence reach the core?

**Decision.** Use a narrow, local inspection interface in the existing installer. It accepts verified installation identities and returns only typed storage and protection facts. Use the same interface to count remaining rows on demand. The installer cannot accept a removal through this interface. The browser never supplies a schema, SQL text, connection, table, path or inventory. There is no new daemon, business queue or public plugin API. See [inspection and admission](contracts/admission.md).

**Evidence.** [The registry](../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/plugin_registry_storage.py) deploys each release under installer ownership. Its [trusted backend binding](../../packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/reference_backend.py) already knows how to inspect a release using its isolated credentials. The [installer configuration](../../packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/settings.py) expressly confines the privileged connection to that process. The web action needs current evidence before making an irreversible decision, including for a disabled plugin with no running page.

**Alternative considered.** Giving the web application the installer password or SELECT on every business table violates least privilege. A cached count cannot prove an empty installation. A per-plugin public callback would require every author to ship and secure a deletion endpoint. A file path shared with plugin containers would expose private evidence.

## R8 · How to prove completion and report it?

**Decision.** Use one versioned lifecycle transition per start and finish. The transition history is the durable administrative record. Emit typed start, resume and finish facts through the existing AOA event path after their facts are durable. Distinguish a real recovery from a poll of work another installer still owns. Preserve the existing delivery guarantee after event acceptance. The business decision must be recoverable even when the optional events extension is absent.

**Evidence.** [Core event export](../../packages/maxitor/maxitor-core/maxitor/core/plugins/event_graph.py) projects the same writer identity across processes. [The SDK logger](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/maxitor_event_logger.py) forwards facts outside the business transaction. Core and installer can restart independently. A completed installation row and its version intervals survive such a restart.

**Alternative considered.** Relying on receipt of a notification for completion could leave an empty installation permanently unavailable. Claiming exactly-once transport across the business commit and the logger would contradict the existing delivery boundary. Do not add a separate sender queue in this issue.
