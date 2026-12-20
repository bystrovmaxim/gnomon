# Implementation plan · Event subscriptions to optional plugins

**Branch** `feature/issue-143-optional-event-subscriptions` · **Date** 2026-12-18 · **Reviewed** 2026-12-20 · **Baseline** `b9a4169595f9a3f8cb8a130cb50dbe1fcf31d37f`

[Specification](spec.md) · [Five decisions](spec.md#clarifications) · [Requirements review](checklists/requirements.md) · [Issue #143](https://github.com/bystrovmaxim/gnomon/issues/143) · [Maxitor plugins, step 14.2](https://github.com/bystrovmaxim/gnomon/issues/72)

## Summary

Let an organization install a subscriber before the provider even appears in its catalog. Evaluate each declared subscription against the actual provider when the two plugins connect. A single list of events requires all its names. Separate subscriptions can start at different times.

Keep one ordered queue per organization and subscriber. A planned change that would strand work returns the affected count and requires a fresh request after recovery. A confirmed revocation automatically closes only work whose authority ended. Neither case replays events from an earlier period.

## Technical context

| Area | Baseline and constraints |
| --- | --- |
| Server | Maxitor 4.25.0, Python 3.12+, uv workspace, pinned AOA `5036ae06`, FastAPI adapters, PostgreSQL 16, asyncpg and SQLAlchemy Core snapshots. |
| Packages | SDK 2.2.0, events 1.4.0, plugin passports 3–6, core passport 2, event contract 1. Preserve existing plugin binaries, required edges, receipt protocol and Event Log consent. |
| Interface | Settings → Plugins in the core web component 1.23.0, Next.js 16, React 19, TypeScript, Node 22 and npm locks. Reuse the approved #142 details and confirmation flow. |
| Storage | One registry and one private delivery store with different roles. Keep effects and receipts local to the subscriber. Keep the source's acceptance acknowledgement and the current retention policy. |
| Tests | pytest, offline snapshot checks, isolated fresh and upgraded PostgreSQL, packaged local fixtures, Node tests and Playwright. No production rollout or shared demo changes. |
| Scale | Many direct subscribers and providers per organization. Batch reads by affected releases and queue. No per-subscription network calls, history scan per event or new sender infrastructure. |

## Constitution check

**Before research.** The [constitution](../../.specify/memory/constitution.md) and [house rules](../../AGENTS.md) apply. The five answers, [review decisions](spec.md#review-decisions-2026-12-20), four independently testable stories and [transition table](spec.md#transition-decisions) resolve the product decisions. The design must preserve role boundaries, model links, AOA aspects, offline snapshots, measurable #95 guarantees and #142 lifecycle authority. No exception or framework change is required.

**After design.** The gates below pass for the design. The evidence column defines implementation checks. No runtime result is claimed by this plan.

| Governing rules | Design decision and evidence |
| --- | --- |
| I–V and workflow | [Research](research.md) distinguishes design choices from accepted product decisions. Use the same terms and timed examples throughout. Run Spec Kit analysis and close critical findings before implementation. |
| 1–14, 33–40 | [Registry intervals and private deliveries](data-model.md) use rule 7 of constitution 1.13.0 for the two role-prefixed installation keys and a shared organization key. Verify both composite FKs, the current snapshot, explicit columns, application-assigned IDs and timestamps, descriptions, dictionaries, role isolation, additive deployment and historical digest checks. No new table inheritance or database revision chain. Compare offline SQL, clean and populated upgrades. |
| 15–32, 50–54 | Required links, cardinalities and partial entity reads are explicit. Model interval endpoints as distinct associations. Keep the three affected entities in class-named files with existing imports preserved. One PostgreSQL resource per physical unit, dedicated nested wrappers, explicit fields and no storage decisions. Check both directions of each local link, partial inventory reads, wrapper ownership at two nesting depths and rollback. Confirm cardinality against the recorded decision. |
| 41–49, 59–66 | Keep reusable business operations in typed AOA actions with named aspects, `@depends` and `box`. Frozen inputs and results, explicit state, connection and context declarations. No helper written for an action, including nested callbacks. Protocol adapters only translate. Verify generated contracts, graph visibility and the absence of action-specific helpers on the changed paths. |
| 55–58 | [Review and intervention](contracts/marketplace.md) verify organization administrator, session and write-bound tab. Service credential, restricted private socket, delivery role and journal checks remain independent. Reject untrusted or stale loss and grant decisions. Check secret-free output. |
| 67–71 | Each model or action phase rebuilds its graphs with `./update-graphs.sh` after green focused checks. Keep phase commits distinct and authorized. Verify versions, CI and browser evidence on the same final commit. |

## Project structure

### Design artifacts

| Document | Purpose |
| --- | --- |
| [Research](research.md) | Existing behavior, alternatives, role restrictions, performance and failure risks. |
| [Data model](data-model.md) | Ownership, cardinalities, match intervals, attempt evidence, schema changes and recovery. |
| [Subscription contract](contracts/subscriptions.md) | Passport examples, SDK and installation decisions, whole lists and overlap. |
| [Delivery contract](contracts/delivery.md) | Private calls, ordering, preflight, settlement and selective revocation. |
| [Marketplace contract](contracts/marketplace.md) | Plugin details, review proof, existing endpoints, diagnostics and intervention. |
| [Verification guide](quickstart.md) | Focused suites, packaged scenarios, browser journey and measurable outcomes. |

### Source code

| Repository path | Planned responsibility |
| --- | --- |
| `packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/` | `plugin_requirements.py`, `events/subscription.py` and `events/envelope.py` validate declarations and compare immutable contracts. Preserve event envelope and receipt formats. |
| `packages/maxitor/maxitor-web/maxitor/web/plugin_check.py` | Emit author diagnostics independently of fatal check results. |
| `packages/maxitor/maxitor-core/schema/plugins/` and `maxitor/core/datamodel/plugins/` in that package | One interval snapshot and entity, related installation associations, dictionary links, builder and domain README. |
| `packages/maxitor/maxitor-core/maxitor/core/plugins/` | Reconstruct optional inventory. Extend registry manager and wrapper, selection review, enablement, disablement, deploy and controlled handover in both directions. |
| `packages/maxitor/maxitor-core/maxitor/core/{actions,extensions,extension_api}/` | Guarded intake, scoped reads, delivery tokens, startup recovery and typed private messages. Keep installer and web credentials separate. |
| `packages/maxitor-extension-events/{schema,src/maxitor_events}/` | Optional period evidence, dispatch identity, queue settlement, pending inspection, idempotent closure and retained status. |
| `packages/maxitor/maxitor-core/web/` | Extend current details, preview and recovery components, server actions, tests and browser journey. No new global panel. |
| `packages/maxitor/maxitor-core/tests/events_host/` | Build the test-only observer and exercise the real registry, PostgreSQL, handover and restart boundaries. Preserve the existing required fixture. |
| `docs/extensions/events/`, `docs/plugins/` and affected package guides | Replace the old blanket restriction with examples and operator guidance. Keep historical specifications unchanged. |

## Technical decisions

1. **Admission.** Retain format 6. Allow optional writers only when explicitly declared. Classify a local defect separately from missing source evidence. Read full or partial release entities through the registry. Use `CheckEventInventoryAction` for shared core admission and the SDK's deterministic comparison for static and exact release checks. Validate group membership before matching individual events.
2. **Organization resolution.** Reuse `ResolvePluginConnectionsAction` for direct dependencies. A shared typed `ResolveEventSubscriptionsAction` evaluates the selected versions, reviewed declarations, receiver compatibility and applicable authority. Call it from trusted review and activation actions with typed facts. Extend the existing narrow private read projection for intake and target checks without exposing the full organization graph. No access decision depends on a page attachment.
3. **State changes.** The outer registry action computes both directions, takes the [existing guards](contracts/delivery.md#authority-and-lock-order), calls `CheckPendingEventsAction` via `box` to inspect pending work through the private events binding and commits the interval delta alongside selection. The extension owns delivery decisions. A change of dependency kind requires fresh authority and a check for stranded positions in both directions. A trusted loss is durable before reconciliation. Finish earlier selective closures before a later whole-period end. A revoked match requires a fresh verified grant. Retry only outstanding closure records from the core's events lifespan on startup and after a failed notification. Never fetch historical events to fill gaps.
4. **Worker.** Move the bounded receipt wait outside the transaction that protects dispatch. Pass `EventsStorageWrapper` to nested calls. Use a position-specific claim on the same pinned database connection and settle under a fresh guard. Neither an old reply nor an interrupted worker can advance a different position. Keep one ordered queue and the subscriber's transaction covering its effect and receipt.
5. **Scope.** Use standalone and mixed variants of a packaged observer solely for isolated checks. No production observer, runtime subscription editor, new source API, general marketplace update command, physical removal, Dashboard changes or server deployment. #94 consumes the removal boundary.

## Implementation sequence

Follow the seven phases of [#143](https://github.com/bystrovmaxim/gnomon/issues/143). Individual tasks belong to the next Spec Kit step.

| Phase | Deliverable | Exit evidence |
| --- | --- | --- |
| 1 · Declarations | Adopt the [transition table](spec.md#transition-decisions), validate passport 6 and preserve grouping in catalog and registry checks. | FR-001–003 and FR-014. Missing catalog passes, invalid local declarations fail. Prove independent rules, indivisible lists, exact offers and parity for both SDK and installer. |
| 2 · Eligibility and intake | Registry intervals, projection through the guarded reads and extension storage of the exact period. Keep the feature closed to live activation until transition guards exist. | FR-005–009 and FR-014. Demonstrate the inclusive boundary, gap, compatible change, both race orders, accepted-ID replay, atomic failure, upgrade parity and #95 cost checks. |
| 3 · Changes and recovery | Apply bidirectional review and final verification, in-flight ownership, automatic closure, repair, skip and scoped UI. Enable only with a supporting binding. | FR-004 and FR-009–014. Three blockers including one in flight, stale confirmations, retained positions, mixed head order, worker death, cancellation and late receipts. |
| 4 · Packaged proof | Run the [isolated matrix](quickstart.md#packaged-proof) with both observer variants, required sources, two organizations, a separate journal and fault barriers. | FR-015 and SC-001–006. Compare fresh and upgraded results and prove isolation, recovery and compatibility with immutable test releases. |
| 5 · Closing checks | Resolve remaining failures and exercise the [real administrator journey](quickstart.md#browser-proof) against the packaged stand. | Validate SC-001–007 behavior, visible reasons, intervention, phone, keyboard and read-only denial. Keep the PR's full CI and local browser run separate. |
| 6 · Documentation | Update extension guides, operations, plugin tutorial including chapter 17, compatibility, Core API, responsibilities, schema passports and SDK examples. | FR-016 and SC-007. Reproduce author and recovery instructions with built packages. Remove stale prohibitions from current guidance. |
| 7 · Release | Verify graph exports, version levels, wheel compatibility, dependency locks and changelogs. | Keep a clean graph check and the [release gates](#release-gates). No implicit commit, publication or deployment. |

## Release gates

- Preserve the warmed 20-call intake case and constant private insertion cost of at most nine driver calls for one versus five recipients. Report optional fanout measurements separately. Check the pending review with an unrelated blocked head and multiple providers. No permission lookup may block unrelated organizations.
- Target Maxitor 4.26.0, SDK 2.3.0 and events 1.5.0 as the first supporting combination. Use SDK major 2. Update core and extension minimums, package metadata, the extension passport and lock consistently. Use candidate builds for the packaged proof. Check the affected `maxitor-web` and core web components and any other actually changed `version.toml` levels. Existing event-free installations and earlier supported required-only combinations remain usable. Prevent activation with an unsupported worker.
- For each authorized phase, demonstrate the focused negative case, restore and verify. Keep generated graph edits with their originating changes. The closing review, documentation and final dated changelog follow repository order. Record the single release story and the dependent-visible impact in each changed package's changelog. PR, push and merge remain separate authorized actions.

No constitutional exception is proposed.
