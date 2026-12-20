# Implementation plan · Protected references between Maxitor plugins

**Branch** `feature/issue-140-protected-plugin-references` · **Date** 2026-12-20 · **Baseline** `9d06bd6e402208f1755e1d4abefb35c14613485c`

**Input** [Specification](spec.md) · [Five decisions](spec.md#clarifications) · [Issue #140](https://github.com/bystrovmaxim/gnomon/issues/140) · Step 14.3 in [#72](https://github.com/bystrovmaxim/gnomon/issues/72)

## Summary

A task and a project can independently refer to a published note. Removing the task's attachment or disabling the project plugin leaves the project reference in force. Only after the owner accepts the last release can a new deletion succeed. A third consumer changes only data at the owner.

Give plugin authors a shared SDK contract. A plugin declares public targets or allowed uses, supplies its own access and domain actions and participates in its own transaction. The installer supplies the common storage. The core verifies the connection and identity. The owner alone decides removal. Keep the records that prove protection beside the objects they protect.

## Technical context

| Area | Baseline and intended scope |
| --- | --- |
| Language and platform | Python 3.12+, uv workspace, pinned AOA `5036ae06`, FastAPI adapters, PostgreSQL 16, asyncpg, SQLAlchemy Core snapshots. Local isolated Docker stands. |
| Packages | Maxitor 4.26.0, plugin SDK 2.3.0, Notes 0.21.0, events 1.5.0. Proposed release floors are Maxitor 4.27.0, SDK 2.4.0 and Notes 0.22.0. No changes to the events protocol. |
| Compatibility | Introduce plugin passport 7 for protected references. Preserve 3–6, core passport 2, existing SDK majors for legacy releases, plugin schema 1, optional connections, Follow and authorization. |
| Storage | Same trusted definition in each participating release's own schema. Two supported exercises use separate schemas in one database and consumers in a separate database. No distributed transaction, global link inventory or cross-plugin SQL. |
| Interface | Existing Next.js 16, React 19, TypeScript, Node 22, `@maxitor/panel` and tokens. Keep the established workspace, plugin details and Notes draft flow. Only the maintainer approves each desktop and phone mockup and any changes before the corresponding UI work. |
| Scale and performance | Independent consumers and many attachments per object. One indexed owner decision per affected target, zero consumer calls on removal, zero additional protection checks on ordinary unrelated work. Measure contention, throughput, median and p95 response times for both topologies. |
| Testing | Offline schema and model parity, pytest, fresh and populated PostgreSQL, real packaged fixtures, deterministic interruption and concurrency, Node checks and local Playwright on a pushed commit. |

## Constitution check

**Before research.** The [constitution](../../.specify/memory/constitution.md) and [repository rules](../../AGENTS.md) govern the change. Four user stories, five clarified decisions, explicit ownership and eight measurable outcomes establish the scope. No exception, AOA edit or production deployment is needed.

**After design.** The table records design decisions and the checks required during implementation. The [verification record](verification.md#design-review) lists the maintainer's approval for each flow and screen size. Record runtime results as each phase completes.

| Rules | Decision | Verification |
| --- | --- | --- |
| I–V, workflow | Preserve the agreed terms, decisions and independently testable outcomes. Keep the proposed interfaces distinct from approved behavior. | Run `/speckit-analyze` after task breakdown and close critical findings before code. |
| 1–14, 33–40 | [Snapshots and access](data-model.md#snapshot-conventions) use one definition per entity, assigned IDs, explicit fields, non-cascading keys and dictionaries. No new table inheritance. Maintain domain passports. | Compare offline SQL, expected grants, clean install, populated upgrade and recovery. Existing snapshots and checksums remain readable. |
| 15–32, 50–54 | [Resource and contract rules](contracts/declarations.md#storage-and-action-contracts) apply to the shared SDK and concrete plugins. Each plugin uses direct `PostgresStorage` inheritance, explicit method bindings and its own wrapper. | Check class-named files, action-local inputs and results, graph declarations, cardinalities, entities, both nesting depths, one connection and outer rollback. |
| 41–49, 59–66 | Each use case has frozen inputs, outputs, explicit state and named aspects. Declare reusable actions via `@depends` and invoke through `box`. External calls use declared resources. Adapters only translate. | Reject action-specific free functions, helper methods, inline callbacks, ambient mutable state and hidden route connections. Verify generated contracts and graph visibility. |
| 55–58 | [Authority](contracts/operations.md#authority-and-transport) derives from the verified organization, current caller and exact direct connection. Keep user, settlement and intervention roles separate. | Test revoked access, disabled versions, tab changes, wrong organizations, stale evidence and secret-free reporting. |
| 67–71 | Update affected graphs after green phase tests. One authorized commit per phase. Release checks and browser evidence bind to the same revision. | Check changed levels, PR assignment, monitoring, clean merge state and latest results. Require explicit authorization for repository publication actions. |

## Review decisions

The maintainer accepted the following technical decisions for #140. Approval of a mockup requires a separate, explicit decision from the maintainer for both screen sizes.

| Finding | Decision | Work and evidence |
| --- | --- | --- |
| C1 | [Bind named SDK methods on the plugin resource](research.md#9-how-can-a-plugin-share-sdk-methods-on-one-connection) and keep the existing event receipt contract usable. | T025–T026, T030, T033–T034, T040–T041, T063 |
| C2 | [Keep action contracts with their actions](contracts/declarations.md#storage-and-action-contracts) and put standalone types in class-named files. | T016, T022, T024, T041 |
| I1 | [Settle a rapid replacement](contracts/operations.md#replacing-a-link-before-confirmation) using proof of the exact saved and subsequently released generation. | T044, T048–T051, T065 |
| I2 | [Constrain both attachment roles](data-model.md#sdk-storage-at-each-consumer) with the same organization and slot and a unique key over all generations. | T037, T039, T045–T046, T064 |
| I3 | [Pass opaque keys as query values](contracts/operations.md#proposed-request-and-result-contract) while preserving gateway path checks. | T018, T022–T024, T031–T032, T041, T064 |
| A1 | [Serialize first reservation and cancellation](contracts/operations.md#local-transaction-boundaries) on the generation even before a row exists. | T025, T029–T032, T044, T065 |
| E1 | [Inspect blockers separately](contracts/lifecycle.md#inspecting-a-refusal) with scoped reads at the owner and each addressed consumer. | T018, T023–T024, T027, T035–T036, T041, T063, T067 |
| E2 | [Open the exact live target](contracts/lifecycle.md#opening-a-saved-link) through the registered panel after current read checks. | T026–T027, T031–T033, T036, T041, T063, T067–T069 |
| E3 | [Compare independent installations](quickstart.md#evidence-matrix) from one temporary fixture template. Count installations separately from workers and slots. | T071–T075 |

## Project structure

### Design artifacts

| Artifact | Scope |
| --- | --- |
| [Research](research.md) | Phase 0 investigation, existing behavior, alternatives and decisions. |
| [Data model](data-model.md) | Owner and consumer records, logical links, state and access. |
| [Declarations](contracts/declarations.md) | Plugin passport, SDK integration and release compatibility. |
| [Operations](contracts/operations.md) | Gateway, actor, request, response, writes, deletion and recovery. |
| [Lifecycle](contracts/lifecycle.md) | Activation, migration, intervention and design review. |
| [Verification guide](quickstart.md) | Reproducible checks, fault matrix, browser journey and performance evidence. |

### Source code

| Repository path | Responsibility in the proposed implementation |
| --- | --- |
| `packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/` | New `references/` actions, model, storage, wrappers, recovery and gateway client. One `schema/references/` snapshot. Update `schemas/`, checks, compatibility, plugin schema composition and format-sensitive event readers. |
| `packages/maxitor/maxitor-web/maxitor/web/plugin_check.py` | Author diagnostics and optional peer wheel evidence. |
| `packages/maxitor/maxitor-core/schema/plugins/` and `maxitor/core/datamodel/plugins/` inside the same package | Release declarations and version history. Register the additive deployment artifact after migration 0014. |
| `packages/maxitor/maxitor-core/maxitor/core/plugins/` | Wheel reading, registry entities and wrappers, dependency resolution, guarded gateway context, reviewed activation, deployment, handover and scoped administrator actions. Keep protocol registration in `maxitor/core/server.py`. |
| `packages/maxitor/tools/plugin-installer/` and `packages/maxitor/tools/plugin-runner/` | Installer-owned provisioning, controlled switch orchestration and verified runtime wiring. Keep database secrets in backend configuration. Reuse the runner guard. |
| `packages/maxitor-plugin-template/src/maxitor_notes/` | Declare the note target, bind receipt and reference methods on `NotesStorage` and use its own `NotesStorageWrapper`, extract the publication and rollback decisions from storage, keep private drafts private. Preserve history, emitted events and receipts. |
| `packages/maxitor/maxitor-core/web/` and `packages/maxitor-plugin-template/web/` | Proxy scope and, after explicit mockup approval, plugin details, operator decisions, Notes refusal, separate inspection, links to the published note and browser checks. Follow local web development instructions. |
| `packages/maxitor/maxitor-core/tests/events_host/` | Install three private consumer examples with real Notes. For cost tests only, derive temporary variants from one consumer template. Preserve existing receipt checks. Reference protection works with event delivery stopped. |
| `docs/plugins/`, affected package guides and changelogs | Document examples, lifecycle and failure handling. Keep previous issue specifications intact. |

## Implementation sequence

These are the five delivery phases of [#140](https://github.com/bystrovmaxim/gnomon/issues/140). Spec Kit planning produces the design documents only. Individual tasks follow in `/speckit-tasks`.

| Phase | Deliverable | Exit evidence |
| --- | --- | --- |
| 1 · Declarations and compatibility | Reviewed contracts, passport 7 parser, author checks, stored declarations, required and optional resolution. Start interactive mockups and obtain the maintainer's approval before affected fixture or UI code. | FR-001–003, FR-016. Valid, missing, invalid and legacy combinations agree for identical evidence. |
| 2 · Local protection | Installer-managed SDK storage, typed gateway admission, reserve and removal serialization, real Notes target and approved refusal behavior. | FR-002–005, FR-009–010, FR-015. Check fresh and populated provisioning. Use controlled identities and a verified local inventory for the owner test. Keep real adoption held through Phase 3 checks. A pending reservation alone blocks publication and rollback. |
| 3 · Durable operations | Consumer saves, replacement, removal, retry, cancellation, approved intervention, authenticated reconciliation and lifecycle preflight. | FR-004–014. No unsafe unlock, stale overwrite or late save. Disablement and release changes retain evidence. |
| 4 · Packaged proof | Assemble the reviewed private fixtures and use both storage layouts. Run races, interruption matrix, migration, access and cost comparisons. Prepare the browser journey for the pushed commit. | SC-001–007 with the observations in the [guide](quickstart.md#evidence-matrix). Capture counters and measured limitations. |
| 5 · Documentation and release | Publish worked examples, installation, migration and repair instructions. Check graphs, package versions, lockfile, tutorial excerpts and release notes. | FR-016 and SC-008. An independent author and operator can repeat the examples on the packaged build. |

## Release boundaries

- Keep #94 responsible for removal itself. Supply refusal and preflight evidence only. Leave general database placement, a new authorization management UI, production consumer applications and a new transport outside this issue.
- Run each phase's focused checks once, including the isolated negative control and restoration. Rebuild affected graphs with `./update-graphs.sh` after their tests. Keep one phase per authorized commit and update the issue after each commit.
- Raise every touched level that has a `version.toml`, including affected web and tool components. Check the core compatibility floor, SDK bounds, fixture metadata and `uv.lock`. Close checks, finish documentation and write one plain-language dated changelog entry per changed package last.
- Open a complete PR only when requested. Run the repository's browser checks immediately on each pushed commit, monitor CI and keep the separate feature journey's results with the same commit. No server rollout belongs to this issue.
