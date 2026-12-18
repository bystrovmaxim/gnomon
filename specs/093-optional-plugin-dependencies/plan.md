# Implementation Plan · Optional dependencies between Maxitor plugins

**Branch** `feature/issue-142-optional-plugin-dependencies` · **Date** 2026-12-18 · **Baseline** `a1898307b089f3edb2acecbd4d27bf1969a6d9e7`

**Input** [Clarified specification](spec.md) · [Requirements review](checklists/requirements.md) · [Issue #142](https://github.com/bystrovmaxim/gnomon/issues/142) · Step 14.1 of [#72](https://github.com/bystrovmaxim/gnomon/issues/72)

## Summary

A plugin author declares each optional provider in the consumer's passport. Maxitor decides which direct connections are available in one organization. The second compatible activation connects the pair. An author may use the API alone or attach pages. If a page loses its parent, that branch disappears while other permitted calls continue.

Compute one result for a given set of selected releases. Project it for the administrator, the SDK, navigation and the gateway. The running consumer receives availability only. The administrator sees the effect of a change and the reason for each unavailable connection or page. Every protected request checks current authority.

## Technical Context

| Area | Plan |
| --- | --- |
| Platform | Maxitor 4.24.0 baseline, Python 3.12+, uv, pinned AOA `5036ae06`, existing FastAPI adapters, PostgreSQL and Docker installer and runner. |
| Contracts | SDK 2.1.0 baseline, `jsonschema`, `packaging`, PyYAML and httpx. Add passport 6 on SDK 2. Keep earlier supported passports, navigation formats, required dependencies and extension rules. |
| Interface | Existing Next.js 16 frame, React 19, TypeScript, Node 22, npm locks, `@maxitor/panel` 0.18.0 and `@maxitor/tokens` 0.6.0. Use the current marketplace and standard page states. |
| Storage | Two additive registry tables in the core's plugins schema for optional declarations and their history. One restricted, read-only view supplies [approval checks during installation](data-model.md#approval-checks-during-installation). Compute availability from existing selections. The test consumer is stateless. See [data model](data-model.md). |
| Scale and performance | Batch selection, dependency and node reads by organization and release. No provider calls while resolving the graph. No polling or broadcast. Verify that increasing the item count adds no per-item dependency queries and independent requests make no delegated verification call. Check a key beyond the first list page. |
| Verification | Focused pytest and Node tests, offline schema parity, fresh and upgraded PostgreSQL 16, packaged marketplace checks and local Playwright with two organizations, two installation orders and separate member sessions. [Run guide](quickstart.md). |

## Constitution Check

**Before research.** The [constitution](../../.specify/memory/constitution.md) and [repository rules](../../AGENTS.md) apply. The five accepted answers and SC-001 through SC-007 define the boundaries. Current plugin dependencies, grant checks, event isolation and browser behavior must survive. The design must fit the existing SDK, install transactions, AOA and versioned schema. No exception or AOA update is requested.

**After design.** The following checks pass at design review. The linked contracts define what implementation must prove. Product checks remain pending.

| Rules | Design and verification |
| --- | --- |
| I–V, workflow | One vocabulary, general contracts and a separate test example. Keep the mockup review before the new plugin. Run Spec Kit analysis and close critical findings before implementation. |
| 1–14 | [Snapshot and permissions](data-model.md#schema-and-permissions), explicit definitions and descriptions, one table per file, domain README, generated current DDL, fresh and upgrade parity. Keep historical migrations intact. |
| 15–32, 50–54 | [Class-named entity files](data-model.md#aoa-model), verified inverse links and [one transaction owner](data-model.md#transaction-ownership). The registry manager directly extends AOA `PostgresStorage`. Verify partial entities, nested wrappers, one connection and rollback. |
| 41–49, 59–66 | Each business step lives in a named aspect. Shared decisions are actions with typed inputs and results, invoked through declared dependencies. Use explicit state, context and connections, thin adapters and generated schemas. No action-specific helper functions. |
| 55–58 | Verify issuer, audience, session, roles, organization and current access. Keep internal roles out of credentials. No new signing key in a plugin. [Revocation tests](contracts/access.md#revocation-and-replay) include reused credentials. |
| 67–71 | Focused adversarial checks per phase. After green phase tests rebuild affected graphs with `./update-graphs.sh` and keep them in that phase. Keep one commit per authorized phase. Run the closing CI suite on the PR and local browser checks on the pushed commit. |

## Project Structure

### Documentation for this feature

- [research.md](research.md) records baseline evidence and alternatives.
- [data-model.md](data-model.md) defines stored declarations, derived availability and lifecycle invariants.
- [contracts/passport.md](contracts/passport.md) specifies authoring, validation and navigation.
- [contracts/access.md](contracts/access.md) specifies the SDK response, request authority and page checks.
- [contracts/marketplace.md](contracts/marketplace.md) covers review, activation, design and local packaging.
- [quickstart.md](quickstart.md) maps the acceptance run to existing suites and the local stand.

### Source code

| Location relative to the repository root | Responsibility |
| --- | --- |
| `packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/` | Versioned schema, author and wheel checks, compatibility inputs, event-source filtering and a request-bound discovery client. |
| `packages/maxitor/maxitor-web/maxitor/web/plugin_check.py` | Offline validation without requiring an optional catalog entry. |
| `packages/maxitor/maxitor-core/schema/plugins/` and `packages/maxitor/maxitor-core/maxitor/core/datamodel/plugins/` | Release records, history, grants, inverse links and offline SQL. |
| `packages/maxitor/maxitor-core/maxitor/core/plugins/` | Existing review, store, installation and handover actions, common connection decision, gateway authority and runner admission. |
| `packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/process.py` | Bind the registry resource to the installer pool for the affected actions. |
| `packages/maxitor/maxitor-core/maxitor/core/` | Route registration, core passport, organization projection and page access. Bind cross-owner panel opens to the [current authorized page of the tab](contracts/access.md#page-access). Preserve presence and event semantics. |
| `packages/maxitor/maxitor-core/web/` and `packages/maxitor-panel/` | Marketplace and preview, tree, frame, trusted panel messages and proxy. Read the local Next.js guide before editing web code. |
| `packages/maxitor-plugin-dashboard/` and `scripts/core_stand_events.py` | One new local example wheel using an existing provider. The [example](contracts/marketplace.md#local-demonstration) owns all product names and page behavior. |
| `tests/packaging/`, `tests/scripts/`, package tests and `scripts/check_run.py` | Contract checks, packaged example, local offer, generated graph, version and release coverage. |

## Shared decision

1. The SDK validates the passport, release ranges and static proposed sets. Reuse its technical range and ordered graph primitives. A local catalog cannot authorize an organization connection.
2. Bind the [registry manager](data-model.md#transaction-ownership) once per affected operation with the existing core or installer credentials. Under the existing lifecycle guards obtain a coherent snapshot independent of search and pagination. Read and write on the same connection. Pass typed facts to `ResolvePluginConnectionsAction` through `@depends` and `box`. Share this decision across activation, marketplace and live reads. Verify agreement with offline checks for identical candidate sets.
3. Resolve direct eligibility before page availability. Keep stable display order while using provider-first order for assembly. Return only the caller's permitted projection. Resolve process addresses after authorization. Do not hold a database lock across a build or a remote provider call. Revalidate relevant selection and authority after external reads before releasing a protected result.
4. Use the existing organization lifecycle transaction to confirm an exact proposal. At asynchronous activation, compare both the selection and the relevant approval periods with the confirmed attempt under the final guards. A refused change cannot partially disconnect the running pair. The [state table](data-model.md#derived-state-for-one-organization) and [activation contract](contracts/marketplace.md#confirmation-and-activation) cover both sides of the change.

## Implementation sequence

Follow the seven issue phases. The design review is a checkpoint inside phase 4 before production work on the new screens. The next Spec Kit step will produce the individual tasks.

| Phase | Scope | Exit evidence |
| --- | --- | --- |
| 1 · Declarations | Versioned passport, compatibility, attachment rules, event boundary and backward compatibility cases. | Read existing formats unchanged. Accept a valid absent provider. Reject malformed declarations, ambiguous bindings and optional subscriptions. |
| 2 · Registry and lifecycle | Snapshot, typed resources, organization decision, reverse effects, transactional admission and prepared release switches. | Both orders, active cycle refusal, no optional blockers, failure recovery, fresh install and upgrade. |
| 3 · Live access | SDK view, gateway and delegated authority, organization tree, panel and saved links. | Consistent eligibility, valid API after target loss, retry on outage and immediate server revocation with both stale-tab sequences. |
| 4 · Marketplace and example | Interactive mockup and maintainer review first. Then implement the reviewed preview and diagnostics, package the test consumer and offer both wheels locally. | Real manual marketplace installs in both orders. No hard-coded example identities in the mechanism. |
| 5 · Verification | Complete the regression matrix and browser scenarios. Wire the closing checks and record evidence. | All seven outcomes have reproducible checks. Keep CI and browser execution in their prescribed PR and push stages. |
| 6 · Author documentation | Update the plugin concept, tutorial, Core API and responsibilities. Include required and optional examples, the gateway path and the limits of discovery. | Reproduce the guide from distributed packages. Verify its links, quoted examples and supported version matrix. |
| 7 · Release | Reconcile generated graphs, package registrations, versions, locks and changelogs. | Every affected versioned level is raised. Verify current SDK and core constraints, preserve historical compatibility fixtures and finish with the repository release article. |

Keep new package metadata, build checks and package changelogs with the changes that introduce them. Include the new service in `graph-builder.toml` with its exporter. Review the SDK, Maxitor, the independently versioned web client and core frame, panel and consumer. No provider release is needed for the example.

## Traceability

| Journey | Requirements | Outcomes | Phases |
| --- | --- | --- | --- |
| Independent and combined use | FR-001, FR-004, FR-005, FR-009, FR-014 | SC-001, SC-002, SC-007 | 1–5 |
| Administrator reviews a change | FR-002, FR-003, FR-006, FR-007, FR-008, FR-015 | SC-002, SC-003, SC-006, SC-007 | 1–5 |
| Member access | FR-008, FR-009, FR-010, FR-011, FR-012, FR-013 | SC-002, SC-004, SC-005, SC-006 | 2–5 |
| Author adoption and release | FR-001, FR-002, FR-003, FR-013, FR-014, FR-016 | SC-001, SC-006, SC-007 | 1, 4–7 |

## Scope limits

Keep subscriptions and pending deliveries under [#143](https://github.com/bystrovmaxim/gnomon/issues/143), physical removal under [#94](https://github.com/bystrovmaxim/gnomon/issues/94) and protected references under [#140](https://github.com/bystrovmaxim/gnomon/issues/140). No general updater, new release rollback service, dedicated access switch, server rollout or graph-product integration belongs to this plan.
