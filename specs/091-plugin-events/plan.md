# Implementation plan for Maxitor plugin events

**Branch** `feature/issue-95-plugin-events` · **Date** 2026-12-15 · **Baseline** `a8c282dd`

[Issue #95](https://github.com/bystrovmaxim/gnomon/issues/95) · [Clarified specification](spec.md) · [Requirements review](checklists/requirements.md) · Step 13 of [Maxitor plugins](https://github.com/bystrovmaxim/gnomon/issues/72)

## Summary

An administrator grants Event Log access to the organization's core and all enabled plugins, including future writers. With both plugins enabled before the grant, accept an invitation, add “Payments” in Notes, rename it to “Billing” and close a task in the example plugin. The standard Now scale counts four additions. Selecting the second save time shows two entries. A retry adds nothing. A separate test adds a plugin after approval and checks the core event and the plugin's own events. Notes counts the acceptance exactly once through a separate ordinary subscription.

Ship `events` as an optional core extension installed by the platform administrator. The shared SDK submits the fact to the core API and waits briefly for a PostgreSQL receipt. Only the extension accesses its queue in `ext_events`. The core authenticates the writer and finds potential subscribers for the organization. It reports journal approval separately. The `events` extension checks the filters and timing, copies each plugin's validated fields into the approved journal envelope and queues one copy per eligible subscriber. A separate worker pushes each organization's queue in order. Each subscriber owns the transaction that makes a repeated delivery harmless.

## Technical Context

| Area | Planning baseline |
| --- | --- |
| Runtime | Python 3.12+, uv workspace, Maxitor 4.23.0, SDK 2.1.0, Notes 0.21.0, Event Log 1.3.0, events 1.4.0, AOA at `5036ae06`. Reuse the pinned action machine, FastAPI adapter, Pydantic, HTTPX, asyncpg and SQLAlchemy Core snapshots. |
| Frontend | Node 22+, TypeScript, Next.js 16, React 19, existing `@maxitor/panel` and tokens. One new read-only plugin page with standard `PanelPage.history`, activity bars and row details. Keep the Now renderer, gateway history protocol and panel library unchanged. Extend the installation preview and Plugins diagnostics. |
| Platform | Linux backend containers, PostgreSQL 16 with a separate role, schema and pool for `events`, independently supervised core web, installer, plugin runner, plugin backends and `maxitor-core worker events`. No external broker. |
| Contracts | Graph export, versioned passports, typed receivers, three production sockets and purpose-specific credentials. Require [core passport format 2](contracts/declarations.md#core-passport) across SDK, CLI, API, setup and activation. Maxitor 4.23.0 uses SDK 2.1.0. Apply the [plugin SDK matrix](contracts/declarations.md#plugin-sdk-compatibility) to formats 3–5. Keep SDK 1.x plugins in their own environments. |
| Scale | One queue per subscriber identity and organization. Per-writer limits, daily delivery partitions, permanent acceptance identities and a shared retention setting. Publish measured sustained throughput and recording overhead for a stated workload. |
| Timing | Bound the logger's wait for the core to one second. The SDK retries pending requests in memory. Use a separate installer deadline for [outgoing confirmations](contracts/delivery.md#upgrading-a-writer). Receiver deadline 30 seconds. Retry delay capped at one hour. At Now, show a saved result within five seconds. Measure time from writing to receipt independently. |
| Verification | Offline schema and contract checks, pytest, isolated installation and upgrade, Chromium on a pushed commit, failure exercises and load measurements. Five stories, 25 acceptance scenarios, 22 requirements, seven outcomes, 18 failure cases. |

## Constitution Check

[Constitution 1.11.0](../../.specify/memory/constitution.md) · [House rules](../../AGENTS.md)

**Before research — pass.** The five decisions in the specification govern behavior. The planning update expands the original phase 7 example to the organization journal and native history. Keep both Notes events as acceptance examples. Keep AOA fixed, separate owners and isolate all destructive tests. Resolve contract export, safe recording, queue ownership, role separation, handover and historical display in [research](research.md) before scheduling implementation.

**After design — pass.** The checks below are required evidence for implementation. This assessment covers the design only. No waiver or amendment is requested.

| Rules | Design and verification |
| --- | --- |
| I–V, 23 | The [data model](data-model.md) names identity, cardinality, intervals and ownership. Use the five clarified decisions in tests. The throughput figure comes from a measured comparison. |
| 1–14, 32 | Current, domain-organized snapshots, one definition per repeated structure, explicit comments, nullability, service fields, assigned ids and non-cascading links. Maintain each domain README in the same change. Generate and inspect offline SQL. Compare models with snapshots and test fresh installation and upgrade in isolated environments. Protect existing data with a backup before destructive changes. |
| 15–40, 50–54 | Separate snapshots, domain entities and physical resources. Apply dictionaries, lifecycle and association conventions. Resources return declared entities through named reads, list columns and own transactions. A nested resource receives a wrapper. Match new classes to files. No cross-owner writes from the delivery login. |
| 41–49, 59, 62–66 | Use immutable declared inputs and results, action aspects for business decisions, typed dependencies and context, transport adapters and explicit route connections. Keep instance lifetime in resources and configuration in declared providers. No global writer registry. |
| 55–58, 61 | Separate account, ordinary service, writer, delivery and internal authority. Keep delivery credentials recipient-bound and short-lived. Verify role exchange, foreign organization denial and no private route. Verify secret redaction in the UI, logs, exceptions, graph and alarm paths. |
| 60, 67 | Deterministic service-local discovery in fresh processes. Preserve existing graphs and readers for earlier graph versions. Include new exporters in `graph-builder.toml`. After green phase checks, only `./update-graphs.sh` writes tracked graphs for that phase. |
| Workflow, 68–71 | One numbered implementation phase per authorized commit, corresponding issue evidence, separate closing checks, documentation then changelog. CI owns the closing run. Browser checks start on the pushed commit alongside CI. No release actions in this planning step. |

## Project Structure

### Documentation for this feature

- [Specification](spec.md) and [quality checklist](checklists/requirements.md)
- [Research and alternatives](research.md)
- [Data model, cleanup and handover](data-model.md)
- [Package, graph and passport contracts](contracts/declarations.md)
- [Sockets and credentials](contracts/authority.md)
- [Writer and receiver protocol](contracts/delivery.md)
- [Organization journal and native history](contracts/organization-journal.md)
- [Operations and screens](contracts/operations.md)
- [Validation guide](quickstart.md)
- [Draft guide for administrators and plugin authors](events-guide.md)

The [implementation checklist](tasks.md) follows the ten issue phases. The tasks describe planned work.

### Source code at repository root

```text
packages/
  open-gnomon-protocol/graph/                 additive graph schema
  maxitor-plugin-sdk/src/maxitor_plugin_sdk/ contracts, compat, factory, journal, receipts
  maxitor-extension-events/                    new trusted extension distribution
    src/maxitor_events/                        passport, actions, domain, storage, migrations
    schema/                                    canonical snapshots and domain passports
  maxitor-plugin-template/                     existing Notes distribution
    src/maxitor_notes/                         outgoing declarations and core receiver
    web/                                       existing UI stays usable
  maxitor-plugin-event-log/                    new plugin distribution
    src/maxitor_event_log/                     passport, storage, receivers and read actions
    web/                                       one page with the standard panel
  maxitor/
    maxitor-core/
      schema/                                  platform and plugins snapshots
      maxitor/core/                            web, settings, plugins, migrations, sockets
      tests/events_host/                       proposed isolated stand driver and fixtures
      web/                                     Plugins status, approval and operator views
    maxitor-web/maxitor/web/                   CLI checks and combined graph export
    tools/graph-builder/                       version reader and bundled schema
    tools/plugin-installer/                    deployment, credentials and compatibility
    tools/plugin-runner/                       process lifecycle and writer identity
    core/graph_map/                            subscription display and traversal
    core/graph_compare/                        event and subscription differences
docs/                                          extension guide and author tutorial
```

**Distribution boundary.** Keep Notes, Event Log and the extension as three separately built wheels with their own package versions, entry points, tests and changelogs. Only Notes and Event Log have web packages. The core and SDK depend on neither example. Register Event Log as a workspace development package like Notes and build the extension independently like the existing probe. Keep the extension out of the default core environment. Register its source for checks and graph export only. Update lockfiles, packaging checks, the stand wheel inventory, `scripts/check_run.py` and graph configuration in the phases that require them.

## Delivery sequence and evidence

Follow [the ten issue phases](https://github.com/bystrovmaxim/gnomon/issues/95). A phase includes its own checks, negative case, graph changes and version impact. For each new check introduce the defect it is supposed to catch, confirm that only the intended phase check fails and restore the correct behavior. Keep a record. No repeated full suites between phases.

| Phase | Requirements | Deliverable and proof |
| --- | --- | --- |
| 1. Public contract | FR-002, FR-019 | Separate typed journal coverage from public offers. Add the graph version, export evidence and contract comparison. Confirm removed fields, changed types and lost channel/level combinations break compatibility. Additive and older graphs still validate. SC-001. |
| 2. Declarations | FR-001–005, FR-019 | Register the reserved journal mode and reviewed release. Use one format 2 core passport decision for installed builds and wheels. Reject format 1 before provisioning. Check both plugin SDK majors, plugin formats 3–5, graph evidence, version histories, conflicting receivers and wildcard growth. SC-001. |
| 3. Writing | FR-006–008 | Supply the shared SDK logger and authenticated core intake. Make the separately packaged extension commit verified submissions to PostgreSQL. Test writer restarts, concurrency, failed commits, missing confirmations, context selection, declared reversals, bounded memory and operation without the extension. SC-002 and SC-003. |
| 4. Intake | FR-009–012 | Extend the phase 3 package with routing storage, the remaining grants and sockets and managed service identities. Discover candidates through [`enabled-plugins`](contracts/authority.md#core-reads) and match their versioned declarations in `events`. Authorize one sanitized journal copy per eligible grant independently. Test terminal and temporary refusals, exact enablement boundaries, concurrent fan-out, duplicate ids and no-recipient events. SC-002 to SC-004. |
| 5. Delivery | FR-008–009, FR-012–016 | Add worker supervision, recipient credential, receipts, handover checks, skip action and retention. Before a writer switch confirm its outgoing records while intake stays available. Defer on timeout. Check incoming compatibility again under exclusive access. Exercise two workers, storage-free receipts, lost replies, revocation and reapproval. SC-002 to SC-004. |
| 6. Administration | FR-005, FR-015, FR-017, FR-019–020 | Require separate journal consent and show coverage. On withdrawal deny access at commit and [invalidate open views](contracts/organization-journal.md#revoking-access-in-open-tabs) through the existing presence mechanism. Show installation access and graph, operator and organization views, alarms and a confirmed single skip. Prove a second organization and a following tab cannot intervene. SC-001, SC-004 and SC-005. |
| 7. Examples | FR-018–020 | Have the installer generate the [history index](data-model.md#plugin-results) for every new plugin version table. Notes counts core acceptances and offers both item events. Check installation without Notes. With Notes and the task source enabled before the grant, verify four facts through native bars, row details, a saved link, tab-bound writes, retries and access loss. Separately check a new plugin joining an active journal. Prove direct subscriptions separately with the observer fixture. SC-005 and counter portion of SC-007. |
| 8. Resilience | FR-008–017, FR-019–021 | Check every writer, missing coverage, current grant and organization isolation. Exercise [all 18 failures](quickstart.md#failure-exercises) with real isolated processes and recoveries. Validate fresh and upgraded storage, authorization, cleanup and the five clarification cases. SC-002 to SC-005 and installation portion of SC-007. |
| 9. Capacity | FR-017, FR-020–021 | Measure history reads and counts under load. Measure the same workload with and without delivery. Record accepted and delivered rates, local wait, end-to-end delay, backlog, permanent id growth and recovery. Tune declared alarm levels from evidence. SC-006. |
| 10. Documentation and release | FR-021–022 | Publish the tested extension guide, journal approval and history walkthrough and reference pages below. Repeat the walkthrough as a fresh reader using the documentation index. Complete SC-007, release metadata and changelogs. |

### Decisions that must survive implementation

| Decision | Verification |
| --- | --- |
| Notes counts acceptances once per organization | Deliver ids A, A, B. Expect counts 1, 1, 2, zero in the other organization and two metadata entries in an authorized journal. |
| All enabled writers share one protected journal | Four distinct events yield four rows and four additions across the visible bars. Independently match the core activation and later events of a writer without public sends. Check access loss on withdrawal and no feedback from delivery or reads. |
| One overlapping receiver is allowed | Both declaration orders give one delivery. A matching `events: any` preserves all public fields through an additive writer update and retry. Distinct matching receivers fail both reviews. |
| The current period starts inclusively | Delay three events spanning the boundary. The continuous subscriber receives three and the newly enabled one receives two. |
| Writer and subscriber upgrades | Confirm outgoing records before switching the writer. Prove a timeout resumes the old release and other organizations continue. A compatible subscriber may switch with queued deliveries. Reject incompatible switches without losing work. |
| Final intake refusal affects one record | A bad middle record yields two ordered acceptances, one reason and an alarm. A transient failure retries all unconfirmed work. A receiver error never skips automatically. |

## Documentation and release

Start at `docs/README.md`. Publish the checked [guide draft](events-guide.md) under `docs/extensions/events/` with an index linking setup, plugin authoring and operations. Move the relevant examples and contracts into the public pages so a released guide never depends on a feature branch, an unpublished spec or a placeholder wheel. Source its samples from the built examples, check commands and expected outputs against the release and link back from each package README.

- **Administrator.** Cover optional installation, trusted code review, profile and socket permissions, refusal and recovery, private storage and process settings, supervision, release compatibility, installation preview, alarms, retention, backups, skips and measured limits. Show the working zero-extension installation and the cost of wildcard access.
- **Plugin author.** Document both passports, typed payloads, organization resolution, when the logger records, the PostgreSQL commit boundary, tokens and paths, routing, envelope types, receiver authorization, retries, receipts with and without a database, reversal, compatibility and tests. Include an event-path diagram, the four-event journal walkthrough, a two-event ordinary Notes subscription and the [native history example](events-guide.md#what-you-can-see-and-undo). Distinguish operational receipts, versioned plugin results and an explicit reversal.
- **Reference.** Update `docs/extensions/making-a-socket.md`, the extension tutorial index, plugin concept, core API, version compatibility, versioned storage, responsibilities, the SDK and core READMEs. Replace the empty-catalog description for the new release. Preserve the probe test tutorial. Update plugin tutorial chapter 13 and publish chapter 17, “Depending on another plugin”, linked from the tutorial index. Show a direct call as well as a subscription and explain when each is useful.

Coordinate version markers at the repository root and every changed level, including protocol, graph-builder, Maxitor, installer, runner, SDK, both plugins and web levels and the new extension. Preserve the standalone graph tool's dependency boundary. Include corresponding Python metadata, npm locks and uv lock as applicable. Record the breaking change to the core passport and the coordinated upgrade of Maxitor, SDK and installer. Check release numbers against the socket version rule and version-gate. After required checks, finalize documentation and then the user-visible changelog article for each changed code package. An eventual whole PR must close #95. No deployment to the shared server is part of this plan.
