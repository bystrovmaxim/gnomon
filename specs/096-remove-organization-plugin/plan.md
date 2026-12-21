# Implementation plan · Remove a plugin from one organization

**Branch** `feature/issue-94-remove-organization-plugin` · **Date** 2026-12-21 · **Baseline** `78ae017d`

**Input** [Specification](spec.md) · [Five clarified decisions](spec.md#clarifications) · [Issue #94](https://github.com/bystrovmaxim/gnomon/issues/94) · Step 15 in [#72](https://github.com/bystrovmaxim/gnomon/issues/72)

## Summary

An administrator reviews what Alpha will lose, types the plugin's exact name and confirms removal. The core rechecks the decision and commits `removing` before any deletion. From that commit, Alpha cannot use this installation. The existing installer clears Alpha's managed records in short transactions and records `removed` only after verifying every copy. Beta can keep using the same release. Reinstallation in Alpha starts a new installation with empty managed business data.

Reuse Settings → Plugins, the existing lifecycle, the marketplace review and the checks for optional plugins, subscriptions and protected references. Keep Disable and Drop unchanged. The procedure applies to any eligible plugin. Notes, Projects, Tasks and Optional observer supply test cases only. Organization deletion, global package removal, erasing external stores or backups, restoring erased content and altering another plugin's results are outside this issue.

## Technical context

| Area | Decision |
| --- | --- |
| Product and target | Maxitor core, existing installer process and core browser application. PostgreSQL host with the established private runtime directory. Desktop and phone. No additional service or plugin deletion endpoint. |
| Runtime | Python 3.12+, uv, pinned AOA `5036ae06`, FastAPI adapter, frozen validated contracts, PostgreSQL 16, asyncpg and the SQLAlchemy schema snapshot. Node 22, Next.js 16, React 19 and TypeScript for Settings. |
| Existing packages | Maxitor 4.27.0 including installer 1.10.0 and core web 1.25.0. SDK 2.4.0, Notes 0.22.0 and events 1.5.0 form the compatibility baseline. Keep the existing event and protected reference protocols. |
| Data | The core holds the versioned installation, verified release identities and lifecycle history. The installer owns the physical release schemas. The events extension owns delivery storage. Every plugin owns its separate stores. No cross-plugin SQL, new data queue or blanket web privilege. |
| Scope | One organization and one stable installation across all verified releases. Four stories, 14 requirements, eight outcomes, 22 approved states at two sizes. No hard-coded consumer list. |
| Performance | Confirmation does no deletion or full progress count. Default 1,000 physical rows from one table per transaction. Configurable pause, initially 50 ms. Release the organization lock between batches. Scan on startup and every minute independently of builds. Measure index access and concurrent work with 2,501 rows and a much larger unrelated tenant. |
| Validation | pytest, offline schema and model parity, populated PostgreSQL upgrades, concurrent real connections, isolated packaged host, Node tests, type checking and local Playwright on the pushed commit. [Verification guide](quickstart.md) defines the evidence and negative controls. |

## Constitution check

**Before research — pass.** The [constitution](../../.specify/memory/constitution.md) and [repository rules](../../AGENTS.md) apply. The clarified specification defines the installation, authority, destructive boundary and independent acceptance outcomes. [Design approval](spec.md#design-approval) covers the four groups on both screen sizes. The decisions below preserve the existing terms and distinguish proposed mechanisms from measured results.

| Rules | Design decision | Required implementation evidence |
| --- | --- | --- |
| I–V, workflow | Follow the agreed product decisions. Use existing terms and test actual storage and recovery. | Four independent stories, eight measured outcomes, one ordered phase per commit, no unapproved new screen. |
| 1–14 | Extend the plugins schema snapshot with the authorized release scope. Use a UUID, described columns, composite installation key, release key, unique membership and NO ACTION constraints. Document deployment order and grants. | Fresh and populated upgrade checks, model parity, custom schema names, no new revisions chain or retroactive change to old SQL. |
| 15–32 and 50–54 | Model the scope link with its own fields. Reuse typed entities, relationships and partial loading. A declared resource owns the connection and transaction. Nested actions receive wrappers. | Explicit query fields, one class per file, offline model checks, no driver row or dictionary leaving a new read method. |
| 33–40 | No new table hierarchy or qualifier is needed. Retain the current lifecycle. | Check the snapshot against the model and existing dictionary rules. |
| 41–49 | Frozen action contracts and named aspects for each decision. Use declared included actions for independent operations. Adapters only translate. | No action-specific free functions, nested helpers, private decision methods, mutable action fields or logic hidden in storage. Exercise the actions through the real adapters. |
| 55–66 | Keep standard session verification, role classes, current tab and organization checks. Use installer identity for private work. Declare resource, context and event dependencies in the graph. | Check wrong organization, revoked authority, late requests, private inspection and absence of sensitive values. Follow code format, role, context and graph checks. |
| 67–71 | Regenerate affected graphs after green phase tests. Respect authorization, review, version and merge checks. | Verify changed package levels, PR ownership, CI and browser results on the submitted commit before merge. |

**Constitution check after task review.** Scope relationships are [confirmed](spec.md#clarifications). The installer run owns transaction boundaries through its resource. Included actions only use wrappers. The installer context supplies both batch settings. Each new event has its own file. The [model](data-model.md), [administration contract](contracts/administration.md), [admission contract](contracts/admission.md) and [cleanup contract](contracts/cleanup.md) keep authorization in core actions and physical deletion in installer-owned storage. The new private inspection is read-only. The accepted scope contains technical identities and digests only. Remaining data determines progress. No exception to the constitution, edit to AOA or change of approved design is required. Runtime results are pending implementation.

## Design decisions

1. **Identify the exact installation.** A passport and an organization alone can match a later reinstall. Bind review, confirmation, worker and completion to the installation ID. Verify all releases used by it against actual deployments before accepting. A conflict over one older copy prevents the entire operation. Retain the accepted scope so later retries cannot silently expand it.
2. **Recheck consequences at the commit.** Include mandatory dependents that are installing, enabled, disabled or removing. Account separately for optional features, both sides of protected links and outstanding event rights. A note saved during review is included without forcing another confirmation unless it changes a reviewed consequence. A failed review schedules no future work. Consume the tab-bound review once when the name matches. Acquire affected remote reference holds through the SDK maintenance path only at confirmation.
3. **Keep the decision short and durable.** Use a private local installer inspection to verify physical evidence without handing business-table access to the core. Serialize guarded inspection and confirmation with lifecycle changes. Commit the scope, cutoff and affected authorizations together. Carry the original installation, release and period through the gateway and delivery credentials to the SDK. Check them after obtaining the write lock. Reject stale access even from an already open tab or an earlier request.
4. **Recover from the data.** The installer run holds one session claim for the organization and plugin across short batches. It commits or rolls back each batch and the final check separately as [specified for the worker](contracts/cleanup.md#discovery-and-ownership). On interruption it verifies the same scope again. Reconcile missed closures against historical recipient periods and grants on restart. Unknown progress stays unknown. Only a separate, guarded check of every table permits completion. Keep the history of the request, actual resumption and completion separate from business contents.

[Research and alternatives](research.md) records the current code paths and the reasons for these choices.

## Project structure

### Design artifacts

| Path under `specs/096-remove-organization-plugin/` | Purpose |
| --- | --- |
| [spec.md](spec.md), [checklist](checklists/requirements.md), [mockup](mockup/index.html) | Approved input, requirements and interactive desktop and phone examples. |
| [plan.md](plan.md), [research.md](research.md) | Delivery order, technical constraints, alternatives and code evidence. |
| [data-model.md](data-model.md) | Identity, release membership, relationships, grants, audit history and migration checks. |
| [contracts/administration.md](contracts/administration.md) | Existing preview and list, new removal request, approved interaction and errors. |
| [contracts/admission.md](contracts/admission.md) | Scoped inspection, protected links, pending deliveries, atomic acceptance and stale requests. |
| [contracts/cleanup.md](contracts/cleanup.md) | Table order, batch and claim boundaries, recovery, counts and lifecycle facts. |
| [quickstart.md](quickstart.md) | Focused tests, packaged exercise, interruption matrix and browser journey. |

### Source code

| Existing location | Planned work |
| --- | --- |
| [Core](../../packages/maxitor/maxitor-core/maxitor/core/) | Register preview and removal through the writable tab coordinator in `server.py`. Extend existing `plugins/actions`, `plugins/storage`, model, event declarations and runtime bindings. Keep the installer-only actions in the same plugins domain. |
| [Schema](../../packages/maxitor/maxitor-core/schema/) and [deployment SQL](../../packages/maxitor/maxitor-core/maxitor/core/migrations/plugins/) | Define the release scope, installer grants and scoped identity read. Extend the ordered build, generate deployment SQL and test parity. |
| [Installer](../../packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/) | Integrate read-only inspection, settings and independent scheduling with `process.py`, `loop.py`, `settings.py` and the existing maintenance binding. |
| [SDK](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/) and [template](../../packages/maxitor-plugin-template/) | Support guarded inspection and fresh write admission at the existing storage boundary. Exercise them through Notes. Keep the plugin manifest and author-facing deletion workflow unchanged. |
| [Core web](../../packages/maxitor/maxitor-core/web/) | Server actions in `app/plugins.ts`, the existing `components/PluginsPage.tsx` details, confirmations, polling and history. Read installed Next.js guidance before editing. Include state tests and the local browser journey. |
| [Core tests](../../packages/maxitor/maxitor-core/tests/), [installer tests](../../packages/maxitor/tools/plugin-installer/tests/) and [packaged host](../../packages/maxitor/maxitor-core/tests/events_host/) | Exercise real roles, concurrency, migration, negative cases, all recovery points, two organizations, two releases and optional integrations. Reuse private test packages. |

## Implementation sequence

Follow the six checkboxes in #94. These are implementation phases, separate from the research and design stages of this plan. Keep each phase independently verifiable. Do not expose the new command on a live installation before its worker is available.

| Phase | Deliverable | Exit evidence |
| --- | --- | --- |
| 1 · Review and accept | Installation identity and scope snapshot, private preflight, exact name, permission and consequence review, blockers, event periods, access cutoff and atomic `removing`. | FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008 and ownership in FR-009. Stories 1–2. SC-002 and SC-003. Verify the cutoff in SC-001 before any worker runs. |
| 2 · Bounded cleanup | Verified order, indexed one-table batch, cross-release counts, all managed SDK rows and independent transactions. | FR-009 and counts in FR-011. Story 3. SC-001 and SC-004 with overlapping keys and an unrelated organization. |
| 3 · Installer and recovery | Startup and minute scans, exclusive session claim, pauses, takeover history, typed events, verified finish and fresh identity. | FR-008, FR-010, FR-011 and FR-012. Stories 3–4. SC-004, SC-005 and SC-006. |
| 4 · Settings | Approved desktop and phone details, blocked reasons, confirmation, progress, history and marketplace return. | FR-001, FR-002, FR-011 and FR-013. Prepare SC-007 for both sizes, including keyboard, Follow and changed access. |
| 5 · Packaged proof | Install Notes in Alpha and Beta. Exercise earlier copies, optional consumers, pending deliveries, recovery, external data and fresh installation. Capture the repeatable example for the [template](../../packages/maxitor-plugin-template/README.md). | Integrated SC-001 through SC-006. Prepare the real browser flow and the documentation example for SC-007 and SC-008. |
| 6 · Release and guidance | Complete the checks, administrator, operator and author documentation, versions and changelogs. | FR-014 and SC-008. Record SC-007 on the pushed commit with CI. No release with unresolved failures. |

## Release boundaries

- Run the phase's targeted checks and negative controls. Where the model, roles, actions or resources change, run `./update-graphs.sh` after green tests as the last generation step. Include the affected generated graphs in the same phase. One authorized commit per phase with its issue checkbox updated afterward.
- Raise all changed levels under their `version.toml` rules, including Maxitor, plugin-installer, core web, SDK, template and any independently changed fixtures or extension. Keep package metadata, dependency floors, package locks, `uv.lock` and example release pins consistent. Do not change the AOA pin.
- Bring closing findings to zero, then complete the documentation and write each affected package's changelog last. Cover the [storage guide](../../docs/plugins/versioned-storage.md), [plugin concept](../../docs/plugins/concept.md), [core API](../../docs/plugins/core-api.md), [core README](../../packages/maxitor/maxitor-core/README.md), [installer guide](../../packages/maxitor/tools/plugin-installer/README.md), Notes template and [chapter 13](../../docs/plugins/tutorial/13-tests.md). Add the removal section of chapter 15, “In an organization”, and link it from the [tutorial index](../../docs/plugins/tutorial/index.md). Leave installation and access material for [#73](https://github.com/bystrovmaxim/gnomon/issues/73).
- Submit the whole change only when authorized. CI owns the closing run. Run the [standard local browser checks](../../scripts/check_before_pr.sh) alongside CI on the pushed commit. Run the [core removal journey](quickstart.md#browser-exercise--sc-007) once on the same commit using the separate local stand, as specified by [the check runner](../../scripts/check_run.py). Keep fixes and checks tied to the commit under review. No production deployment is part of #94.
