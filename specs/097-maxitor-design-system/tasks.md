---
description: "Build and maintain the Maxitor design system in the five implementation phases of issue #123"
---

# Tasks · Maxitor design system

[Issue #123](https://github.com/bystrovmaxim/gnomon/issues/123) · [Specification](spec.md) · [Clarifications](spec.md#clarifications) · [Plan](plan.md) · [Research](research.md) · [Data model](data-model.md) · [Catalog contract](contracts/catalog.md) · [Review contract](contracts/review.md) · [Verification guide](quickstart.md)

## Execution rules

- Work on `feature/issue-123-maxitor-design-system`. Follow the [constitution](../../.specify/memory/constitution.md), [repository rules](../../AGENTS.md) and [five issue phases](plan.md#implementation-sequence). Setup belongs to phase 1, common prerequisites open phase 2 and release work closes phase 5. Show each phase diff. Commit only when explicitly instructed, once per phase, then tick its issue checkbox. Push, PR and merge each require authorization.
- Paths start at the repository root. `[P]` marks independent files within a [specific group](#parallel-examples). Integrate shared files in order. Use the existing production components, icons and styles. Keep plugin business behavior, the AOA pin and server rollout outside this work.
- The maintainer approves designs in chat. Keep proposals isolated until approved. Record each decision with its exact scope before crossing the corresponding boundary. Return a changed design for review. Approval of a component, approval of a consuming screen and acceptance of the running catalog are distinct.
- Write the specified tests first. Show the intended failure, restore the behavior and run only the phase selection. For each new check introduce one relevant fault in a disposable copy, confirm that only the intended test fails and restore it. Record commands, versions, observations and remaining gaps in `specs/097-maxitor-design-system/verification.md`. Keep interactive design reviews separate from formal browser checks on the pushed commit.
- If a change affects renderer bytes, apply the [reviewed release procedure](../../packages/gnomon-graph-viewer/docs/setup.md#change-one-consumer) in that phase. Align the manifest, versions, applicable consumer pins and release exercise in `tests/shared_diagrams/releases.py` and `tests/shared_diagrams/r2.lock.json`. Preserve published identities. Generate affected model graphs only under rule 67 after the phase tests pass.

## Phase 1 · Setup and inventory

**Goal** · Establish the production reference for US1 and US2 before changing any control. Identify what to reuse, what differs and which claims still need observation.

- [X] T001 Confirm the branch, baseline `60ccff39` and absence of unresolved critical findings from `/speckit-analyze`. Follow [Prepare](quickstart.md#prepare-a-disposable-checkout), read the applicable web instructions and record versions, isolated local stand, test data, viewports and comparison method in `specs/097-maxitor-design-system/verification.md`.
- [X] T002 [P] Inventory the frame, account paths, tree, presence, timeline, comparison and placement from `packages/maxitor/maxitor-core/web/components/frame/` and `packages/maxitor/maxitor-core/web/components/scale/` in `packages/maxitor/maxitor-core/web/components/design-system/catalog/core.json`. Include phone navigation, empty membership and supported modes.
- [X] T003 [P] Trace foundations, page controls, content, status signs and placement through `packages/maxitor-tokens/tokens.css`, `packages/maxitor-tokens/status-disks.js` and `packages/maxitor-panel/src/index.ts`. Record exports, host-owned rules, variants, uses and nonvisual exclusions in `packages/maxitor/maxitor-core/web/components/design-system/catalog/panel.json`.
- [X] T004 [P] Inventory map, ERD, use cases, lifecycles and events in `packages/maxitor/maxitor-core/web/components/design-system/catalog/diagrams.json` from `packages/maxitor/maxitor-web/client/src/` and `packages/gnomon-graph-viewer/src/`. Identify family-specific controls, host placement, hover, selection, tools, legends and references to common entries. Record which controls belong to the standalone viewer, the panel or both, including filter explanations and reveal actions.
- [X] T005 [P] Enumerate all 36 named screens in `specs/084-notes-draft-published/mockup/index.html`, including 4.1a, the six phone screens, extra paths, nested frames and dialogs. Cross-reference the matching production views under `packages/maxitor-plugin-template/web/app/[org]/items/[item_id]/` in `specs/097-maxitor-design-system/verification.md`. List applicable state and size pairs, including phone variants outside the six named phone screens. Map independent publication branches and history points for T032.
- [X] T006 Reconcile `packages/maxitor/maxitor-core/web/components/design-system/catalog/` against the [six groups](contracts/catalog.md#coverage-by-group), all five families and the running product. Assign stable IDs, production names, owners, source symbols, consumers, states and placement. Deduplicate shared controls. Run the [asset and pin checks](quickstart.md#1-inventory-and-source-agreement) and distinguish observed differences from candidates.
- [X] T007 Publish the inventory and verified differences in [#123](https://github.com/bystrovmaxim/gnomon/issues/123). Link the issue evidence from `specs/097-maxitor-design-system/verification.md`. Include each finding's scenario, viewport, expected and actual behavior, owner and scope. Preserve the issue phases and keep the tracked inventory authoritative.

**Checkpoint** · Each producer can be traced to an entry, consumer and observable state. Historical reports have been checked against the baseline. No production correction has been made.

## Phase 2 · Live catalog

### Blocking foundation · Reviewable inputs and approval

- [X] T008 Add deterministic revision tests in `tests/scripts/design-system-revision.test.mjs` before recording decisions. Prove order independence, isolated candidate stability, changes to shared visual inputs, independent approval of a newly added phone case while desktop stays current, scoped running changes and stability across unrelated prose, timestamps, decision text, nonvisual version metadata and commits.
- [X] T009 Implement the [reviewed revision](contracts/review.md#reviewed-revision) in `scripts/design-system/revision.mjs` using Node built-ins. Hash deterministic UTF-8 input with SHA-256 over subject, stage, one state and viewport pair, its referenced variants and transitive visual inputs. Separately compute `testedRevision` from the subject, command, implementation sources, example binding, fixtures and tests. For running acceptance include the delivered visual sources. Use the same read-only calculation during mockup review and in phase 5. Pass T008.
- [X] T010 Move the reviewed inventory into `packages/maxitor/maxitor-core/web/components/design-system/catalog/` as the single index before calculating any approval revision. Update the inventory links in #123. Map the catalog and menu to existing entries and compositions in `specs/097-maxitor-design-system/design.json`. “One subject contains a stable `id`, `kind` (component or screen), preview inputs, entry and variant references, scenario source, affected production paths and links to any proposals.” “Required pairs come from the preview's actual scenarios.” Cover the signed-in path before organization selection. Keep the case definitions shared between mockup and scope discovery.
- [X] T011 Resolve any genuine gap before using it. In `specs/097-maxitor-design-system/mockup/proposals/` show the isolated candidate on both sizes. “A proposal records the need, attempted entries, alternatives, proposed owner, placement, behaviors, candidate subject and consumers.” Record the decision in `specs/097-maxitor-design-system/spec.md`. After explicit approval, write the tests, implement the shared definition and document usage. Register its `exampleId` and mount the real binding in an isolated component test before T012, without waiting for the host. Record `subject`, `testedRevision`, `command` and passing `result` under `## Test evidence` in `verification.md`. If existing parts suffice, record the reuse mapping and skip additions.
- [X] T012 Build the interactive catalog and avatar mockup in `specs/097-maxitor-design-system/mockup/index.html` from the inventory. Cover both entry paths, six groups, diagram contexts, navigation, state selection, overlays, long content and phone interactions. Keep the scenario source in sync with `specs/097-maxitor-design-system/design.json`. Use generated production assets for standalone markup.
- [X] T013 Open every named view, nested frame, dialog and phone state of `specs/097-maxitor-design-system/mockup/index.html`. Present both sizes to the maintainer. Record the explicit chat decision in prose and a fenced JSON array under `## Design approval` in `specs/097-maxitor-design-system/spec.md`. Use one record per approved state and viewport pair as defined in the [review contract](contracts/review.md#reviewed-revision). Stop before screen implementation until the current pairs are approved.

**Checkpoint** · The maintainer has approved the consuming design for desktop and phone. No decision is assumed for an uncovered state, changed input or running result.

### User Story 1 · Find and reuse a production element (P1, MVP)

**Goal** · A visitor or signed-in user can locate and try every production element with demonstration data.

**Independent test** · Open the same choice filter from the guide and avatar menu. Select a value with no matching rows, clear it and reproduce both results on a real Notes page at the same width. Verify that only the sample state changes in the catalog.

#### Tests before production implementation

- [X] T014 [P] [US1] Test the [catalog model](data-model.md#catalog-entry) in `packages/maxitor/maxitor-core/web/tests/design-system-index.test.ts`. Require complete inventory and source coverage, valid variants, links and bindings, both sizes and all five diagram contexts. “Reject duplicate IDs, dangling references, cycles and two primary owners for the same element.” Reject missing viewer-only variants even if all five panel examples exist.
- [X] T015 [P] [US1] Add `packages/maxitor/maxitor-core/web/tests/design-system-proxy.test.ts` using the existing gateway harness. Check public reads with no, valid and renewal-eligible sessions, no backend renewal or cookie writes, malformed and unknown paths, normal protected routes, gateway refusals and continued renewal elsewhere. Cover GET and HEAD for each allowed route, unknown example ID returning a local 404, client navigation reads including RSC, and a positive renewal control with a real cookie write on a protected route.
- [X] T016 [P] [US1] Write the catalog journey in `packages/maxitor/maxitor-core/web/scripts/design-system-access.mjs` for both sizes and entry points. Cover a visitor, a signed-in account before organization selection, member and administrator. Seed distinguishable identities and preferences. Assert identical examples, no access to stored values, no application requests, sockets, live actions or changes to organization state. Change filters and time in a frame with a renewal-eligible session. Verify no server renewal or session cookie change on client transitions.
- [X] T017 [P] [US1] Add `packages/maxitor/maxitor-core/web/tests/design-system-examples.test.ts` for known fixtures, invalid input, local callbacks, reset, protocol checks, independent regions, typed diagram reads, cancellation, retry and denial. Assert that no input selects an external source, tenant or file.
- [X] T018 [P] [US1] Add `packages/maxitor/maxitor-core/web/scripts/design-system-diagrams.mjs` to exercise each [diagram context](contracts/catalog.md#diagram-contexts), the layout worker, hover, details, selection, comparison, zoom and teardown. Exercise the viewer’s filter explanation and reveal action and check the actual panel variant. Run this script directly against `next start` with its own disposable account. Verify no fixture or worker downloads on sign-in, a regular workspace or the catalog index, on-demand loading and release after exit.

#### Bind the inventory to production sources

- [X] T019 [US1] Bind the T010 index to the entry and example types in `packages/maxitor/maxitor-core/web/components/design-system/catalog.ts`. “Each production element or visual rule has one stable `id`, one primary `group`, a production `name`, `owner`, source paths and symbols, `purpose`, permitted uses, placement, interaction rules and a guide anchor.” Keep `variants`, `examples`, `consumers` and `replaces` resolvable. Preserve the IDs, paths and reviewed visual inputs from T010.
- [X] T020 [US1] Implement the typed example contract in `packages/maxitor/maxitor-core/web/components/design-system/scenarios.ts`. “A stable `exampleId` maps to a production renderer through a typed binding.” “Each `stateId` has supported viewports, starting condition, interaction and expected observable result.” “Both desktop and phone examples are required for every entry.” Keep explicit valid state and size pairs and exclude review metadata from public inputs. Reuse any T011 binding and its ID.
- [X] T021 [US1] Isolate preferences in `packages/maxitor/maxitor-core/web/components/scale/Scale.tsx`, `packages/maxitor-panel/src/content/AnchoredCards.tsx` and `packages/gnomon-graph-viewer/src/lib/cardFieldsOpen.ts`. Supply per-example memory where needed and test unchanged production defaults. “Reset restores its original fixture. Unmount releases subscriptions, workers and timers.” Apply the renderer release procedure for changed bytes before pinning the consumer.
- [X] T022 [US1] Add the sibling renderer dependency and independently reviewed `packages/maxitor/maxitor-core/web/renderer.lock.json`. Align `packages/maxitor/maxitor-core/web/package.json`, its lock and `packages/maxitor/maxitor-core/web/next.config.ts`. Check the source pin and installed runtime files before serving or building. Include the sibling in `packages/maxitor/maxitor-core/web/scripts/run-pointer-benchmark.sh` and handle stale installs in `scripts/core-stand.sh`. Preserve one React and panel instance.
- [X] T023 [P] [US1] Bind real frame and time controls in `packages/maxitor/maxitor-core/web/components/design-system/FrameExamples.tsx`. Share presentation with `packages/maxitor/maxitor-core/web/components/frame/Tree.tsx` and the production header. Supply local organization, path, tree, presence and drawer callbacks plus `packages/maxitor/maxitor-core/web/components/scale/fixtures.ts`. Include Now, previous, next, bars, milestones, modes, change count, list and phone A/B selection.
- [X] T024 [P] [US1] Implement `packages/maxitor/maxitor-core/web/components/design-system/PageExamples.tsx` with `PanelPage`, canvas, three filter kinds, pickers, unavailable signs, markers, layers, zoom, sections, actions, dialogs, sheets and empty results. Exercise production cards, lists, tables, warnings, tools and change marks. Mount all content examples on the production canvas. Check moving content and fixed controls on both sizes, including empty results. Demonstrate the placement rules and keyboard behavior on both sizes.
- [X] T025 [P] [US1] Implement `packages/maxitor/maxitor-core/web/components/design-system/FoundationExamples.tsx` from the production tokens. Show colors, people and kind palettes, text sizes, spacing, radii, shadows and stacking in context on the production canvas. Extend `packages/maxitor/maxitor-core/web/scripts/check-tokens.mjs` to cover the new UI roots.
- [X] T026 [P] [US1] Prepare small public sample reads in `packages/maxitor/maxitor-core/web/components/design-system/diagramFixtures.ts` from `tests/shared_diagrams/resources/manifest.json` and the reviewed fixture data. Verify derivation, allow only supported typed reads and include auxiliary, detail, ordered comparison and failure states. Lazy-load `DiagramPanel` from `gnomon-graph-viewer/panel` and, for distinct standalone controls such as `HiddenMark`, `Diagram` from `gnomon-graph-viewer` in `packages/maxitor/maxitor-core/web/components/design-system/DiagramExamples.tsx` with one workspace per region and no extra canvas.

#### Connect and accept the catalog

- [X] T027 [US1] Bind the examples in `packages/maxitor/maxitor-core/web/components/design-system/examples.tsx` and use `PanelDocument` in `packages/maxitor/maxitor-core/web/app/(examples)/layout.tsx` with the allowlisted route `packages/maxitor/maxitor-core/web/app/(examples)/design-system/examples/[id]/page.tsx`. Mount any T011 example through the same tested binding. Return a local 404 for an unknown ID. Use `ComparedFrames` and `packages/maxitor/maxitor-core/web/components/frame/PageFrame.tsx` with validated local navigation, Now and open targets. Exclude live workspace authority, session, draft recovery and Follow.
- [X] T028 [US1] Implement the approved public root in `packages/maxitor/maxitor-core/web/app/(catalog)/layout.tsx` and `packages/maxitor/maxitor-core/web/app/(catalog)/design-system/page.tsx`. Support production-name lookup, group and entry links, Back, reload, unknown fragments, reset and scoped production CSS. Match GET and HEAD for the catalog and its example documents, including client navigation reads, in `packages/maxitor/maxitor-core/web/proxy.ts` before renewal after gateway checks. Add local and stand entry links to `docs/design-system/README.md`.
- [X] T029 [US1] Add the approved **Design system** document link to `packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx` outside role conditions and reuse the approved account treatment in `packages/maxitor/maxitor-core/web/app/(core)/w/page.tsx` and `packages/maxitor/maxitor-core/web/app/(core)/new/page.tsx`. Preserve redirects and inert previews. Verify keyboard and phone access with many organizations and no workspace data passed to the catalog.
- [X] T030 [US1] Wire `--design-system` in `packages/maxitor/maxitor-core/web/scripts/check-core.mjs` to the access and diagram journeys with disposable accounts. Run the [focused checks](quickstart.md#2-catalog-approval-and-focused-tests), including the external pin, copied dependencies, production build and worker resolution. Verify the guest visit without a backend, then run T018 on the local production build with the isolated API. On the events stand reuse only the functional diagram checks. Record the results in `specs/097-maxitor-design-system/verification.md`.
- [X] T031 [US1] Present the running catalog on both sizes. Walk all registered states from the guide and menu locally and on the stand, compare the Notes filter at matching widths and verify isolation. Reconcile inventory counts and list any remaining differences for phase 3 in `specs/097-maxitor-design-system/verification.md`. Obtain explicit running acceptance in `specs/097-maxitor-design-system/spec.md` for the delivered revision before closing this phase.

**Checkpoint** · One public catalog demonstrates the six groups and all five families. The maintainer has reviewed the working result at both sizes. Formal pushed-commit evidence is still due.

## Phase 3 · Reconcile the catalog and running pages

### User Story 2 · Review a design against Maxitor (P1)

**Goal** · Find the source of each real mismatch and correct it once. Preserve all unaffected behavior.

**Independent test** · Walk the complete [Notes mockup](../084-notes-draft-published/mockup/index.html) and corresponding installed pages at matching data, width, zoom, focus and time. Compare each shared control with the catalog. Require zero unexplained differences and zero unreachable actions.

#### Reproduce and test

- [X] T032 [US2] Before inspecting the baseline, reproduce the [sample histories](quickstart.md#3-reproduce-and-correct-discrepancies) for two independent publication outcomes and map revision times. Use the T005 state and size pairs to inspect all 36 named screens, free navigation paths, inner frames, menus, phone sheets and dialogs. Include first tab, long content, keyboard and applicable empty, pending, error, denied and read-only states. In `specs/097-maxitor-design-system/verification.md` apply the rule “Link each finding to its entry, source, scenario, size, baseline revision, expected and actual behavior, evidence, chosen owner, fix and regression result.” Check Draft 4.10–4.12 and Published filters before assigning a correction.
- [X] T033 [P] [US2] Extend `packages/maxitor-panel/tests/status-disks.test.ts` and `packages/maxitor-panel/tests/mockup-icons.test.ts` for production marks and generated blocks. Exercise missing filter categories with `packages/maxitor/maxitor-core/web/scripts/check-status-disks.mjs`. Demonstrate failures for a stale icon and a missing sign.
- [X] T034 [P] [US2] Add camera and fallback comparisons to `packages/maxitor/maxitor-core/web/scripts/design-system-backgrounds.mjs`. Measure the visible field before and after pan and zoom on the panel and all five diagram surfaces. Include adjacent regions, a hidden panel and a page without a canvas. Prove doubled and stationary fields are detected.
- [X] T035 [P] [US2] Add paired style and placement checks in `packages/maxitor/maxitor-core/web/scripts/design-system-placement.mjs` for sign-in, frame, scale, panel and drawings. Exercise a leaked selector, clipped long label, action and stepper overlap, focus return, a phone keyboard and a nested sheet.
- [X] T036 [P] [US2] Add the Notes comparison to `packages/maxitor/maxitor-core/web/scripts/design-system-notes.mjs`. Recreate the T032 histories on a disposable marketplace installation. Map each named scenario to its live state, including author, date and change choices, Draft and Published actions, stepper, selection and dismissal. In the mockup and the live sample open Filters by tapping it and enter text in New note, Edit and the publication title. Check that the values survive a redraw. Fail on page errors or missing cases and preserve manual comparison evidence.

#### Correct confirmed differences

- [X] T037 [US2] Resolve the owner of each confirmed difference in `specs/097-maxitor-design-system/design.json`. Present changed designs on both sizes before production edits. Apply the isolated addition procedure from T011 to any new behavior. Record affected decisions in `specs/097-maxitor-design-system/spec.md` and leave unchanged historical scenarios without invented approvals.
- [X] T038 [US2] Correct verified icon and sign mismatches at the source. Use `packages/maxitor-tokens/status-disks.js` via `StatusDisk`, `StatusIcon` and `changeFilterRows`, and `packages/maxitor/maxitor-core/web/components/frame/treeMarks.tsx` for tree icons. Regenerate affected standalone blocks with `node scripts/sync-status-disks.mjs --write` and `node scripts/sync-mockup-icons.mjs --write` as needed. Remove retired substitutes and inspect the resulting diff.
- [X] T039 [US2] Correct confirmed background and style conflicts in the responsible sources under `packages/maxitor/maxitor-core/web/components/frame/`, `packages/maxitor/maxitor-core/web/components/scale/`, `packages/maxitor-panel/src/canvas/`, `packages/gnomon-graph-viewer/src/` or `packages/maxitor/maxitor-web/client/src/`. Preserve one camera-following field, the non-canvas fallback and scoped `mx-` styles. Check every affected host, including existing renderer consumers.
- [X] T040 [US2] Update the stale states of `specs/084-notes-draft-published/mockup/index.html` against production. Correct confirmed source issues only in the owning control such as `packages/maxitor-panel/src/PanelPage.tsx` or the corresponding Notes view. Verify filters upper left, toolbar lower left, actions upper right and the stepper in that corner only when the page actions are absent. Repair the mockup’s nested handlers for the phone filter sheet, note fields and publication title. Check phone equivalents. Keep catalog examples and usage in sync.
- [X] T041 [US2] Connect T034–T036 to `packages/maxitor/maxitor-core/web/scripts/check-core.mjs`. Run focused regressions and both icon scripts in check mode. After relevant corrections use a fresh stand and verify the installed Notes artifact and bundled panel against the sources under review, even at unchanged versions. Fail for a missing applicable state and viewport pair. Record a reason for each inapplicable pair. Complete the [comparison](quickstart.md#3-reproduce-and-correct-discrepancies), verify controlled failures and recoveries, and reconcile every finding in `specs/097-maxitor-design-system/verification.md` and #123. Reopen affected approvals and obtain renewed running acceptance for changed scopes in `specs/097-maxitor-design-system/spec.md`.

**Checkpoint** · Each case has an observed result. Every confirmed in-scope difference has a verified correction and each changed design has a current maintainer decision.

## Phase 4 · Rules, documentation and project skills

### User Story 3 · Add a missing element once (P1)

**Goal** · Guide authors from an existing control to reuse or an isolated proposal. Give reviewers and manual contributors the same rules.

**Independent test** · Ask for an owner selector with a changed label, then for an interaction the catalog lacks. Prove the first reuses a control and the second stays isolated through review. Use disposable examples to demonstrate one admitted definition serving two separately reviewed screens on one branch.

#### Test the workflow

- [X] T042 [P] [US3] Write `tests/scripts/design-system-guidance.test.mjs` for group and entry links, common author and review instructions, skill discovery for design, implementation and review in each installed integration, template resolution and the unchanged non-UI path. Break a guide link and a routing pointer separately.
- [X] T043 [P] [US3] Define the clean author and reviewer exercises in `specs/097-maxitor-design-system/review-exercises.md`. Cover reuse, composition, competing proposals, pending and declined candidates, premature consumption, missing usage or tests, verified admission, two screens, revised behavior and retirement. Use disposable fixtures and keep simulated decisions out of real approval records.

#### Publish the rules and connect each workflow

- [X] T044 [P] [US3] Write `docs/design-system/foundations.md`, `docs/design-system/frame.md` and `docs/design-system/time.md`. Link each entry and state to its production owner and live example. Explain tokens, host slots, tree, drawer, Now, comparison and the keyboard and phone behavior.
- [X] T045 [P] [US3] Write `docs/design-system/page-controls.md`, `docs/design-system/content.md` and `docs/design-system/placement.md` with live links, permissible compositions, filters and signs, canvas and fallback behavior, card and list interactions, overlays, comparison placement and diagram-specific contexts.
- [X] T046 [P] [US3] Write the shared author and reviewer procedure in `docs/design-system/review.md`. Work through reuse, a missing behavior and a rejected substitute. Include proposal alternatives, component approval, shared code, working example, usage, passing tests and separate screen approval in one issue and PR. Document consumer impact, preserving variants and `replaces`. Include all four [future plugin reviews](contracts/review.md#future-plugin-reviews) and their command-to-API or action mapping.
- [X] T047 [US3] Present the general reuse, admission and review evidence rule to the maintainer. Only on the maintainer's explicit instruction in the amendment turn, use `/speckit-constitution` to update `.specify/memory/constitution.md` with the required minor version increase and impact review. Keep product terminology, examples and placement in the guide. Record the resulting version in `specs/097-maxitor-design-system/verification.md`.
- [X] T048 [P] [US3] Add `.claude/skills/maxitor-ui-author/SKILL.md`, `.cursor/skills/maxitor-ui-author/SKILL.md` and `.dsh/skills/maxitor-ui-author/SKILL.md`. Trigger on ordinary mockup, screen and implementation requests. Direct authors to the catalog before drawing, map entries and gaps, and require verified admission before first use.
- [X] T049 [P] [US3] Add `.claude/skills/maxitor-ui-review/SKILL.md`, `.cursor/skills/maxitor-ui-review/SKILL.md` and `.dsh/skills/maxitor-ui-review/SKILL.md`. Trigger on ordinary design and code review requests. Direct reviewers to the same guide, affected consumers, state and size coverage, approval records, checks and manual findings.
- [X] T050 [US3] Route UI tasks through `AGENTS.md` and `.cursor/rules/spec-kit.mdc`. Use `.specify/templates/overrides/spec-template.md`, `.specify/templates/overrides/plan-template.md` and `.specify/templates/overrides/tasks-template.md` for conditional screen, mapping and verification sections. Cover clarify, checklist, analyze, implement and converge through the shared procedure. Preserve managed Spec Kit commands and non-UI workflows.
- [X] T051 [US3] Complete `docs/design-system/README.md` with both entry paths, six group pages and the manual procedure. Link from `docs/README.md` and `docs/plugins/tutorial/index.md`. Add the page exercise to `docs/plugins/tutorial/08-the-page.md` and verification to `docs/plugins/tutorial/13-tests.md`. Check `docs/plugins/core-api.md`, `docs/plugins/responsibilities.md`, `docs/plugins/concept.md`, `packages/maxitor/maxitor-core/README.md` and `docs/how-to/run-the-core-locally.md`. Update affected guidance and document any changed public component contract with a verified example.
- [X] T052 [US3] Run T042 and the [tutorial and API checks](quickstart.md#4-exercise-the-author-and-reviewer-paths). Complete the manual admission exercise in `specs/097-maxitor-design-system/review-exercises.md`. Compare the amended principle, guide and both skills. Record the actual ordering, supported states, duplicate prevention and results in `specs/097-maxitor-design-system/verification.md`.

**Checkpoint** · A contributor can choose, extend and review a control without the original conversation. The constitutional amendment has explicit authorization. Automatic discovery and machine enforcement receive their independent proof in phase 5.

## Phase 5 · Enforcement and release

### User Story 4 · Catch drift before merging (P2)

**Goal** · Reject detectable drift in local changes and every PR, including edits made without an agent. Keep visual judgment with the maintainer.

**Independent test** · In a disposable checkout, substitute a private icon and introduce an unregistered variant one at a time. Remove an approval or add an uncovered phone state. Verify the same actionable failure locally and through the PR path, then restore each example and obtain a clean result.

#### Prove each failure independently

- [X] T053 [P] [US4] Test a stale generated block, missing source, known private icon or disk, new export, unknown variant and deleted binding in `tests/scripts/design-system-sources.test.mjs`. Include existing controls, a new label, valid local composition, unchanged history, planned retirement and new producer files.
- [X] T054 [P] [US4] Test missing, declined, conflicting, stale and incomplete records in `tests/scripts/design-system-approval.test.mjs`. Include missing or extra pairs, independently added phone cases, erased subjects, changed shared inputs, stale test evidence, affected versus unrelated screens and a valid current decision. “Pending, declined, uncovered or superseded decisions cannot authorize use.” Change the source, binding, fixture and test separately while keeping the preview identical. Each change invalidates test evidence until the targeted test passes again. Adding a phone case requires only that new approval if desktop is unchanged.
- [X] T055 [P] [US4] Exercise the [CLI contract](contracts/review.md#local-and-pr-interface) in `tests/scripts/design-system-cli.test.mjs` with temporary Git histories. Cover untracked mockups, staged and unstaged edits, renamed or removed inputs, unreadable files, missing base, ordinary prose and an erased registration. Assert deterministic diagnostics, correct exit codes and zero file writes.
- [X] T056 [P] [US4] Extend `tests/scripts/test_check_run.py` to prove the local runner and unconditional PR job invoke the same check, including mockup-only, spec-only and documentation-only changes. Preserve existing heavy-job selection, local browser receipts and separate stand verification.

#### Enforce the recorded rules

- [X] T057 [P] [US4] Implement producer coverage in `scripts/design-system/sources.mjs`. Enumerate shared exports and variants independently of the catalog across frame, scale, tokens, panel, viewer and diagram roots. Check first-party consumers and standalone mockups for known substitutes. Reuse `scripts/sync-status-disks.mjs` and `scripts/sync-mockup-icons.mjs` in read-only mode. Resolve live bindings, examples, guide links, tests, replacements and explicit nonvisual exclusions.
- [X] T058 [P] [US4] Implement scope and admission checks in `scripts/design-system/approval.mjs` with T009. Recompute the actual scenario pairs, consumed revisions and required stages. Validate each decision per state and viewport, usage, example and current passing test evidence. Recompute `testedRevision` independently of the preview and compare it with the recorded result for the subject and command. “An author-set `ready` flag has no effect.” Preserve superseded decisions separately. Never read chat, infer who approved a design or write an approval.
- [X] T059 [P] [US4] Implement discovery in `scripts/design-system/changes.mjs` against the target merge base. Read current registrations and actual UI paths, including working-tree additions and deletions. Catch removed declarations and designs outside the mapping. Preserve unchanged historical examples. Require regression evidence for mapped implementation-only edits without reopening unrelated approved designs. Ignore machine-local Spec Kit state.
- [X] T060 [US4] Compose T057–T059 in `scripts/check-design-system.mjs`. Support `node scripts/check-design-system.mjs --base <git-ref>` in a clean checkout using Node 22 built-ins. Print the file or screen, rule, expected source, revision or missing pairs and remedy. Fail closed on missing inputs. Separate manual review items from machine failures. Reconcile all actual #123 decisions without manufacturing earlier approvals.
- [X] T061 [US4] Wire the command once for local static checks in `scripts/check_run.py` and once in the unconditional `changes` job of `.github/workflows/ci.yml` with full history, actual PR tree and base. Register `node --test tests/scripts/design-system*.test.mjs` in the runner for code changes. Ensure fixture tests exercise the PR command even when the changed inputs are text only. Keep the lightweight check independent of application installs, secrets, browser setup and skills. Confirm a text-only failure propagates.
- [X] T062 [US4] For each Claude, Cursor and DSH integration and for AGENTS-based instructions, use three fresh local sessions with its discovery files and no skill name in the request. Record the distinction between local selection and native client activation (verification method delegated by the maintainer on 2026-12-30). Ask for a page design, then in a new session ask “Implement the approved owner screen”, then request a review in another session. Verify each surfaces its matching guidance. Follow `specs/097-maxitor-design-system/review-exercises.md` and repeat from a clean checkout without an agent. Compare actual guidance, reconstruct each decision from source and verify that the skills and checks agree on first use and both consuming screens.
- [X] T063 [US4] Run the [enforcement matrix](quickstart.md#5-verify-enforcement-and-release-evidence) with the actual base and disposable negative controls. Compare local and PR command results for every machine-detectable fault and its repair. Record the revision, command, expected diagnostic, actual result and outstanding visual items in `specs/097-maxitor-design-system/verification.md`. Distinguish the local exercise from evidence on GitHub.

**Checkpoint** · A contributor can reproduce each machine-detectable failure without a skill. The reviewer can identify every remaining manual decision and distinguish it from a passing check.

### Polish and cross-cutting work

- [X] T064 Inspect changed levels against `version.toml`. Raise Maxitor in `packages/maxitor/pyproject.toml` and core web in `packages/maxitor/maxitor-core/web/version.toml` and `packages/maxitor/maxitor-core/web/package.json`. Align `uv.lock`, affected npm locks and any other changed levels. Check the renderer release, pins and fixtures together. Avoid bumping the same release twice.
- [X] T065 Reconcile [all six outcomes](spec.md#measurable-outcomes), design revisions, current acceptance, source checks, graph freshness and version coverage in `specs/097-maxitor-design-system/verification.md`. Verify the final visual revisions after T064. Obtain fresh decisions for any affected scope before the final documentation pass. Resolve outstanding phase findings. Keep the full closing run in CI and mark pushed-commit evidence as pending.
- [X] T066 Complete the final documentation pass from `docs/design-system/README.md` and `specs/097-maxitor-design-system/quickstart.md`. Verify both entry paths, all six group links, an actual before-and-after example, a check command with its observed output, the four future plugin reviews and affected tutorial and package references.
- [X] T067 Write dated, versioned user-visible entries in `packages/maxitor/CHANGELOG.md` and each other changed code package's changelog. Finish with one plain-language article in `docs/CHANGELOG.md` about finding, using and extending the catalog.

**Publication after authorization** · For every authorized push run `bash scripts/check_before_pr.sh` immediately on the clean pushed commit alongside CI. Run the [separate stand journey](quickstart.md#5-verify-enforcement-and-release-evidence) with `--design-system` against disposable accounts on that same commit. Record the exact SHA and both results on the PR. Keep the regular receipt distinct from stand evidence. Open a complete authorized PR with `Closes #123` and assignee `bystrovmaxim`, enable automatic CI fixing and confirm the unconditional design check, versions, graph checks, browser evidence and clean merge state. Merge only with explicit authorization and green current checks.

## Dependencies and execution order

The arrows identify the prerequisites for the next group. Within a range, work in order except for the disjoint assignments below. Each phase has one commit boundary.

```text
1   Setup T001 → production inventory T002–T005 → reconcile and publish T006–T007
2   → revisions T008–T009 → scope and any isolated proposal T010–T011
    → interactive mockup and approval T012–T013
    → US1 tests T014–T018 → catalog model and dependencies T019–T022
    → examples T023–T026 → routes and menu T027–T029 → demonstration and acceptance T030–T031
3   → US2 baseline T032 → regressions T033–T036 → review T037 → corrections T038–T040 → verification T041
4   → US3 exercises T042–T043 → guide T044–T046 → authorized amendment T047
    → skills T048–T049 → workflow and docs T050–T051 → manual exercise T052
5   → US4 tests T053–T056 → independent checks T057–T059 → CLI and CI T060–T061
    → clean sessions and negative controls T062–T063 → release T064–T067
```

US1 supplies the production examples for the US2 comparison. US3 uses the verified catalog and can exercise an isolated proposal without creating a real plugin. US4 consumes the reviewed inputs, decisions and guide. T009 supplies the shared revision calculation before the first approval. Revisit only affected decisions when a visual input changes.

### Parallel examples

Start each row after its prerequisite. Keep shared registration, release pins, integration scripts, design decisions, issue updates and the verification record with a single writer.

| Area | After | Independent assignments |
| --- | --- | --- |
| Inventory | T001 | T002 core, T003 panel and tokens, T004 diagrams, T005 Notes cases |
| US1 tests | T013 | T014 index, T015 proxy, T016 access, T017 sample behavior, T018 diagrams |
| US1 examples | T022 | T023 frame and time, T024 page controls, T025 foundations, T026 diagrams |
| US2 | T032 | T033 marks, T034 backgrounds, T035 styles and placement, T036 Notes |
| US3 exercises | T041 | T042 automated guidance tests, T043 independent review cases |
| US3 documentation | T042–T043 | T044 frame group pages, T045 page group pages, T046 review procedure |
| US3 skills | T047 | T048 author, T049 reviewer |
| US4 tests | T052 | T053 sources, T054 decisions, T055 Git inputs, T056 runner |
| US4 implementation | T053–T056 | T057 producer coverage, T058 decision coverage, T059 change discovery |

## Acceptance coverage

Case numbers refer to the numbered scenarios in the [user stories](spec.md#user-scenarios--testing). The [verification guide](quickstart.md) defines the observations and expected failures.

| Outcome | Cases | Requirements | Primary evidence |
| --- | --- | --- | --- |
| SC-001 | US1.1–6 | FR-001, FR-002, FR-003, FR-004 | T002–T007, T014–T031. One primary entry per element, all six groups and five families, both sizes and entry points, anonymous and authenticated isolation. |
| SC-002 | US2.1–4 | FR-003, FR-005, FR-006, FR-007 | T005, T031–T041. All applicable state and viewport pairs across 36 Notes screens and nested paths, on verified builds. |
| SC-003 | US2.2–4, US4.1 | FR-006, FR-007, FR-013 | T033–T041, T053, T057, T063. Deliberate icon, sign, dot and style faults detected and restored. |
| SC-004 | US3.1–5, US4.3 | FR-009, FR-010, FR-011, FR-012 | T010–T013, T042–T052, T058, T062. Reuse, isolated admission, blocked premature use and two separately reviewed screens. |
| SC-005 | US4.1–4 | FR-005, FR-008, FR-009, FR-010, FR-011, FR-013 | T008–T009, T047–T063. Independent discovery, reproducible decisions and local and PR checks, including text-only changes. |
| SC-006 | US1.4–6, US2.4, US3.5, US4.2 | FR-005, FR-007, FR-008, FR-012, FR-014 | T013, T031, T037–T041, T046–T047, T051–T052, T065–T067. Current acceptance, corrected differences and review instructions for all four future plugins. |

## Implementation strategy

1. **First usable increment (MVP)** · Finish phases 1 and 2 through T031. Demonstrate the approved live catalog locally and on the stand, including a real Notes comparison. Keep the remaining issue scope open.
2. **Verify and teach reuse** · Complete the comparison and corrections in US2. Use those verified examples to demonstrate the US3 author and reviewer workflow.
3. **Prove enforcement and ship** · Run US4 on valid and invalid changes, complete the release materials and verify the submitted commit under the repository rules.
