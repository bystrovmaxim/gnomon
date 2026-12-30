# Feature Specification · Maxitor design system

**Feature Branch** `feature/issue-123-maxitor-design-system`

**Created** 2026-12-29

**Status** In progress · Catalog and account mockups approved. Running acceptance and constitutional wording pending

**Input** [Issue #123](https://github.com/bystrovmaxim/gnomon/issues/123) · Step 16 of [#72](https://github.com/bystrovmaxim/gnomon/issues/72) · The maintainer requires a constitutional rule, project skills for using and reviewing the system, and a way to add missing elements before use.

A plugin author preparing a screen for assigning a responsible person should be able to find the existing person marker, see how it behaves on a phone and reuse it. If the screen needs a new control, the author brings that need to the maintainer. Once accepted and verified, the control becomes available to every subsequent design.

## Clarifications

### Session 2026-12-29

- Q: How do we introduce a missing component while developing a plugin? → A: Use the same issue and pull request. First obtain the maintainer’s approval for the component, then add it to the catalog with documentation and passing tests. Only then use it in the plugin mockup and submit that screen for its own design review.
- Q: How do we record approval of new components and screen mockups? → A: The maintainer approves each design in chat. The author records the decision in the feature specification with the reviewed revision, states and screen sizes. Local and pull request checks verify that the record exists and still covers the design. Changed designs require renewed approval.
- Q: Where should authors be able to open the interactive catalog? → A: Provide both a direct link from the documentation and a visible entry inside Maxitor. Both open the same catalog locally and on the test stand.
- Q: Where should Maxitor users find the catalog? → A: Show “Design system” in the avatar menu for all signed-in users on desktop and phone, regardless of organization role. Keep the direct link from the documentation.
- Q: Does the direct link require a Maxitor account or sign-in? → A: No. Anyone can open and try the catalog without registering, signing in or joining an organization. All examples use demonstration data only, including when opened from a signed-in session.

## User Scenarios & Testing

### User Story 1 - Find and reuse a production element (Priority P1)

A designer or plugin author opens the catalog from the documentation or by choosing “Design system” in Maxitor’s avatar menu, tries an element and finds its owner, supported states and placement rules. The author can see which controls Maxitor already supplies and which belong to the page.

**Why this priority** The team needs a reliable reference before it can review a new mockup or resolve conflicting examples.

**Independent Test** Starting with a Notes filter, find its catalog entry, try a selection with no matching rows and reproduce the same state on the Notes page at the same width.

**Acceptance Scenarios**

1. **Given** a working installation, **when** an author opens any group, **then** the examples respond to their supported interactions and each identifies its production name, owner, source, usage and available states.
2. **Given** an element shared by multiple screens, **when** the author follows the examples from either screen, **then** both lead to one entry with the relevant variants and contexts. If a viewer control works differently in a plugin, both contexts can be tried from that entry.
3. **Given** a phone, **when** the author opens the tree, changes a filter and opens a dialog, **then** the catalog demonstrates the actual drawer, filter and sheet behaviors. The author can dismiss each and return to the preceding state.
4. **Given** a working local or test stand, **when** an author opens the catalog first from the documentation and then from Maxitor, **then** both routes offer the same entries, examples and interactions. A visitor opening the direct link in a fresh browser can try the examples immediately without registration, sign-in or organization selection.
5. **Given** a member and an administrator, **when** each opens the avatar menu on desktop and phone, **then** both can select “Design system” and see the same catalog without entering organization settings.
6. **Given** a signed-in user with real organization data and a visitor without an account, **when** they try the same example, **then** both see only sample content. Opening the example, changing a filter, moving through time and resetting it leave the session and real records unchanged.

### User Story 2 - Review a design against Maxitor (Priority P1)

The maintainer compares the catalog, a mockup and the corresponding running page. The reviewer can distinguish a stale drawing from a defect in the shared element.

**Why this priority** A private copy can look right at first and diverge as soon as the production control changes.

**Independent Test** Walk the [Notes mockup from #121](../084-notes-draft-published/mockup/index.html) and the corresponding production views on desktop and phone with equivalent data. Compare the shared controls in the catalog and record discrepancies.

**Acceptance Scenarios**

1. **Given** a named screen, **when** a reviewer explores every nested view and dialog, **then** shared controls have the same appearance, state transitions and keyboard behavior as their catalog entries.
2. **Given** a page with filters, actions and a comparison, **when** the reviewer changes mode or viewport, **then** the correct controls occupy their assigned positions and remain reachable. A change stepper never competes with a page action.
3. **Given** a missing change category or a collapsed tree, **when** the reviewer opens its filter or expands a branch, **then** the status retains its sign and the tree uses the same icons as the running application.
4. **Given** a discrepancy, **when** the reviewer checks the current implementation, **then** the record identifies the affected screens, the expected behavior and the evidence for correcting either the example or the shared control.

### User Story 3 - Add a missing element once (Priority P1)

An author working with a project skill describes the interaction a new screen needs. The skill finds a suitable element, suggests a composition or helps prepare an isolated proposal for the maintainer.

**Why this priority** The system must grow as plugins introduce new needs while keeping design decisions with the maintainer.

**Independent Test** Give an author two requests. One uses a different label on an existing control. The other requires a behavior the catalog lacks. Follow both through a review exercise using disposable examples.

**Acceptance Scenarios**

1. **Given** an approved control or composition fits, **when** an author requests it, **then** the skill points to the entry and its usage rules. A new label or different business data creates no duplicate.
2. **Given** a missing behavior, **when** the author proposes an element or variant, **then** the maintainer sees the unmet need, existing alternatives, proposed owner, interactive states and placement on both sizes before any consuming mockup uses it.
3. **Given** a pending or declined proposal, **when** an author tries to use it in a mockup or product, **then** the review identifies that use and prevents acceptance. The author can revise the proposal or reuse approved elements.
4. **Given** an approved component, **when** its catalog example, documentation or passing tests for the current implementation are missing, **then** the plugin mockup cannot use it yet.
5. **Given** the verified entry on the current feature branch, **when** the author uses it in the plugin mockup, **then** the maintainer reviews the screen separately within the same issue and pull request. A change to the approved behavior returns for review.

### User Story 4 - Catch drift before merging (Priority P2)

A reviewer uses the project review skill and the same checks available to authors. The reviewer can trace an error to an element, see where it occurs and verify the repair.

**Why this priority** The catalog remains useful as the core and plugins evolve independently.

**Independent Test** In a disposable change, substitute a private icon for a shared one and introduce an unregistered variant. Run each check separately, restore the approved version and compare the results.

**Acceptance Scenarios**

1. **Given** a known substitution or a stale generated example, **when** the checks run, **then** the report names the affected file or screen, the rule and the approved source. The change cannot pass while that violation remains.
2. **Given** a mismatch that needs visual judgment, **when** automated checks pass, **then** the reviewer still sees which states need inspection and whose decision is pending. An agent may document the maintainer’s explicit decision in chat. Only the maintainer can grant approval.
3. **Given** an unchanged, approved composition, **when** the reviewer reruns the same checks, **then** they accept reuse without demanding a new element.
4. **Given** approval of a desktop design, **when** the author adds a phone state or revises the desktop design, **then** the checks flag the uncovered state or changed revision until the maintainer approves it in chat and the author updates the specification. Adding a phone state preserves the unchanged desktop approval. A shared design change reopens every affected state and size.

### Edge Cases

- A generated standalone example differs from its source. Updating the source and regenerating the example must restore agreement. A local hand edit must remain detectable.
- A screen contains only a subset of a filter’s categories. The missing choices retain their signs and the current behavior for unavailable options.
- A long label, an open phone keyboard or a nested sheet reduces the available space. The user can reach every action, read the full label and return without losing the selection.
- An embedded diagram appears beside another view. Moving or zooming one canvas must leave the other view and the surrounding frame unchanged.
- An old mockup shows a retired control. The reviewer records the replacement and checks the corresponding active screen before updating the example.
- Two proposals cover the same need. The reviewer resolves them to one shared entry or documents the distinct behavior that warrants a variant.

## Requirements

### Functional Requirements

- **FR-001** The team MUST inventory the production frame, time controls, [panel](../../packages/maxitor-panel/README.md), [visual foundations](../../packages/maxitor-tokens/README.md) and graph viewer, including the host and the [shared diagrams from #145](../092-shared-diagrams/spec.md). Record the inventory and verified differences in [#123](https://github.com/bystrovmaxim/gnomon/issues/123). Use the current running product as the baseline and verify older reports before proposing a change.
- **FR-002** Authors MUST have one interactive catalog available locally and on the test stand through both a direct link from the documentation and a “Design system” entry in Maxitor’s avatar menu. The menu entry MUST be available to every signed-in user on desktop and phone, regardless of organization role. Anyone MUST be able to open the direct link and use the catalog without registration, sign-in, organization membership or plugin installation. Each entry MUST use the same production element and styling as its consumers and expose all supported states. Both entry points MUST use demonstration data only. Examples MUST neither read nor modify real user or organization data, even when a session is active.
- **FR-003** Each entry MUST give its production name, location, owner, purpose, permitted uses, states, interaction rules and desktop and phone examples. Shared elements appear once with their supported variants. The guide in `docs/design-system/` MUST link each of the following six groups to its examples.

| Group | Minimum coverage |
| --- | --- |
| Visual foundations | Colors, people and kind palettes, text sizes, spacing, radii, shadows and stacking order |
| Application frame | Organization, breadcrumbs, current moment, presence, tree nodes, header, footer and phone drawer |
| Time and comparison | Now, previous and next, timeline bars and milestones, One, Diff, Side by side, change count, list and navigation |
| Page controls | Canvas, choice, text and range filters, date pickers, status, person and domain markers, layers, zoom, page sections, actions, dialogs, phone sheets and empty states |
| Content | Cards, headings, tools, lists, tables, warnings, change signs, deleted and struck-through content |
| Placement | The core owns the top row. The page places filters at upper left, its toolbar at lower left and actions at upper right. Change navigation takes the upper right only when actions are absent. Show the phone arrangement for each. |

- **FR-004** The inventory MUST include the distinctive controls of the graph map, entity relationships, use cases, lifecycles and events. Shared controls MUST refer back to the same entry across all five views. Running examples MUST cover both the standalone viewer and the plugin panel wherever their controls or behavior differ. Show shared behavior once. Include the viewer’s explanation of why a filter hides elements and its action to reveal them.
- **FR-005** The maintainer MUST approve the interactive desktop and phone mockups before implementation and accept the resulting catalog on both sizes. The maintainer gives explicit approval in chat. The author MUST record each decision in the feature specification, identifying the component or screen, its design revision, the approved states and screen sizes. Each state and screen size retains its own approval until its design changes. One chat decision may cover several states and sizes. Compare the same elements on a real Notes page at matching sizes and states. Record the review for each named view, including nested frames, dialogs, phone sheets, keyboard focus, long content and applicable empty, loading, error, denied and read-only states.
- **FR-006** Shared icons, change marks and filter signs MUST use their production sources. Generated examples MUST agree with those sources. Every content example MUST use the production canvas, including foundations, cards, tables, notices and empty states. Keep the frame, controls and dialogs outside the moving content. A drawing that already owns its camera MUST keep its one native canvas. Each canvas MUST show exactly one moving field of dots. The frame MUST keep its fallback background while there is no content surface. Styles from sign-in, the frame, timeline, panel and diagrams MUST stay within their intended scope.
- **FR-007** The team MUST check each confirmed discrepancy against its original context, correct it once at its source and verify the affected consumers. Review the complete Notes mockup from #121 and update its stale views. Preserve existing behavior outside confirmed differences. The maintainer must approve a change to an agreed design before it reaches production.
- **FR-008** This issue MUST deliver a versioned amendment to the [constitution](../../.specify/memory/constitution.md) through the established amendment process with the maintainer’s explicit authorization. The rule MUST require reuse of approved elements, admission of missing ones before use and evidence of compliance for changes to mockups and production interfaces. Keep the principle general. The design guide owns the specific examples and placement decisions.
- **FR-009** The project MUST provide skills for authoring and reviewing Maxitor interfaces. Extend existing skills or add project skills where coverage is missing. Starting a relevant design, implementation or review task MUST surface the matching guidance even when the author did not name the skill. An author starting a new screen or changing one MUST be directed to the approved entries before drawing or implementing it. A reviewer MUST be able to check the same rules without relying on the author’s conversation or local setup.
- **FR-010** The skills MUST cover the full path from specifying a screen through review of the running result. The specification identifies the screens. Planning maps them to catalog entries and gaps. Tasks include approval and checks. Implementation uses the approved sources, and review records evidence for both sizes. All supported project workflows MUST refer to the same rules. A contributor working without an agent MUST have the same instructions and checks.
- **FR-011** Before adding an element, authors MUST try existing entries, supported variants and compositions. For an unmet need, present an isolated candidate with its owner, behavior, states, placement, examples and reason for extending the system. The skill MUST keep the addition and the consuming screen in the same issue and pull request. After the maintainer approves the isolated design, add the shared element, its working catalog example, documentation and tests. The first catalog may run the registered example in isolation before its own screen exists. The plugin mockup may use the entry as soon as these checks pass on the feature branch, without waiting for a separate release or merge. Changes to the implementation, example or tests require fresh test results. The maintainer MUST approve the screen separately before its implementation.
- **FR-012** A change to an existing element MUST identify affected consumers, update examples and usage rules together and verify previous supported behavior. A replacement MUST identify what supersedes the earlier element and remove obsolete active alternatives. A screen-specific arrangement of approved parts may stay local.
- **FR-013** Local and pull request checks MUST work even if no skill ran. They MUST reject stale shared assets, known private substitutes, new shared controls without catalog entries and missing, stale or incomplete approval records. Check the recorded design revision, states and sizes against the current design. The checks do not read chat or authenticate the decision. Diagnostics MUST identify the affected use, rule and remedy. Visual judgments MUST remain explicit review items. Automated success MUST never grant design approval.
- **FR-014** The guide MUST explain how to choose, extend, review and verify controls, including when a screen calls for a composition, a variant or a new element. Include worked examples of reuse, a missing element and a rejected substitution. Document the design review expected for Backbone, Landscape, Container Graphs and Graph Preview, preserving the [division of responsibilities](../../docs/plugins/responsibilities.md).

### Key Entities

- **Catalog entry** — one shared visual rule or element, its owner, supported variants, examples, usage and placement.
- **Proposal** — an unmet need, alternatives examined, a reviewable candidate, the maintainer’s decision and the resulting entry if accepted.
- **Review record** — the entry in the feature specification identifying the reviewed component or screen, design revision, states, sizes and the maintainer’s decision. It distinguishes that decision from automated results, discrepancies, corrections and outstanding decisions.

## Success Criteria

### Measurable Outcomes

- **SC-001** Every inventoried element has exactly one primary entry. All six groups and all five diagram families are covered. A reviewer can locate every element by its production name, identify its owner and exercise all recorded states. On desktop and phone, verify that both a member and an administrator can reach the same catalog from the avatar menu and the documentation locally and on the test stand. In a fresh browser without a Maxitor account, open the documentation link and interact with the examples without an access prompt. Verify that examples use only demonstration data in both signed-out and signed-in sessions and leave sessions and real records unchanged. In a release build, sign-in, a regular workspace and the catalog index load no diagram samples or layout workers before a diagram is requested.
- **SC-002** For every shared element in the Notes comparison, the catalog and running page agree at matching desktop and phone sizes on appearance, placement, interaction and available actions. Verify every applicable state and size on the build under review, including phone variants of the named screens. Document each inapplicable combination. The full #121 walkthrough leaves zero unexplained differences or inaccessible controls.
- **SC-003** A reviewer verifies all change signs, tree marks, canvas backgrounds and style boundaries. A deliberate stale icon, incorrect missing-status sign, doubled dot field and leaking style each fail their applicable check or visual comparison. Restoring each example clears that finding.
- **SC-004** In independent authoring and review exercises, a new label reuses an existing control, a missing behavior produces an isolated proposal and an unapproved proposal cannot pass review. Within one issue and pull request, demonstrate that first use in a plugin mockup follows component approval, catalog inclusion, documentation and passing tests. Verify separate screen approval before implementation and reuse the same definition in two screens.
- **SC-005** The amended constitution, project skills and guide give the same answer for each exercise. In each supported workflow separate ordinary requests to design a page, implement its approved design and review the result each bring up the appropriate guidance. In a clean checkout the reviewer can identify each decision and its scope from the specification. Removing the record, changing the design or adding an uncovered state must each fail the review check. A current record covering all required states must pass it. Both local and pull request checks reject each deliberately introduced machine-detectable violation from FR-013 and accept the corrected examples.
- **SC-006** Before completion, the maintainer has reviewed the desktop and phone catalog, every confirmed in-scope discrepancy has been corrected and checked, and all four future plugin reviews have documented instructions. No outstanding design decision is reported as approved.

## Assumptions

- The reference is the current Maxitor release on the selected branch. Existing approved mockups supply scenarios. Archived copies are historical evidence. The inventory will establish which differences still exist.
- The initial catalog documents existing production elements. Its own first review may use those elements directly. A genuinely new design follows the isolated proposal path even during this first review.
- This feature covers shared visual elements and their use in first-party interfaces and mockups. Plugin business data, diagram algorithms, a wholesale redesign, implementation of future plugins and deployment to a production server are outside its scope.
- The maintainer has required the governance change. Its wording, the catalog layout and any new visual element require separate approval. This draft grants none of those approvals.

## Previous mockup review

The initial mockups were superseded when the maintainer requested that every content example use the production canvas. The decisions below preserve the review history.

On 2026-12-30 the maintainer explicitly approved the catalog and account menu mockups in chat for all 65 [state and viewport pairs](mockup/scenarios.json), including access before organization selection. This decision covers the interactive previews at both sizes. Running acceptance is separate.

```json
[
  {"subject": "account", "stage": "screen", "stateId": "admin", "viewport": "desktop", "revision": "ba547efacf7361f573beadca94f21ceaa070b787a1b688622ef6d8634d88ca0b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "admin", "viewport": "phone", "revision": "7d069d18a1fbe5ac2cedd9cfc329062c2bce57f56e3bf6df10e6139f0b0c58bc", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "choose", "viewport": "desktop", "revision": "31e4c851320854846f3c9c3b5c674c139991c02a4f7359732435f597c9dbd008", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "choose", "viewport": "phone", "revision": "e2b2490f00551f49affdad4bf2cc291471b430a90825763f0278d08bff65d026", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "many", "viewport": "desktop", "revision": "887c36d48b363a8bc3950fdc2b7be85671dcb4a10972158ace3a73d37dab8f37", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "many", "viewport": "phone", "revision": "8a49b665c5d8a093b99e56f2e2ffc78b3c3bb4d0f44a5bc1f924f9a5305a7ec8", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "member", "viewport": "desktop", "revision": "df6a7099ebb1b9bf50cc27713b051cb779fb4d0f198a7e9d1fc95240ced70033", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "member", "viewport": "phone", "revision": "b50e503bf6e8e31cca324b11418b0d99790212fc7b64ac88a11c6b5e05c66961", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "new", "viewport": "desktop", "revision": "429600b120805669c87ee963a60511ec1b4f20e9791418ba8e3843c2058edd59", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "new", "viewport": "phone", "revision": "9b09ee4434465cee56d1b00d2eb0ea72872e2fb3a1603bdb88700ef0a9848a25", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "compare", "viewport": "desktop", "revision": "9744c6984e0f979d0d133b7bde08e1f3641efa841b2735264bcf37df0347380e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "compare", "viewport": "phone", "revision": "80c7f5f187bf6eb1d6b95f74971adf4ebfefff3980faf76387f4de61dcb6f31f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "date", "viewport": "desktop", "revision": "a7b919da4bb226044fc4ff7f50b392f2e6ea09c188d8e7afbbecb00582b247a9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "date", "viewport": "phone", "revision": "bb7e12df95b7c8d157fb6277347f25b4cf5f06cf4bf9fda9c12a782f9a12270b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "denied", "viewport": "desktop", "revision": "1d049c5376b79e315fa2e93c789ca769d3c8850eb99f821892f7f35bd195c5b2", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "denied", "viewport": "phone", "revision": "3cf1b5d627b5bf094c6badb76a56df12d04060882faaa763e3126fc0439a6f32", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "dialog", "viewport": "desktop", "revision": "c9d928abae5dddacd8893d0b61b39b034621ca9580b1f924be5decdb3c08e959", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "dialog", "viewport": "phone", "revision": "092dbf76d4edbda223c5318a22ecf5b3ff82d1e60d72000fdf2587c69ce4fbbb", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "drawer", "viewport": "phone", "revision": "f68e3dd8f4158b20fa3fd8c4d68c8e174dc41de14bc19ca86ddb4ac47fd1e934", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "erd", "viewport": "desktop", "revision": "44fb2261e59735decbeb555f201b891454accb1c3fd9694283568d3ed86cf6c2", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "erd", "viewport": "phone", "revision": "c69e10116191960597b7111376d285814769b9f12b7a409c470fadd77da8d081", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "error", "viewport": "desktop", "revision": "b1893bad15eeabba9360cb93ba10390933738ae940150b4eda5d8ba587f5a6da", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "error", "viewport": "phone", "revision": "8d098ed7c7aacc8872bb896f768caa472ee9e2e3685236cf0c85be686a759d58", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "events", "viewport": "desktop", "revision": "50790073c157b9470cc6332dcb3a29cd4bc38d49c4f31c8f3f8acc0fabc0b7c3", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "events", "viewport": "phone", "revision": "d85c440b7038aec6e271a17eb84329c7f1e073c63067b662e11840a790770d8c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter", "viewport": "desktop", "revision": "798b183dc7d7664f2a6e763b41cb258eb1817d08db868e5cdd20ba392ac20894", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter", "viewport": "phone", "revision": "9307812d0af11099e68987a492ed9e9eafb0fc4fbea0165f364aa8aa065ccecd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter-empty", "viewport": "desktop", "revision": "37fba9168d4175f2f15bf41c5ffefdb4b53963078ab801ff934e6dbc2c8055aa", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter-empty", "viewport": "phone", "revision": "59d69d9d6b4dcf7a9b4d75efed7e86efdc54eb8c8e0e3fe5f8093de5f17e5fa0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "lifecycles", "viewport": "desktop", "revision": "28894f1a30eae03066d8423e7e3df8fb853986ae60e38c00a45393d3a541ddd9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "lifecycles", "viewport": "phone", "revision": "d6d14ff58749b7d45aba152e7c02acd0f42a255e9ffce1aa3ccb8c6c14166820", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "loading", "viewport": "desktop", "revision": "b82e060fc7da9d5e584a6e7d811d40f1f1f6c5b82f795f368f25897264477b2b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "loading", "viewport": "phone", "revision": "7ceae72e261b5efd3a3446e2e064a172c39aaa5e44a8ed99e878dc8c8801ddc6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "long", "viewport": "desktop", "revision": "8aa62f404c0ae94bcc4752613e2a7cc45cf5738015d0b39e8547e9a91430e301", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "long", "viewport": "phone", "revision": "7d935e1a77c8ed0995f7b7bd21979e2dcdd9da914072652a3f0e1bcc2afb337c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "map", "viewport": "desktop", "revision": "cbda4ed919dc582817b4486e4f937bf6df6269184a8f6d911965274aae74c327", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "map", "viewport": "phone", "revision": "18545758308d0790cbc308b04bca8e426ffdf63fb1f4a5429a4c4d7f9df3ec5a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "no-results", "viewport": "desktop", "revision": "9a1a8450e79ae3f55b18e5e675e5498fe24239ad2ccb188bd59ebb9ac0353252", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "no-results", "viewport": "phone", "revision": "2210c1453aed6fff610ac4821bb2f7f23ef1860ab87ebf03a12a49ab0fca7e1c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "palette", "viewport": "desktop", "revision": "3ed2695421c8ee4e955732155c945ab578387ef4f0f395c21c8e62145c97d0cc", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "palette", "viewport": "phone", "revision": "6447cf1a39dc6c55965426f1b6257b9c97f57291b0f29dfd0ea22ae8c8cdc9bd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "placement", "viewport": "desktop", "revision": "07a1b936a3b4c8e815c16e66f823d829f594bc8e63c343bd878778987bacb757", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "placement", "viewport": "phone", "revision": "e183fd52b3646acbacb2a57b54ec624d8bbff1ce55f4b54407bc636fe8d7f8c2", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "readonly", "viewport": "desktop", "revision": "0f4a449070805c85eb21e263b2fe4c2c0f7fca97d2083b56292a118bdc536ffd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "readonly", "viewport": "phone", "revision": "00167582db817e22b0ea51fdfc5a979431094ff150e797815d8b2996b2b4c44f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "room", "viewport": "desktop", "revision": "59daf175e85d39557dc8422cbe2948819c8effc5f12c392ebae621b30ea10cef", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "room", "viewport": "phone", "revision": "0f1108226b20a1b79a891072ca858f6c03b829fc085a620d95b35cc729a593ca", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "scale", "viewport": "desktop", "revision": "5f77d352a88279c9cc3d2d0e001b4631b7aedd8bdd26d300733e35ecc73b7ea1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "scale", "viewport": "phone", "revision": "4fc526d1505613ee020d9bca97c39c543a06b36e8d66e64ee38d6c995c983e4a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "search", "viewport": "desktop", "revision": "321f61a3dbdd20c5065e8a8fa918309d152c5def2cd9740eb2b71521290d2878", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "search", "viewport": "phone", "revision": "264d6b8de104816b939d4136baca4dfe1bc91f32fff65e1ee9c78442b8165661", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "side", "viewport": "desktop", "revision": "7992ec906fe380b72c9e9e19af5a40dd18c95650daa4c5b0b6458efc0a3d2c6a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "side", "viewport": "phone", "revision": "082731287826b25d32916c91be69e5eb5575e122859c56e869a2db185f87d05b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "tree", "viewport": "desktop", "revision": "a0a0006bc9e513ecd80085b81508b0c3866f38978ce3e07f11f5a41868309062", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "tree", "viewport": "phone", "revision": "97bc5f1f339ef62bfaa9e3c69e7d71fd0652f678bf934c4d156b71115ce7d00a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "type", "viewport": "desktop", "revision": "5bb7b31ce243c8297be85b5f87da1dcf548563f63af02605a364c52ea2e1d994", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "type", "viewport": "phone", "revision": "02cab3b95a030a795f58d375baf61938b4b958ef44a5db8c87096bc675899c9f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "use-cases", "viewport": "desktop", "revision": "e3393ab421ef869b0b475a5746bfbdd8a2bd7e3af2fc2b739df3b702943552a5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "use-cases", "viewport": "phone", "revision": "dc6a26ab6b0eecd1bd461c017d7172739e8b0de5242ad80b9ce32fae6eabb6d8", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "versions", "viewport": "desktop", "revision": "2b63f3175468b6f67fb7c1670447260c3583f0b52998decac8e6dd024dfb4fd4", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "versions", "viewport": "phone", "revision": "12301dbea897dcf1dc116a267e3892f0bb7a67a96fc7eefc3dd638e04c31d9c5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "viewer", "viewport": "desktop", "revision": "29b82d209ed42d75c269fb1aa80b18941064501fa749a8361cb9f5bf4edf9e23", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "viewer", "viewport": "phone", "revision": "47935fc1194eee988585e39c3b3350d5c3f83f0b393a0b8f56e2732212c796df", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "warning", "viewport": "desktop", "revision": "44655b23d0907966baadb5267accfdf6eb2b1e0fdbde0c28db8b82e7be361aaf", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "warning", "viewport": "phone", "revision": "963fdfbefefa53dcd66d03f23e0217abca6d96afdbc04f2a50a40ef29b8f00a9", "decision": "approved", "date": "2026-12-30"}
]
```

## Phase 2 review history

On 2026-12-30 the maintainer explicitly approved the updated catalog and account menu mockups in chat for all 65 [state and viewport pairs](mockup/scenarios.json). The revision places sample content on the production canvas and keeps controls and overlays in screen coordinates.

On 2026-12-30 the maintainer separately accepted the running catalog and account menu on desktop and phone for all 65 pairs in chat after reviewing the updated mockups. The Notes comparison and corrections to shared controls remain in phase 3.

```json
[
  {"subject": "account", "stage": "screen", "stateId": "admin", "viewport": "desktop", "revision": "61f242002f248f2eaccbda10037d7810a2006d9a8a51c203a79602a3df93dbc4", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "admin", "viewport": "phone", "revision": "c7eaa4af05b4054cadec5d0bca92d00417cd10061bbbd69e6c34945ed3baa5fb", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "choose", "viewport": "desktop", "revision": "70f6b8e51d844330bbde0d9ccbc4a2b1fe1917326007cda58e35e0810c727843", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "choose", "viewport": "phone", "revision": "10e66590855a491d6973eb8da9837d117a5ebc9b3ce27ed76ef53f60d5bb1312", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "many", "viewport": "desktop", "revision": "8147160e523527b4ca8928337055550cc131d126c505c3e7d693ec98b7e70637", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "many", "viewport": "phone", "revision": "5f5029141de86d0fdbe5cfe5b6f6de7d39ba3f78b32261629a8b25dea0d3c3aa", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "member", "viewport": "desktop", "revision": "990b0854fb3026d9665937cfb0a8ac00d265c0f315267737036903e0c8341e80", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "member", "viewport": "phone", "revision": "3378018fa8f6438a05fb3c6fa3dd9fb71cce95f47130d43b48fd881882e666c0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "new", "viewport": "desktop", "revision": "fea34a892670c45683622f2ffe99efb9979481d2cb48051144447db2a47bcbf8", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "new", "viewport": "phone", "revision": "bfe44f61e2c0a26ea813052f4f05553efa620c71a093265a059f50e8eb91a5d9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "compare", "viewport": "desktop", "revision": "77ccc1fc68874c87ec4345ca5aee5931945c55a307d814e61028ddaa4b429eb9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "compare", "viewport": "phone", "revision": "98f6e797040e581773353d6dfb9b4481b803d650a264db104d04b9b20a6103ff", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "date", "viewport": "desktop", "revision": "15679583ef11ba066d08d092903886f175dbc47fd18eb880ea8219fa75fd9cba", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "date", "viewport": "phone", "revision": "834c854b3d1467104a0b1ebda5371320d4d8095352ae8ff028abcd334cff37b9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "denied", "viewport": "desktop", "revision": "9a89583afb39af79bffbf905fa92a1a720495fc4b757daa96221d3da7c7dde6b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "denied", "viewport": "phone", "revision": "dda0562859f10fa791f58d8898678bf6311f04628c8a7ff1339ee599662dc665", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "dialog", "viewport": "desktop", "revision": "d0ee365a57e259d1558b1e1ca7484929329a7737dd8262b6d7ac2a27f8c099ed", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "dialog", "viewport": "phone", "revision": "526f5d6e9983b31ea6cd925906f5b8b8643fa23a01d8aae079fadfdb7044c0f9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "drawer", "viewport": "phone", "revision": "c44d079f3a9740fc58685b34f070e27800bf3e19062dd8f8e9c526ff8834212b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "erd", "viewport": "desktop", "revision": "092675f8a7a245f3bbf4cbfb4f14444be774437fc024a71af86ddcf4ac2721f5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "erd", "viewport": "phone", "revision": "cc4491bfbdd728c162578df5becfa452c36f08f25ed264f095858b7dfc487c88", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "error", "viewport": "desktop", "revision": "39b69fc271546450bebd86c858412f1eb0aa6e23146b1b9afbe2b9855c46f43a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "error", "viewport": "phone", "revision": "5b3155ce897d42277f9f9ec07d58ca0efb68d0a10924ac4d583d36b15f993a64", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "events", "viewport": "desktop", "revision": "876f8d8ec93159951b807c1273e8afeabcd75ae78843a05670b538bc813c2c61", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "events", "viewport": "phone", "revision": "ad22fba1e06a46198a4a309b02e7abe1fa71247a113f65078f594a41d10dc4d9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter", "viewport": "desktop", "revision": "942130d5c1d87be9af0886c7f750d1e38ce5303a3333ad3094420ed5b6d51638", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter", "viewport": "phone", "revision": "5c328ac6253cfde9ab9c6bc3a2d5ad8f8d32817d5d231c2766009f5973de6440", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter-empty", "viewport": "desktop", "revision": "c9e87628fc705cbdaf4f469a3879c3a16f3e8e8cae6ff37233007f1881468cef", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter-empty", "viewport": "phone", "revision": "85ac95d336741705ac5e47065fde47412d4fe6cb4961131f8cdca0bb73ff07aa", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "lifecycles", "viewport": "desktop", "revision": "a703867eee574f35fee62a207e2a5358e6cdcca66dbafc914a73b0f3a272400a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "lifecycles", "viewport": "phone", "revision": "ed93792da469115d314394a778f97f143d0386fb0aa140a33c7a8290ae09f21c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "loading", "viewport": "desktop", "revision": "71d2072af699906b867c19a40b68a8a286d720018e27e036cb82fdd3502c087b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "loading", "viewport": "phone", "revision": "afe834cadaaa770e6475defc2627e0295981255df9d9eaee657718aa6d009463", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "long", "viewport": "desktop", "revision": "ffe44b09ac6652fc2f59b38c85b840843b44e708afcf4616d907c6e4a0093b0e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "long", "viewport": "phone", "revision": "378a0d2ae8e2177c3245ab6954c37d451ae5572498e69934d65d30e9be6ade52", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "map", "viewport": "desktop", "revision": "28e59e8e899a8ce90362096a917fb461f9ee21da68a51eab791585777641570a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "map", "viewport": "phone", "revision": "b8922eac5a3bd1c4ca4a80b1f72773bd313601b31300b1de79f7812a38ede31a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "no-results", "viewport": "desktop", "revision": "29c1146e0305880b2f1c8d471974cae3b9ea454c2d28bc53065c2d959c96cd36", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "no-results", "viewport": "phone", "revision": "0d8be5cd43cb96631ece51dfed0f677d3d258aed1cb495c60c32d4de117d0510", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "palette", "viewport": "desktop", "revision": "074efcf55453c2be8142a918b9f20e8372af0fad293d711df2f4dd03dedf15c7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "palette", "viewport": "phone", "revision": "c6e1602d51ab0d3ef364624ea422f34959e702894b2c9588b0ce73ca9c6a0186", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "placement", "viewport": "desktop", "revision": "0676c306570908c6cdf188637b3571d257c8706e643f245e102c061d7245bd94", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "placement", "viewport": "phone", "revision": "3e30b769850cbd376b498b575234572176bd4c0b57227a18d6f8217c4201bc7e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "readonly", "viewport": "desktop", "revision": "aadad0089a1f60db5bcea107d094c230b18b0be6412ff1b4f5a0e3679185f0dd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "readonly", "viewport": "phone", "revision": "de32fc0b8940297f19ba906aa9313ab2242e42245a88edf0a4b919b7802fddff", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "room", "viewport": "desktop", "revision": "85c3110db5b6ee5bce16b384b2810481eadc0050eb5b76eb33a0465326f3f328", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "room", "viewport": "phone", "revision": "e7b6d2bb75529b530281c40388dc6bb504d8cee085e4403bc72ae3d8dfb5d9ce", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "scale", "viewport": "desktop", "revision": "ae6690fb22a86887d46c780d8f5892151429b17268c5e322ec7ae91fa8bd097f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "scale", "viewport": "phone", "revision": "e1d3c9d85de336aa51063c54f31b707463dda18ec16a4ca4c63206b946bf66fc", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "search", "viewport": "desktop", "revision": "86cc9ef0cc30d96235bb154168b4e099237f76fc23b9b3f1b1161be5f8679717", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "search", "viewport": "phone", "revision": "2aa7e77c1362e85caa8c2f9f54dcf3830a82c088855852a7f945e51ac2b7246d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "side", "viewport": "desktop", "revision": "f2d656768ab2fdc3f1cdfd0b4946168a0f8aecdbf00089aa299aebff96132ffb", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "side", "viewport": "phone", "revision": "967bc1182882c47aef73d624c27b68d196641f61bedc469e5ef42dc4e4be2323", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "tree", "viewport": "desktop", "revision": "bd50033aaf6828a3b40113ca0e8ba5de5e867d26edf2a880a2753db9db86112f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "tree", "viewport": "phone", "revision": "240f77790eb95ff3c021ead252548326f1b9f2aca30d76986db4b42950b0537d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "type", "viewport": "desktop", "revision": "7e8a8fc444c561765e12d8e88d2dc18b7d4b71bec670f67ed00c913abc3b073d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "type", "viewport": "phone", "revision": "09604a3d06d41bde41ee385764ad190b67147e025a1afe629847399f9fbd8e9f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "use-cases", "viewport": "desktop", "revision": "3ed0f1aeb835470f738954efa19b3e7856a04adea88c929e7938971ddae34ab3", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "use-cases", "viewport": "phone", "revision": "b947573bc6540a4983ab531174dc380f3e82d6ab3092d085e19faaeae3a97507", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "versions", "viewport": "desktop", "revision": "394f93d0d81a8cdf915e0108a361407af6781983721c3e3d0f8e313dddb87838", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "versions", "viewport": "phone", "revision": "e53da49772e077ac70de7b359fd4f8a7931aeffd39628d7076e0d0ad13e78fee", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "viewer", "viewport": "desktop", "revision": "5094c3d073aa3ac8cdfcb821914abfbd31344c5eafad8dcc65d8f2ee2a98fafb", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "viewer", "viewport": "phone", "revision": "3d84393121cdce61daca50559dca4c33580af734457151183a9c1046fec83b9b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "warning", "viewport": "desktop", "revision": "c32cc6b5383df94a60b198ef0590513e0cba94287f62cc613fc0e82b40f0a12a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "warning", "viewport": "phone", "revision": "18341c433b79c45f2abd000102bd887f6200e3ada8e6bc6e19e3943cb72d0766", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "admin", "viewport": "desktop", "revision": "122e9841a067a2e1e214f93a9206e7301a56ffbc75e94f16ea41ef223689ce0b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "admin", "viewport": "phone", "revision": "55d9ccd9602cfcbceb08ca0afcb1ae80564aabd7f52064124ee52fb2de8f8b1c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "choose", "viewport": "desktop", "revision": "92eea6d373fcfcf7146294c8d7e13c0071595c4cf5331e7c2f2d702d8d1fb5f3", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "choose", "viewport": "phone", "revision": "b18be4dd757e051cfeb6d65cb069baf4671c9727a53e8d74306eab8b1480225c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "many", "viewport": "desktop", "revision": "42a0119a7385580b543b54448a7f5c60c68fde6bd53be4ee0e964ec54b8f8ffa", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "many", "viewport": "phone", "revision": "54c89e3e3fbab867356b18928644753eb9d499a03c26b6c2f45efbe47dba2ace", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "member", "viewport": "desktop", "revision": "f1c3ab574e17d46067e9c9479b520d4972b795554cbc93a6efad354966446dd0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "member", "viewport": "phone", "revision": "de0a84c4b543da5688621b7631c8af713fd533514d05fc5958c045e1b74c889e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "new", "viewport": "desktop", "revision": "128d85af4267884aaafe7366483e4ad3f75e5289424a2ffca025e55a916c54dc", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "new", "viewport": "phone", "revision": "ca2acb2ba13568eb090374e375f3dffd26735d12d3635c83b36e7582f1487013", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "compare", "viewport": "desktop", "revision": "911edda0b2d1b57524de33e57f35934c8473b5a74c8a0a1f7887e44d2f2efe5b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "compare", "viewport": "phone", "revision": "e4bd76db6b83837c3af76f14b0fb03b89ac4e4e05b76f766a1d58011ff22cfbc", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "date", "viewport": "desktop", "revision": "df380f15037ad54f57806eefc84fe9b6f2c1acdb8d620a630712b118146ac127", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "date", "viewport": "phone", "revision": "b672855104e12a66aeeaec7bf09b401a6896420ecf6e8de319b6f22c72f22760", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "denied", "viewport": "desktop", "revision": "3a000ab5b17eeb6c04439bec77d703bc78bda5e3455dcddfee294cfa3eb041de", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "denied", "viewport": "phone", "revision": "e104be6c386f695d6da17de000619261c7ae0601a5a48620bde0bc5e8a2dd4ef", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "dialog", "viewport": "desktop", "revision": "f84facbfae9b00778e1958da956e98747293b245804073bb040c157b49bc9284", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "dialog", "viewport": "phone", "revision": "aa15f037a8fea623b1c2c19892425424aa9daa5589c885033cec7abf0e6b9fe7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "drawer", "viewport": "phone", "revision": "b9c8090944575426a15bae4c3a5a6ba21beecfd6682dd56c7593b7901bacb2b2", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "erd", "viewport": "desktop", "revision": "9c7547934af8094a5de27d306b6244843efe57b3af264c8cde2563c290445f68", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "erd", "viewport": "phone", "revision": "c5f02b0f66fa7a22766a3e6a17398d126daa6f963eb853f2c3d9f4a3ecbed1d4", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "error", "viewport": "desktop", "revision": "5c5885e9f6e95687f215018d7e1ddaae8bd4e89b2d29de1eb0346bb41b2ab99f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "error", "viewport": "phone", "revision": "612f89ab7f45b94d4d67b781072a45d197e20026dd3f6d36e5845e7ce2476a62", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "events", "viewport": "desktop", "revision": "15d8061b156779421dbfcd2400976a0b3e79be024b11cb55fe07be9513ff8cdd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "events", "viewport": "phone", "revision": "57161c2f0387181cddf4aa47881419ec5e179ac9495f7f09d137dcf070060db5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "filter", "viewport": "desktop", "revision": "151e89412d71379164d1df455bd14f5d4f4ef3062b84d2eb17101e211163f69b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "filter", "viewport": "phone", "revision": "c98093068e9139ca81afc0f4ac5a1653364f779135cf8af4ed212897d40ce2bd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "filter-empty", "viewport": "desktop", "revision": "50e1f5c4b3305c26d940fff964be2953b4e4d120d902409d8913ca7e84eb4112", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "filter-empty", "viewport": "phone", "revision": "ee92aff087feb5d369694a923bdbfebb4560a27d31f3d81d482bf173eb2cd0bb", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "lifecycles", "viewport": "desktop", "revision": "447d8ddfcbddd00f4e8c87c789b3939969de4ff2344b7ed45924fe2382483a79", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "lifecycles", "viewport": "phone", "revision": "5b0c2162b446471a42d930fbb517ba923556ac613dfac272a15e7902cfc73fdf", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "loading", "viewport": "desktop", "revision": "721b7376ecc852359298a37cce4ea48efa0061545a57a94f37bfeee5753d384c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "loading", "viewport": "phone", "revision": "e73a8e97fd4ca8dbeee0425a89acc59e1a474c04bbe3ade54aed589094d3bf7f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "long", "viewport": "desktop", "revision": "64d796b8768241ae3f10c68cd785e3a2daf43cb2ab9d953f034ee26f25955de6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "long", "viewport": "phone", "revision": "f91d2b191dc018529666fcabdeeed2bf574156a35ec05e66ca753f2083dd872f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "map", "viewport": "desktop", "revision": "e47af5cb548a0b19bd484c493ca53d5eccab12bdf09c9a5091a942a71622ef38", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "map", "viewport": "phone", "revision": "5060d5901f7e14edd3d6074d5171e783e1160e3b49011144c4c192459799ba4d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "no-results", "viewport": "desktop", "revision": "91fb914216d883e149b0f378cde23107cb121ac71c6d2db7eccb9df0862bd6e7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "no-results", "viewport": "phone", "revision": "8377a61b4621b6bdd0bd9da749f2ec203dacdf508fa306e59564098a6094a848", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "palette", "viewport": "desktop", "revision": "bdc4dc13c954cba17c8f2c6758f6f59654fc52a0d03c9f1b471e1bfbb53c99ca", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "palette", "viewport": "phone", "revision": "a65f7a5d4d5b49ce6e968a66a4ecb98324fea92af276fa1e7c8da2f3e6871db2", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "placement", "viewport": "desktop", "revision": "ef575bea1effb5be1d5dfcf2e8a7ba4c4e5b132fbecc64ba3ca95c941d5823f7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "placement", "viewport": "phone", "revision": "cea06f54d1cc001d1e54041cec218b9ad82efa213b11127fdc664cf7b38edd94", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "readonly", "viewport": "desktop", "revision": "576bc5180e1739f384ae04aa441807bb79018d28778a2776a08dc4caddc1e517", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "readonly", "viewport": "phone", "revision": "70255693a58e33f05472d1d6cd0513ba9fbd420c106727645cde38d958c37a5c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "room", "viewport": "desktop", "revision": "654c739dacdeaa8716e33f3133c27bd96fef22ddf16938ebaa45344c659fa2bc", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "room", "viewport": "phone", "revision": "a7cac68eaaa9ef6ce0831502ffdc9a5a172c74f3f531e4cd555eb8f86c76c0cd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "scale", "viewport": "desktop", "revision": "1dca56c4c2f7a811d82ba3e30a1a644843890f8efbf49895f29a2e61e081b84e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "scale", "viewport": "phone", "revision": "10e25814057d0743ac1b29ee52608c26a41d61edd8d4e47ebd05a25fe572434c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "search", "viewport": "desktop", "revision": "6cb0bb217ffade0f269808a2b815a56e893045c31d13c9ec7c637e310aba4161", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "search", "viewport": "phone", "revision": "c693b0335e4ac203c223fe11e3af9e16a6d6d1301034e0805ce61b2062fce6d6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "side", "viewport": "desktop", "revision": "69aa0e6930599cceeddf6ac01f5950ac0f8b3f26690a049cb5a6c7ca195946b5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "side", "viewport": "phone", "revision": "79251c8af05d6e43492788a6105abec29b0f7db7ea989ca204e435c2c0da0714", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "tree", "viewport": "desktop", "revision": "d0f812be45d64e6c8bdcc2c193d0f4317be54a92365bf85656c9b12b7584f152", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "tree", "viewport": "phone", "revision": "f0fe1b0ab63c68b3dd4c92f712a54f1a8519e662a8598c8783ef251644ec74b0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "type", "viewport": "desktop", "revision": "d37099303b2148b9d0712722aae207bd23e0de01062c5afb537e23aac832c050", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "type", "viewport": "phone", "revision": "6ab44574d15346e1786b7e7c89d5fbbb9d598da40465aa2e353109b12d3bc900", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "use-cases", "viewport": "desktop", "revision": "4fcd2dc2a895c2e26ab8301ec19de3c6a7aaf6d3e1acd367ad57c1ad4cc0aab8", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "use-cases", "viewport": "phone", "revision": "a3f5e4057428e26b19c6a82cc1de6b42fd4907365d7dc35d5f663472d91b1e2c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "versions", "viewport": "desktop", "revision": "64413752427e8e44e1a4adebc061d6e8cc2a09963d59c2f691dd0b62a828e2de", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "versions", "viewport": "phone", "revision": "dea35d0c8d26861cf79a70a980fc452a21aa80177ed463c8f3030ebfbaf2c8b0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "viewer", "viewport": "desktop", "revision": "9f516c8766899cc9341cb52713164eb8ab04900170ceb3abc77ff20c45dc729e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "viewer", "viewport": "phone", "revision": "a4f3110fd6c993df4353897c71d0191612441a3b2839f3802e12ade634e18260", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "warning", "viewport": "desktop", "revision": "b6dd88cf23bfd2d8508c383ba44b6833244154d219d62f2fdf1cfba9f0f213af", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "warning", "viewport": "phone", "revision": "04dc42bbbc3a885401d94989d241ec4bbd397e0d9737aabefde9d0341fd67ec0", "decision": "approved", "date": "2026-12-30"}
]
```

## Phase 3 initial mockup review

On 2026-12-30 the maintainer explicitly approved the phase 3 mockups for all 135 state and viewport pairs in chat. The revision covers 69 [catalog and account pairs](mockup/scenarios.json) and 66 [Notes pairs](notes-scenarios.json). It includes camera-following dots, a readable Now label, focus return, the Draft State example and the corrected publication, comparison and filter behavior. The historical HTML uses date inputs. The installed plugin keeps the shared calendar. The earlier acceptance remains evidence for phase 2 only.

```json
[
  {"subject": "account", "stage": "screen", "stateId": "admin", "viewport": "desktop", "revision": "388ec2df7f74cb5477a092cb782fe936f154af98a1bb6c3ebfb6c43e1513ce25", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "admin", "viewport": "phone", "revision": "9ec7286291f3d80ee25944483005757a70ac98ec433e5179dfd0b7abb7d60126", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "choose", "viewport": "desktop", "revision": "50636ee78ae8c05f50faf2979e174d1f9972b2ba616c602f23c129669ce14097", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "choose", "viewport": "phone", "revision": "a8a283f282f33c9f257fea2b176451a95b98826a51dc906fe48186e6bd0dcf22", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "many", "viewport": "desktop", "revision": "cc65192ac785c0eedde2ef8506e3eee2153e3b955476b3de4599bee1216dd827", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "many", "viewport": "phone", "revision": "421619ecb16a5d9bfeba5ba27e7194c06f95b6f77a809f0603b8aeadd21a155b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "member", "viewport": "desktop", "revision": "79b699d06f880a1762f30658810242a49dcfdb5736ece141dc808aa074e589be", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "member", "viewport": "phone", "revision": "c4408e84a03588572d900fa7144f21068650e0e36cd9b059dedecafa3b3d8761", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "new", "viewport": "desktop", "revision": "d1e475d850e06628a32aeb101606248243994cdbef9ead10ca49b89685e3b3f8", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "new", "viewport": "phone", "revision": "b2e839a769ecd079bbd23aa0824f50eb93dfaecaf4d5547df558b74af176e6ac", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "compare", "viewport": "desktop", "revision": "15d0367e08605e7caa32c54eebe1cebde9e05c03378c4bdd4741b863dfbeb77c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "compare", "viewport": "phone", "revision": "f5bfb7f85d35b7d053075af735f4dd5d83e9afc3c3b2c3e2e08837ff2e5b5df8", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "date", "viewport": "desktop", "revision": "c6cee506b70abf5fdaacbafb3dbd349ea3e674c2faf83a6f5b02e3d7ac39033c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "date", "viewport": "phone", "revision": "182ef0fcff516ebd43f01277d9a4dd658f80b323e9e477abdee687ead6c2ee7d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "denied", "viewport": "desktop", "revision": "08541aeff0c752a2e0efadea81923fe39524d9a3ca0e0462d506087507fc3d96", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "denied", "viewport": "phone", "revision": "3193b42c1d14d5e721eed9347ef79e7c530443e332597b836358c8917a134a5f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "dialog", "viewport": "desktop", "revision": "aee7c1190c6220ed7f4e4f40b5f2a27500ffb9f173fe9371b44bdd623abcafa8", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "dialog", "viewport": "phone", "revision": "24b5a765e4cb5122a4bfe624fce50964f849ec1f6035803f1742e032412c8ff9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "draft", "viewport": "desktop", "revision": "fc642abfc70780926c5d045e721e5fe536a6852cd77d8ded6fa89bf4dd6ddbb7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "draft", "viewport": "phone", "revision": "1c6639d4d4901e36f0e490e8b78d4ca90747221c7d7a4efe2e0e30e331088f5e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "drawer", "viewport": "phone", "revision": "2744d781582f4f5f1cfba440befcdda5b336cb93826d3becebfc3b85847605aa", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "erd", "viewport": "desktop", "revision": "be349d5eaeec12fe1ebcbaaba41efac985fc3eb324428149db7da886c990d0e9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "erd", "viewport": "phone", "revision": "b86b8495cc178f0fcbaa8d033e147330e7987451717f731d1204d26a63a2064f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "error", "viewport": "desktop", "revision": "93973a66629b304ef4594c3d86e19d55aa9678be0b2eba1ebad9fc65f74eeb4b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "error", "viewport": "phone", "revision": "bf8e6b345871779a0c4b7e5777097360dbaaf098919c1ec94cfe0baa30284681", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "events", "viewport": "desktop", "revision": "888437fceb523f94ef469b668fb85791848380842722d2c438801ef02fd8f78f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "events", "viewport": "phone", "revision": "60618f7c856ce5da387458fa6ecf925b5ecd374a29970bc1b50bda18df709d82", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter", "viewport": "desktop", "revision": "7fae41bebac780424ec6c385534cd5bb70a32085957401df43033da57ece2311", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter", "viewport": "phone", "revision": "21d82e17b530254610140c19b31bdb1e3460c45581f582f8977f34ac5cdaec49", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter-empty", "viewport": "desktop", "revision": "ff1cd61bcbc7a77cfdc187830f0c2830a47d2f637c2d884ef815c15b115e9048", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter-empty", "viewport": "phone", "revision": "2d57c186cea7484bf5de65229b40ea01ee79250b23cd0d8526c9edbe8a738f1e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "lifecycles", "viewport": "desktop", "revision": "4a2a2331456f787b4db772426e4fc0da89640606e9ef5faf43d14f63446a4bba", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "lifecycles", "viewport": "phone", "revision": "c40cd32f31d1196b5c04d49abb82445ef1091d160945ea6ac783c1114a039ffa", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "loading", "viewport": "desktop", "revision": "189cda21c8ffd6ac1f2b0fe7efba76294a79323c505e78ac007b6c60b60d4fb1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "loading", "viewport": "phone", "revision": "73fdc7a9e341498747b8eefe28a2ca652e1dae1d9010ee2def55932b3d6a9328", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "long", "viewport": "desktop", "revision": "d3c04e4e3683555e3eb88c3ed3a70d50b3ecb9ac41e152d450b1444aa2314ff7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "long", "viewport": "phone", "revision": "a3b57fe7b6d15f72d29a98394aee38958c50a5ef9e2fb1ca0ba5adbb0ca48e17", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "map", "viewport": "desktop", "revision": "f9c534b924cb71810f9d98b0f093c63a9f3b5edb3484ff0a6fe29c28ec4214e5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "map", "viewport": "phone", "revision": "fb13f212f96e4a06028a8da89bc09a2507c75da79c967e898a24d5f47e5fe6f2", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "no-results", "viewport": "desktop", "revision": "ba62600bd1088273b5b6487a1127f0a3f522292223bbd73fc8a637e193f4b5c1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "no-results", "viewport": "phone", "revision": "45f131fe4560c4d161c01a345e3e729d9701aef5429690d7e4767c9ae65b5d98", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "palette", "viewport": "desktop", "revision": "d4da680f64b72fae5fa645ab7a9666aff3052133dd3ce2060cd625867ace2718", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "palette", "viewport": "phone", "revision": "1a190bd8be6209ee8d2d110400682e28cbd0a278adae42f38f533ea552b0d329", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "placement", "viewport": "desktop", "revision": "2b3b97c66dd4fb5d51dc67c8953b523693f98b5b3ec73e35b78438d2e7e987e1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "placement", "viewport": "phone", "revision": "b2c29b9f9f0e547d1830f5a72badd55baf924da83d5776637dbaf3f7b717cbe4", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "presence", "viewport": "desktop", "revision": "84ab1b23e0ab3394dba34fe81a665bc8a525f248e9937081961be397786732df", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "presence", "viewport": "phone", "revision": "4e1cb8e4550317629693b21aa598a24b8fc2322b382557769aac98ee11d33d53", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "readonly", "viewport": "desktop", "revision": "b4a6c4bb434cdc77ab076928b8a4ed2c99c3ca0b8226b3dce7499cf110be60a3", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "readonly", "viewport": "phone", "revision": "98418e041ac4d396c2bd0139d0a35f6cb09ccc557ce684688ed62bf023249bea", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "room", "viewport": "desktop", "revision": "80d3bbd98cc5e203423902949e5e3711a8849921f5edf22ac69e67ce3a18c903", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "room", "viewport": "phone", "revision": "57a55d7654095ab150b9f88e9c8abb5310b513e14a7a50a162d06b8749b79dc8", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "scale", "viewport": "desktop", "revision": "092d0741ac4c3540ab653b395190d5c11f94e06ca64ea7df603920baf5431832", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "scale", "viewport": "phone", "revision": "e9dc2085312da3795a05d5c3b330f78265937499a2ca9699dbbe95319b9cb5ec", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "search", "viewport": "desktop", "revision": "620e14c063ea13a596db2af09745fcee69682f9dc0a8ad913a0c90ce33a2e61d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "search", "viewport": "phone", "revision": "579edfb3413676f07f3c5f360374eee2a11c8c1029dfd3e710c3eee2da56c430", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "side", "viewport": "desktop", "revision": "77b929b3f685dfa7e0edcebf8084025ec85d7ee15a6306e11c89a8c4d32ef885", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "side", "viewport": "phone", "revision": "1a997f513881dd4084f39cc4b7db2383a2f5fac3ac5560b362a52fda9832cf1f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "tree", "viewport": "desktop", "revision": "4b320bd4079394f5a838d9ca46aefaaad14dd24cefa9b13af8eeff6de4150f7f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "tree", "viewport": "phone", "revision": "171f443f78a638282ef470e7ee4b5c2847069f6bb16e147b9e70eca6c3d0577f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "type", "viewport": "desktop", "revision": "779a58603501ddf20b3071a331bd4cbd84c1a44d50a95fd7058cd00edb7f0c9b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "type", "viewport": "phone", "revision": "804bf6bf21967946f26c78388b36847d4a71748528d03593aa5a3156912a39ce", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "use-cases", "viewport": "desktop", "revision": "e83c1627b3f5254ba65f19175946018f8318ffc945b56b94e6601da03b639b2c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "use-cases", "viewport": "phone", "revision": "2246e37bf562bcf5911017fbf28e28b5b97d26dfee3cc23dea310699257259f8", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "versions", "viewport": "desktop", "revision": "0b9ca3441349dce7a66c35836de76401856aa0ebdef8f862f368bf9a8f1f86de", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "versions", "viewport": "phone", "revision": "7fc2ba99b92d8b373a62740f42238ab7c95e16aca95cbc839ad97d1425e158bd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "viewer", "viewport": "desktop", "revision": "65e02b17279ac5b6f606663b8409e26351b03e20460cf154c0e69ddeb42a08ba", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "viewer", "viewport": "phone", "revision": "7895265873edf48a0125b0db1157113010221835c258a3a19b59055112289cda", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "warning", "viewport": "desktop", "revision": "7284af3787bf727162ebab307bbc9cee012c84ee0461543b77d2716c3db2b150", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "warning", "viewport": "phone", "revision": "c59239f8f703754e9f15c0571368526e3da8130264389d618c66fc7e66c931f0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.1", "viewport": "desktop", "revision": "f0612d6f90ddd579b46a39b992d906304df042803ecc057c16da0aedc37f9715", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.1", "viewport": "phone", "revision": "b7634b3554eeb38ae835383c44e107765248bd0c85297c6d02bb0ee7a86c8e97", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.2", "viewport": "desktop", "revision": "1edcd0d9a715697f40a42807cea73b64acc263e718cafe698c7b08526839ef4c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.2", "viewport": "phone", "revision": "309e2543edd2fc4df940ce341843bd209c97b12eacf9269eb47a460cf2b87fae", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.3", "viewport": "desktop", "revision": "acd2d715215e5d087cc3511f4c434d48d4f0db893a70257d5ba3082004305f94", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.3", "viewport": "phone", "revision": "fd5fe08c6a87d55720eb93057484994901e47b4ef23a8c815f58ee2f8e6c275b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.4", "viewport": "desktop", "revision": "2c5efb3ff44918a853ab0864a14909ac7518ff9641560bf21467293b0dbaba06", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.4", "viewport": "phone", "revision": "05be63271043801d9a28aeb7b7ea3bd5f1bb477717a487c037f7589bf00f9b4b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.5", "viewport": "desktop", "revision": "506c08f632f69d71084299761ee6e4995bc14661e67b02a79d82aacdf48c872b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.5", "viewport": "phone", "revision": "34f78aacdc93a847e1ffd8ffe53a4a540fc9c18b390c9b3dcf99c71e3c839347", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.6", "viewport": "desktop", "revision": "ca7db67da4b7aca77ff87bb64e0e0135428d76272478c289591b40ddb9b9501d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.6", "viewport": "phone", "revision": "910652f171b609a8bc1e609e43b8d504dcf36490f83d90082aaaae3673fd2dd6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.7", "viewport": "desktop", "revision": "2d88494db79d8a6956f29459dd58acf941fe9f3b07e397406d35ef54885f7268", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.7", "viewport": "phone", "revision": "aa7273fb23723c0d2efae342adcfaaedc9eb2403926293036fd5f1e96b1c7582", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.8", "viewport": "desktop", "revision": "12554f7a8256a0305d2c7b08a586142d6a780c6488118f2a8be2429b611d15b6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.8", "viewport": "phone", "revision": "27fbfc710257897a45ef14ac339ae5a9ef4491cb2738adc8405210622fe76aff", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.1", "viewport": "desktop", "revision": "b9258d41c9045f1ceecbea93560d891acdb271463938a38977adb6727769e2d7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.1", "viewport": "phone", "revision": "18dbbad22e162eece2f481b52b6757e9292638ef3b901500474a5a0304eb1b0e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.2", "viewport": "desktop", "revision": "24bd6f8bbef4f1c6d17ba813874db2c1842903cff53ce407de5c425667cfed04", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.2", "viewport": "phone", "revision": "d145798617d9c2c28874fc497e4a473f970506fa12a24f553bb5e2fc59c39a64", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.3", "viewport": "desktop", "revision": "81aadb8c794f51803adc289522d2fc30a3af2d4e23aa699a6f1f68936bd837fe", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.3", "viewport": "phone", "revision": "36f66754e733b5e7d1461d717123b69491f81b70b60bb173ec6af71553a025f3", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.4", "viewport": "desktop", "revision": "d91f9488438ec6bae7361153b0d2e3d4ad396c3cbe43ee6e084c92fa8a6d34be", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.4", "viewport": "phone", "revision": "b64c699afe258a62258e3befcc1bafa05afad4f9b3c9d2d6abf72d23ba9aeaa6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.1", "viewport": "desktop", "revision": "83865ec4cd6848afbaed2e662690f7d297249595a50be3a0965f1787018c155f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.1", "viewport": "phone", "revision": "5fb37ac8e531348b8da4a306bd3b2859d80fc40bbe2e1af195ea218c27371d11", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.2", "viewport": "desktop", "revision": "31161d75434c1fc6bbf5ddddb74b6e9325d9a9e0ffc676eb387d8e5a0baa95c6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.2", "viewport": "phone", "revision": "961260d24e967aef1a7e9a32ebb689f26931908b6264871e87766a6b1b299c91", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.3", "viewport": "desktop", "revision": "b45ca4bae0593626fbf06c6dccb0e26baf103a060079ff69d1b3506318fd2e5f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.3", "viewport": "phone", "revision": "f34fb8e3d279aa71081738cdd630f1f83bcc8e841354f08d84acda1965598517", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.4", "viewport": "desktop", "revision": "6bc660801d5217cd34b5ed855e23e789d27c389fce993f9ab736c7e652e6218c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.4", "viewport": "phone", "revision": "f17b7681874b26c0f4e3fe1c35fbdbd7b53296cf54a26f88a13e78334a5990a5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.5", "viewport": "desktop", "revision": "9181baf9715ef5a877b6e89c599a38af50970a4adae9d6549a56a0fc1df31fb4", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.5", "viewport": "phone", "revision": "c7c4b54d11dd60e1bdd2092b8f9d76b500de0093f1727c47b94353c17ec2ded5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.1", "viewport": "desktop", "revision": "3006b91376f151fbc982445f7a0659ef6733654a993ea0b62971e11136fbbae1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.1", "viewport": "phone", "revision": "976ca765c14e984f850f25dec0d363be6d2283fa59f2b705638b183439272fc5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.10", "viewport": "desktop", "revision": "4e35891c982429e1b9a4ae9f9413281b751a873d7e3dabcbc0b8b39381b0a2a7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.10", "viewport": "phone", "revision": "0e31faca710cc502c55fe32f280a38305ee818b8afb539f7266794013d82b005", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.11", "viewport": "desktop", "revision": "9b69a12b8ca78d874f91a2da81513a67d08e259b11abe75af7a52c5db2623dbf", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.11", "viewport": "phone", "revision": "250107de95d085409b024a8dee0b8b6a5f032bf5c078ef1ed6143e700e68d6af", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.12", "viewport": "desktop", "revision": "0dc74d670047a567107e07fd9ff9a87b27cfa1676bbf1a59ccb7bba4be0e252c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.12", "viewport": "phone", "revision": "93319285c5a191f4e14bfc462a105665d219b93808a1c7f60e8c7a432d3711e1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.1a", "viewport": "desktop", "revision": "b863a516f9f8724d9750194edbb31e94304673a1c80fafffec1fec732dca639c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.1a", "viewport": "phone", "revision": "baa29919da385f47084a6c00035f695e013dbcc99e5d8a477ea33a13f53adca1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.2", "viewport": "desktop", "revision": "f8c669663ef3a5a012f7e29094d3ba72f938c943cd500dae9db6d4cdcf18c7db", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.2", "viewport": "phone", "revision": "2485a4ffa3b50e7d199056ee181c8de7b3534deafbb75332f8e3ff7dbd4ba4fb", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.3", "viewport": "desktop", "revision": "9f51e6c8570e4e6adfb9d87b71a0c7ab54428661b1a26d9ba861d7eb477d375c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.3", "viewport": "phone", "revision": "47ea6ad400e0c06cdd26765d6593e20c894e3c02fdff039b7ff9690d9f0ae268", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.4", "viewport": "desktop", "revision": "d959b5a1f2fafe993a574e974b2d1882f57d707b89aca7e7203bb4403938bc26", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.4", "viewport": "phone", "revision": "ba79626ee091637e1451bc000d6b1b8ef3fb9bdf6b7eed4424f4ffc66d4f3248", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.5", "viewport": "desktop", "revision": "56e706ada5373db6658dd65cc468c6cccda38a3511e81b426ef30d8eef5de17c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.5", "viewport": "phone", "revision": "b267dae2049c62180a522143655f75e0a9f367eec16940e0e18d6e5b11bdd9f6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.6", "viewport": "desktop", "revision": "fa12ff05e95b769cd26ce4cc348fdbb30218d61b1ae1d658f013ae5bb37004f9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.6", "viewport": "phone", "revision": "1bff4f866f93838b9fc8d028371bd03be967c0bef9d732a27f494e0dc6bfb88d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.7", "viewport": "desktop", "revision": "e50ea81e72bca77d04525cc952aa0d32252bd8b063734b216ded3de10afc238d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.7", "viewport": "phone", "revision": "a93c96709e4899e0197d89f80ffcf6262815fecb01fe3cc02855cbdd9daeb6eb", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.8", "viewport": "desktop", "revision": "e308d5d16ed4428014c5fe540cb93e134e8f544f363ddf6de3fdffa38999ea0d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.8", "viewport": "phone", "revision": "9f1c3257f8236bf260687840ea816c5e67013c24fd4add7b968d212f0e284ae6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.9", "viewport": "desktop", "revision": "b1ded11b633a578a22c0feacb03df89d772d19e4886c888e1918721bed442562", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.9", "viewport": "phone", "revision": "17e87435d0cbf3446b2d8f2cb1f8f8e52d8c0fa339af742f3e2e34947708fa72", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "5.1", "viewport": "phone", "revision": "8f7bd09219a05d95430cb1b4eb62da1c27f942345746b43ba6034e6526038717", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "5.2", "viewport": "phone", "revision": "8e07a1ca4dfc07fa0cffb38cad6dcf8dbdb613cdc0712c1d953d3061f70e9703", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "5.3", "viewport": "phone", "revision": "01e3fb4603f2fc7b95e58db7afee7e39531b6c60833638b3192d75927903d9f6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "5.4", "viewport": "phone", "revision": "f1ad028ca553bdf6f9281d42ae5f6c59e2fcf7d04868c7bb655cea21d63ce5bd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "5.5", "viewport": "phone", "revision": "e7ef29bea27715cf1f24e9483202635fb12288bec5712ae1a131d582d95ed0c9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "5.6", "viewport": "phone", "revision": "db8d642c144c6e0d8c1e4a87f7431d69152112395dcdafad835539d8a4545e26", "decision": "approved", "date": "2026-12-30"}
]
```

## Design approval

On 2026-12-30 the maintainer approved the revised mockups for all 137 state and viewport pairs in chat. The revision covers 71 [catalog and menu pairs](mockup/scenarios.json) and 66 [Notes pairs](notes-scenarios.json). The smaller milestone example hides and restores v2. Both comparison dates move together. The catalog describes access before organization selection and links to the current owners. The diagram release metadata changed without a change to the diagram preview.

On 2026-12-30 the maintainer separately accepted the running catalog, menu and Notes for all 137 state and viewport pairs after reviewing the updated examples and the installed Notes captures.

```json
[
  {"subject": "account", "stage": "screen", "stateId": "admin", "viewport": "desktop", "revision": "74e511484846a6d1fe3c11bd4ead0f74a005947cee677134518c975f989c1455", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "admin", "viewport": "phone", "revision": "1e5585f4031f7956a4550a0ec270e606caaeed7c43a826e8acda2298e51bc00f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "choose", "viewport": "desktop", "revision": "3ebba6ad163b241358162709e5ff93baf4074a7da55c6383c5c50897c8d24fe9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "choose", "viewport": "phone", "revision": "babade9a05048d0460f2e580de5ff052dfa4bce3c8ae34dfb8045638bd09d0b9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "many", "viewport": "desktop", "revision": "f9207c3865a56da24e15335aa4f31b89b4217a5f784a765dbab44a58ed81c827", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "many", "viewport": "phone", "revision": "355d9e10ec332bcacbea623bfc28d2af0d5739cbd1710fafaeb39ef6208cd187", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "member", "viewport": "desktop", "revision": "d4b2adf2fcca3a045fd74f8bea2b865a607d1ce2ef387f3decbc9085ecc00c10", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "member", "viewport": "phone", "revision": "0daa712b92a5e10090bbbd390e6f17377f72b397cb4cf75c5aeeaac169faf0eb", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "new", "viewport": "desktop", "revision": "b26b0973023add377c84eebd9fa511d9948c119e8b4214efcf260e9cf76a5971", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "screen", "stateId": "new", "viewport": "phone", "revision": "fc8e15186358e65c8ca6a1a4ae8462b7cd35087aeb91b6c6ba8c0a3b3763a8b3", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "compare", "viewport": "desktop", "revision": "15d0367e08605e7caa32c54eebe1cebde9e05c03378c4bdd4741b863dfbeb77c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "compare", "viewport": "phone", "revision": "f5bfb7f85d35b7d053075af735f4dd5d83e9afc3c3b2c3e2e08837ff2e5b5df8", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "date", "viewport": "desktop", "revision": "c6cee506b70abf5fdaacbafb3dbd349ea3e674c2faf83a6f5b02e3d7ac39033c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "date", "viewport": "phone", "revision": "182ef0fcff516ebd43f01277d9a4dd658f80b323e9e477abdee687ead6c2ee7d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "denied", "viewport": "desktop", "revision": "08541aeff0c752a2e0efadea81923fe39524d9a3ca0e0462d506087507fc3d96", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "denied", "viewport": "phone", "revision": "3193b42c1d14d5e721eed9347ef79e7c530443e332597b836358c8917a134a5f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "dialog", "viewport": "desktop", "revision": "aee7c1190c6220ed7f4e4f40b5f2a27500ffb9f173fe9371b44bdd623abcafa8", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "dialog", "viewport": "phone", "revision": "24b5a765e4cb5122a4bfe624fce50964f849ec1f6035803f1742e032412c8ff9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "draft", "viewport": "desktop", "revision": "fc642abfc70780926c5d045e721e5fe536a6852cd77d8ded6fa89bf4dd6ddbb7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "draft", "viewport": "phone", "revision": "1c6639d4d4901e36f0e490e8b78d4ca90747221c7d7a4efe2e0e30e331088f5e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "drawer", "viewport": "phone", "revision": "2744d781582f4f5f1cfba440befcdda5b336cb93826d3becebfc3b85847605aa", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "erd", "viewport": "desktop", "revision": "91261f3cd1d646bfaf2495c7f7158c4b69b6f8dc7630f5060a67f244ed8701af", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "erd", "viewport": "phone", "revision": "717d000a5aedd72eba556d0c41c3a860d9942dd00a96319ad32d2bd650a84bd9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "error", "viewport": "desktop", "revision": "93973a66629b304ef4594c3d86e19d55aa9678be0b2eba1ebad9fc65f74eeb4b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "error", "viewport": "phone", "revision": "bf8e6b345871779a0c4b7e5777097360dbaaf098919c1ec94cfe0baa30284681", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "events", "viewport": "desktop", "revision": "96270834fc1487eb4182ce71fcf03f3e902a7a1aa41a78b1831407b57a335756", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "events", "viewport": "phone", "revision": "a28d2a632375f2cb81ad3809fa9bcd823b8e72c0e817f2672779812169590576", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter", "viewport": "desktop", "revision": "7fae41bebac780424ec6c385534cd5bb70a32085957401df43033da57ece2311", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter", "viewport": "phone", "revision": "21d82e17b530254610140c19b31bdb1e3460c45581f582f8977f34ac5cdaec49", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter-empty", "viewport": "desktop", "revision": "ff1cd61bcbc7a77cfdc187830f0c2830a47d2f637c2d884ef815c15b115e9048", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "filter-empty", "viewport": "phone", "revision": "2d57c186cea7484bf5de65229b40ea01ee79250b23cd0d8526c9edbe8a738f1e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "lifecycles", "viewport": "desktop", "revision": "2f58067b57458da75a70026a5c5a37bd361404c334e7e15adabc5c60845b15e4", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "lifecycles", "viewport": "phone", "revision": "41010cf28a50fa50a81e624d6d826fb9fd4d05f2afc4e8e2c755e13a1118a44d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "loading", "viewport": "desktop", "revision": "189cda21c8ffd6ac1f2b0fe7efba76294a79323c505e78ac007b6c60b60d4fb1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "loading", "viewport": "phone", "revision": "73fdc7a9e341498747b8eefe28a2ca652e1dae1d9010ee2def55932b3d6a9328", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "long", "viewport": "desktop", "revision": "d3c04e4e3683555e3eb88c3ed3a70d50b3ecb9ac41e152d450b1444aa2314ff7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "long", "viewport": "phone", "revision": "a3b57fe7b6d15f72d29a98394aee38958c50a5ef9e2fb1ca0ba5adbb0ca48e17", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "map", "viewport": "desktop", "revision": "23c6d1c2915c56699e21e11972d59c883e45a02b43bc8629d48e387d53dfa991", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "map", "viewport": "phone", "revision": "92ad59031395592853aca3adb51b36345b2b01f8bd401d7c8aadaf5f2f90cc92", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "no-results", "viewport": "desktop", "revision": "ba62600bd1088273b5b6487a1127f0a3f522292223bbd73fc8a637e193f4b5c1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "no-results", "viewport": "phone", "revision": "45f131fe4560c4d161c01a345e3e729d9701aef5429690d7e4767c9ae65b5d98", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "palette", "viewport": "desktop", "revision": "d4da680f64b72fae5fa645ab7a9666aff3052133dd3ce2060cd625867ace2718", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "palette", "viewport": "phone", "revision": "1a190bd8be6209ee8d2d110400682e28cbd0a278adae42f38f533ea552b0d329", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "placement", "viewport": "desktop", "revision": "2b3b97c66dd4fb5d51dc67c8953b523693f98b5b3ec73e35b78438d2e7e987e1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "placement", "viewport": "phone", "revision": "b2c29b9f9f0e547d1830f5a72badd55baf924da83d5776637dbaf3f7b717cbe4", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "presence", "viewport": "desktop", "revision": "39d387b5430e293cd09475c7d2e3690687c545828bc185e3951cf80d73d4dd6b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "presence", "viewport": "phone", "revision": "1eb106d173e370d5d02f148db87b021f91eb77cb6117524e2fce1b038aa0d25f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "readonly", "viewport": "desktop", "revision": "b4a6c4bb434cdc77ab076928b8a4ed2c99c3ca0b8226b3dce7499cf110be60a3", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "readonly", "viewport": "phone", "revision": "98418e041ac4d396c2bd0139d0a35f6cb09ccc557ce684688ed62bf023249bea", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "room", "viewport": "desktop", "revision": "b8b2987e639c9ab72f7d403e56b46804b907581461ac6e3bd1c433a6a0dcf550", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "room", "viewport": "phone", "revision": "9540d083ea1e37cda2ab964f94adcd779df0407036223aaf0e0082587dc6b7fe", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "scale", "viewport": "desktop", "revision": "c1878702f713a44d58813ee638d3dc2b7f72e87fbea2d7eb52f4a3568dac33cd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "scale", "viewport": "phone", "revision": "f1da2111204402f5027771cd6c6c580554a782eeec65b942ba8869b41ce90129", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "search", "viewport": "desktop", "revision": "620e14c063ea13a596db2af09745fcee69682f9dc0a8ad913a0c90ce33a2e61d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "search", "viewport": "phone", "revision": "579edfb3413676f07f3c5f360374eee2a11c8c1029dfd3e710c3eee2da56c430", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "side", "viewport": "desktop", "revision": "a5db769f60816686d8698f787f536cdcbfbe5f852590456af075e993c8fde40c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "side", "viewport": "phone", "revision": "b0be172fc242529da32faa51661c3ebf202ce539416f4da38e3a23c5cd8378fb", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "small", "viewport": "desktop", "revision": "533fcef8eb853366654793d8e99c77214e5f357747390ec14d4d442854476f9f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "small", "viewport": "phone", "revision": "4358b5db22618d00e9da04226a6c5ff3474b2a7afad06a05036a2bd889546cd7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "tree", "viewport": "desktop", "revision": "ae2b52ba080953ba083f0458e5f026b7de26746aaa55942741738af3d0ce72d4", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "tree", "viewport": "phone", "revision": "eed9388526ec57b9bb5c05bcc650b83d4f33be848d81fe703674bbe502e3569d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "type", "viewport": "desktop", "revision": "779a58603501ddf20b3071a331bd4cbd84c1a44d50a95fd7058cd00edb7f0c9b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "type", "viewport": "phone", "revision": "804bf6bf21967946f26c78388b36847d4a71748528d03593aa5a3156912a39ce", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "use-cases", "viewport": "desktop", "revision": "15ec2881a89fe42653bfcf8d3631f699d8fffc086934df6b6fc8fa8aee4d5f04", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "use-cases", "viewport": "phone", "revision": "f7a71fb0b98f6de699c3c528f30d325e91d9a1a470e4a4d126cdc7aa9757489f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "versions", "viewport": "desktop", "revision": "ae6d62bb09e2ab1e11c9a3847793b4851fa0b3be670f6aeb92e4c6859b86e4d4", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "versions", "viewport": "phone", "revision": "441bddc128285458ceb555f3bbaab6de65226467be738b3b57dc5d9f61bf9663", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "viewer", "viewport": "desktop", "revision": "40ee438f6873614e76bf98e65d7bdb41c047ae964dcc8ff2e2524ee2eb9dde0b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "viewer", "viewport": "phone", "revision": "56d6d818211e91ad06f721d4b99110bb608d852944df39e4fee41d12801418b6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "warning", "viewport": "desktop", "revision": "7284af3787bf727162ebab307bbc9cee012c84ee0461543b77d2716c3db2b150", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "screen", "stateId": "warning", "viewport": "phone", "revision": "c59239f8f703754e9f15c0571368526e3da8130264389d618c66fc7e66c931f0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.1", "viewport": "desktop", "revision": "a690e31daf6883a0dab6e6aa053d3bc0b0f6d472e71840c9f64b59da281a97de", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.1", "viewport": "phone", "revision": "f0f6e99db00c990891f56e1243190373b7e046e479e99f396d5612da00dff5ff", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.2", "viewport": "desktop", "revision": "83745399a9ae0784d95dbffdfe361f59c1d314b8af739ae8c978cf8437acd569", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.2", "viewport": "phone", "revision": "f286d6afb766308a76b42d36ef3d9d980e9a9fb370c21fee4f7ceec7adbc7537", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.3", "viewport": "desktop", "revision": "4b7a163cfc01b2969fdfa6f82335bef76841eba43c91d9ac993d80f1f4f278ff", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.3", "viewport": "phone", "revision": "97dc9130ac310de7bf1df90779b487f4182aac99fb1a139ab9d4ff5ca8e792f0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.4", "viewport": "desktop", "revision": "2074ad5d062fbb42720299ebf22b3d867bb8d20578019e91909e32374506d719", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.4", "viewport": "phone", "revision": "fe31c522e9826ecdd1c8cf94312ca4835e2113154c2ca3f5aeda32c703733998", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.5", "viewport": "desktop", "revision": "b1a9cf0c70ab69002af9aa5dd85c1e5c164078929644bc4405a503f630f4a373", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.5", "viewport": "phone", "revision": "19df1e29de9714bc50da176bb08abe056fe540d334a08a7ed64600d3ca5dfbdc", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.6", "viewport": "desktop", "revision": "856c8e8a6ff310c4a0079a97a4424a4c3e6755b2b4a5959a16f838426605ae1a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.6", "viewport": "phone", "revision": "92e72e23128d536aa44b4e2fb82fc4bf79dc4cb5196c72f986a7bade065b2a76", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.7", "viewport": "desktop", "revision": "af5ea1c33c322651098be6cea43dc2fc6bee10046950384290d214ef96cd7006", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.7", "viewport": "phone", "revision": "13cc56ef53c2f205a0516090c57f4677785b61470611565e21c4ced41a337d23", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.8", "viewport": "desktop", "revision": "fa89183ce676cd3c97c62f2bcd2697a49e63347cb89ffda81de521e5a2ad9778", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "1.8", "viewport": "phone", "revision": "d6a89761c44a020e4c23513316bf8a471964d12824b14ecf7676482884821cae", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.1", "viewport": "desktop", "revision": "da89d34caaf59e2b5ae5df7b1b1f7edb752e504a7a66fc4484076f62bfa71790", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.1", "viewport": "phone", "revision": "c08281d502f42a5f16df3faea4b4921f1459d2c84c0aebf1d0ca948b3bbbe7c7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.2", "viewport": "desktop", "revision": "952bc505ca447b94a71e5f695ffcf7c8d4e2194e15fef6de15fdd67973e0a5b5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.2", "viewport": "phone", "revision": "208a04cf3482614951e24f3e30537500ec273a56cc8ae48a0ffe92451525d711", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.3", "viewport": "desktop", "revision": "8b5b2b721b4dc47cdf14095f46ec074eab65d339ed57be8a71fd2d19f4dc99b5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.3", "viewport": "phone", "revision": "2a96be2d0aee2c090059399594312b9ff067cfdb618ff576db710ae1bc0547e5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.4", "viewport": "desktop", "revision": "33c7e61b0889da4f1e085a0dc6f4ff1316242ad0a5b68c001398ff0b3c273ad5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "2.4", "viewport": "phone", "revision": "504fbe2352f370d624411c28096fdf977a97544296baffc6edbb95f8c54d9221", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.1", "viewport": "desktop", "revision": "44ccbdf4e441ed901990beaee23eee1fae2a98066d3791583ba320a2c660148b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.1", "viewport": "phone", "revision": "23e9d33b77ac71b047810c0da7aa7a6b887c370ba9d4bf8772ba11ae33068c34", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.2", "viewport": "desktop", "revision": "03b9d059da68cf5992f1243eaade9185880cc64df84437a5ef11daca241bf8f0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.2", "viewport": "phone", "revision": "9c66d11a9d816a27243a53f932b1099fcb16b2bfa79dfb58296955f23313bce2", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.3", "viewport": "desktop", "revision": "6eb92d3140766a4ea0dfeec6122291682faf1ae5e9662486287a611486116b77", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.3", "viewport": "phone", "revision": "3d15e67285a923ee1056909ff4e07b38dd4778e3658f9e37551f9262a71cda10", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.4", "viewport": "desktop", "revision": "fffa8493cdc4a00af1ae449a73817d98ce9eca43268e236d812f1b701ba90b7d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.4", "viewport": "phone", "revision": "249e826de3ed413a506ed63086eabc5b1d8c1a844a6b982cd0ea9fdb682f9462", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.5", "viewport": "desktop", "revision": "61834ea7a3d7921db39f2e1506f64387d66bd2c989536a42981a88858ffe05bc", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "3.5", "viewport": "phone", "revision": "73edfb28450c0a4d9143c1d6e0175d0f0047f1ffc28a7b542db178112d9d88e3", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.1", "viewport": "desktop", "revision": "f587d6ca0ec6874d1e6dd0d96ee73cbb0a26c3cde49cabca0c245fed72fff4a7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.1", "viewport": "phone", "revision": "f16e874869386d232223010455c05cb087d905e418fe1816decf0b060c8529ae", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.10", "viewport": "desktop", "revision": "55bdd4fb49009f572dd37f0f5275df56d1ac3c13d12da39014c2c56c976c3f7c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.10", "viewport": "phone", "revision": "f1dcb587f2239a83f10a9b983533fafdcc99e8b6170ed3962277bad1a5026f82", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.11", "viewport": "desktop", "revision": "76e9bd2b0965ed0027cb85a308b38ee91be171d8246fcb897de8beda8fac5806", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.11", "viewport": "phone", "revision": "506f098629d1b436f4096af93dcc9d54ae6ddb5ff03bc752a51b72c0d68898e4", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.12", "viewport": "desktop", "revision": "07e636df026fbef0bfc65253ff71c531ce3d613ce2cf31b41e069fbd0e282926", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.12", "viewport": "phone", "revision": "a02cbe019f919ea1d3ccef6308a9458bace08d7437829b46c60028a78602832c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.1a", "viewport": "desktop", "revision": "c383f6512893b6f8392d316fd2bab265471b7aa9f0add8acdde9d030a2ee3752", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.1a", "viewport": "phone", "revision": "fc3697cec8fae3cf7014c3d0bb98f16ad86e229249b81638a53b1737cac35f73", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.2", "viewport": "desktop", "revision": "2799a34165a28c05e75681d705253bfd434fbb5152b5b65e7ea0d359a3ccac12", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.2", "viewport": "phone", "revision": "f55d2493ecfdf3731e0154eceb792381b49ee01c5c179583ced7e860affcb3d0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.3", "viewport": "desktop", "revision": "9c233a41145e460fceb24cd0ffbbab27cf3dbca3315ebcdf6a49de02bb9f8027", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.3", "viewport": "phone", "revision": "22b0937d99d29ecc4ed72ad708480adebed652ee87963ff043849caac4017e2d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.4", "viewport": "desktop", "revision": "fbf1cb9868579ead7d341a927ce7499799b1bb8cf40fa2bdd804e3f2b6810672", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.4", "viewport": "phone", "revision": "bb66e6d4b0bf75ab297cdd081b8502f8742c087d70c6de5e727624e7b9a9dda3", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.5", "viewport": "desktop", "revision": "cfda20bfca8be308f8ebd2c2dddc375d89fe0aef1ecd1132ef2723f1a1c9751a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.5", "viewport": "phone", "revision": "83e2a279dabf82451cbbd4221707c64a8480d3006472dc7ec7c9362753f40b88", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.6", "viewport": "desktop", "revision": "a4dd487167f74f2fd5044ff668842176cb33da77f7cf5d3c524a25eeff450074", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.6", "viewport": "phone", "revision": "1e856ed91027b95992716f5b6d984e6713cd3b7f10fce04403d2eccd7a9866d9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.7", "viewport": "desktop", "revision": "23e04c254b066243abbd0d62496837bfe34f7a0d90fd709d2dd2838bdb65d950", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.7", "viewport": "phone", "revision": "bc7c945c12167a89d90b98225c1a403d611e42f382232e823a78d15978f58b62", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.8", "viewport": "desktop", "revision": "66c4baeff02ffb30c97e129b237b94b66b761c49dff995656f8987070e8a0fe6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.8", "viewport": "phone", "revision": "777119a53084a5bfe6213f055171420114421de04d919c0ec0c2f50da53d3033", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.9", "viewport": "desktop", "revision": "37fa075d1d7c9533575ac8cb79b76b199007d7bfee9f81d053c922be1647eac5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "4.9", "viewport": "phone", "revision": "806145ed7f532236ada0fb9e213cb492c4ca31bddcf99c243da7bde35d48aa1e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "5.1", "viewport": "phone", "revision": "5fdd097ac48f49091adee22d65caca04b6ec4b873b0623adc31c6edaf0892e4c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "5.2", "viewport": "phone", "revision": "d06f27ab4311c859fb368e72cf145720c7f00f1ec65713a42b79262dfc77346a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "5.3", "viewport": "phone", "revision": "c364eae9fdba9132affa55dc938fec20ff53ccb6862f8a930fe20eb94b30ffd1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "5.4", "viewport": "phone", "revision": "c4fbe732bd9583ef3514b666688a681d0fcb794a21705c481b6a422e85101959", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "5.5", "viewport": "phone", "revision": "367d2adb79f695ab3d77bc92af1f44042606123a14d7ce912856529556cfaa4d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "screen", "stateId": "5.6", "viewport": "phone", "revision": "c8702108c971d9ab6028cc1cb4c592cb6b300a780358bebc5d1894705c306b9e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "admin", "viewport": "desktop", "revision": "b299534691d2fc585c08870e79199da06c1803859bce212ee6bcdd768387d82e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "admin", "viewport": "phone", "revision": "066023cabc06c52e0568fa5795709b091e924e447286932ee742b3a9560c471e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "choose", "viewport": "desktop", "revision": "a360b405f1e1015484d8dc16f647dd1985414b0d86acb5be8e5d6d2a49f7c151", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "choose", "viewport": "phone", "revision": "a42ab5cb1b9413bb8e5f6e087dde56d43e8dafc1b66194730d622deb556328ea", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "many", "viewport": "desktop", "revision": "ef78e40c34fa451a81f3a3740432b7a13dad70ccc5020833ed475d6c327893df", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "many", "viewport": "phone", "revision": "8beeb4273ec43e0e105901d52b8f64a3410f43cce2478f0500b30ea621d9c319", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "member", "viewport": "desktop", "revision": "f24e259cc21e4586a390b88ebe2eb73e7521b8ccc50156429450c02a0331803e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "member", "viewport": "phone", "revision": "6f3668ce28d5b1212f460b8367ead000126c600f6492fa817d203de70861383f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "new", "viewport": "desktop", "revision": "84d0becb7bbfaa4bef3951f1269bb05b2a130111b844c44865f9257382c0bf34", "decision": "approved", "date": "2026-12-30"},
  {"subject": "account", "stage": "running", "stateId": "new", "viewport": "phone", "revision": "262ad537ff9e5538e6557608e431817761ffbbd66af608c86874b7a980cf2abd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "compare", "viewport": "desktop", "revision": "4c0a4d77886fb3c0325d13e8d722d13cb281ea062d125d6d19a6d6e720d7f74d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "compare", "viewport": "phone", "revision": "f412bd492952e5fc70e097a742cdbee92034a97e4659a90dd0a7758f5c12b4d0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "date", "viewport": "desktop", "revision": "299725a69dda5ee00107fc28e286bbc52817e3da5a08e30da57e05b22f75d5ba", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "date", "viewport": "phone", "revision": "06f4551f713438afa0a8da766711683326c8313fcc6ca7103b6bf2186964a7eb", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "denied", "viewport": "desktop", "revision": "106d15ea1ea089acdf44b858f58b70a933602c7961b809a5adbd5e24f4761c4c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "denied", "viewport": "phone", "revision": "f26e01de38a74900c84341cc00c8d853efa2792759470928d6583c361b02ca8f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "dialog", "viewport": "desktop", "revision": "714e15a78c8f7cd06ee96261fa054e5ec7ae879fffbac55bbae1b096535e77c2", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "dialog", "viewport": "phone", "revision": "31d31d3b849f0b252b26d0916301f7af84d127bad80250bfb759c310d8232fd6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "draft", "viewport": "desktop", "revision": "cc1255976efb288ada08112aafb03ba4d2d0c7dee42db37cffee0f42425a3c22", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "draft", "viewport": "phone", "revision": "56ecea5fbac6246c5d42a061f84ea656039600037eee0251619396174c7cdbda", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "drawer", "viewport": "phone", "revision": "dfd1575bf16f9522fc6b261983944cc480a0dc6a01b87be4b1e45e9f5db457b4", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "erd", "viewport": "desktop", "revision": "a41e1c635c3590787c1c97ddbc8348e9d6446fa7d581207845b89f545136f119", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "erd", "viewport": "phone", "revision": "2320e6a6a9e9e84763a74af4186e8b0291e38d9cfad8673f81a1fcbcbd4ccf67", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "error", "viewport": "desktop", "revision": "19fd63c51fb9d2d3a3968eb73028626c99420c78fe8bd509060ab8b64a7a578c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "error", "viewport": "phone", "revision": "6e4183bab2b4b3175a22a0122a6e6b331cae1f4490c74a428835254df68d76a5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "events", "viewport": "desktop", "revision": "5b354711bf1238c037b59d36b8e97ba93779306543eaea80475b7c5fb32d39a1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "events", "viewport": "phone", "revision": "d3acd877b70e7a1231140842f359fae038bc8379ce69412226615e9137797be5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "filter", "viewport": "desktop", "revision": "5d5b9dc32c82679370c54e22c44f3bd4638c42305456c20aec91c8ef6aeeab88", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "filter", "viewport": "phone", "revision": "54ae637a7600ab93363e50fb1b2383ca3d06c961470e0ff22b3ae3213920e43c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "filter-empty", "viewport": "desktop", "revision": "4c80342edf55d70e6638dc7fa76f03a4c78d7d819c7b97326447b8b6bc0a4072", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "filter-empty", "viewport": "phone", "revision": "df235797380eb1b6e070d746bb0c121e862f6bd1ac021f385e4d65d5040bdd49", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "lifecycles", "viewport": "desktop", "revision": "5a5360a35d05a9db0d13fc70044201e6e6d4320da62f526d1ec90be17780ddfa", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "lifecycles", "viewport": "phone", "revision": "e3dcd5cf0b3011a6e995c796768ec5f69db5e2ebef7eb081e68a556b116007dd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "loading", "viewport": "desktop", "revision": "a1350f5986b333d3cbcbb2079294f561a5944a5443b4d03b58ce3f52e9912222", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "loading", "viewport": "phone", "revision": "c9e1bc99ce68912fd5892656517a4a9c56d8b34a7baa2ad678569aa62f830ce8", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "long", "viewport": "desktop", "revision": "326d116c20341f2f1ac9bd2fc9e1cff664c58d7ecfb2bc079a7818c12fa8cfe8", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "long", "viewport": "phone", "revision": "4384f5de4f0d48a7c56b6551edbe4fe19f720fb6397cff8cbbca27822e4bf15b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "map", "viewport": "desktop", "revision": "23bd1b49119904b702150e0b059515040aec12f7ab0e2f63c5c2f77dd53cd11a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "map", "viewport": "phone", "revision": "3a3091f49138fc39ecf4e556b4f67485b258de2ee39a4ef15ad4ef4575ddf1dd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "no-results", "viewport": "desktop", "revision": "757d920c10d722cd89fe7a334192d0ebd3437f97d77103b441b4655e03209ca2", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "no-results", "viewport": "phone", "revision": "1b3859dcf46e6b6163955a18fe54f1422b6fe409d76138efbe12d491d051ad19", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "palette", "viewport": "desktop", "revision": "9fedc2d1e0b74ba1b495996794f912eb1d827e80b874ff722a5b3473b51842c0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "palette", "viewport": "phone", "revision": "70a3d6bed4272e8fa0122c604eeb10b067176b767687c91caac83f2e41965085", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "placement", "viewport": "desktop", "revision": "d212ad9cd74a17f4b8bf1e135653f1d9d986a7e9582fb4059d81430c07d4aefd", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "placement", "viewport": "phone", "revision": "5639a713fa59020670faee0dd3763f519cf00cd92066b0b491164660551fa390", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "presence", "viewport": "desktop", "revision": "3b3635c1dd7f46adc64190078ae020da32dd9e3850f2d99745aadbddea2d89a2", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "presence", "viewport": "phone", "revision": "67d46bf58a6af38aa3618aed0eb6a5d432c1b461d8508cc4bbe14b4bbb4db06c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "readonly", "viewport": "desktop", "revision": "44f228e4c4984987c5d2d49fb5906507bdd67f50fed61e2f197f9227c70e6b02", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "readonly", "viewport": "phone", "revision": "e36941d54b6eb292672ae91d2334f94d8d6ad0dec7cd8ee7f8efdb2006e14ea3", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "room", "viewport": "desktop", "revision": "3ce4d99835a902bde59469f2bf108083399f5d4ce2bbf6e708079cbfaf592ad3", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "room", "viewport": "phone", "revision": "8a9b6ba8e14a192eb0a25d1de87d9577038aeadf83465a58c50e13281ebdc299", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "scale", "viewport": "desktop", "revision": "3d795c96b9191b0889b5e797898da6c3ce8a7100ed2c3831acb8b9ae8e29f30c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "scale", "viewport": "phone", "revision": "7a97868b36858ca810e87896f1ccaaf24b700810a669c925c821403b347b4a2b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "search", "viewport": "desktop", "revision": "50f0bed0d66ab09ea6ac3f9996a8726f0875c2a3d3617bd7590fbda75b5c5bea", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "search", "viewport": "phone", "revision": "0264ac58828759007f874d67d0693b32ac4dc0fc0bf95c757a9385c85c9fb836", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "side", "viewport": "desktop", "revision": "a0f35f2f739106930897c06f82d35e418eaa8105f139195b06a5850515059a26", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "side", "viewport": "phone", "revision": "5b94be7027e0b809875e10df2855e0aa540faf2dcf3270c435ffb0d7737ea517", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "small", "viewport": "desktop", "revision": "348adff4e2bbf35bcfe4c4fed5ab8f5d8e46602765303b492a82ab212253471e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "small", "viewport": "phone", "revision": "9cc32ee94032ed1363585454939fe9529e8bca78cc7b5d2e64de2ec31da71446", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "tree", "viewport": "desktop", "revision": "80c423bc14f5e4e7c0883f16f10e4cb2457f27b482150b4ec15c8a6dde3d329f", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "tree", "viewport": "phone", "revision": "41d994f9261e76d8859294bf93b556187413eb36f337d280b9b01038c26e9168", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "type", "viewport": "desktop", "revision": "890d9671021da4029fd6788127637f3225678a88531d7cf4ce2f6285e41328f2", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "type", "viewport": "phone", "revision": "76dc80b760f19d98da68e796f4dfbfcf9772d116813de86ea6b2dfbc422e2e3e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "use-cases", "viewport": "desktop", "revision": "8776d14978520c716818f1b8307a3f2f6c3dea6e5c74fc7e62e4e9d5ac401bb9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "use-cases", "viewport": "phone", "revision": "dae278bca21731e75e8854b8e39ff115cf231ffec8ec25d6c9283dad09219ae4", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "versions", "viewport": "desktop", "revision": "92507438bf8ef864531cb16f932ce19ff2e6f33278a7ec99a59b0e8dccf8c75e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "versions", "viewport": "phone", "revision": "aae99dcc4ca581843f0adc4f2f43757d4b337899c4f1fbb950ae26ee1be6512a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "viewer", "viewport": "desktop", "revision": "3204f2305e603866123659580ca6e9451e14d0a79fbb8eaa0c4463f30e6b51c7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "viewer", "viewport": "phone", "revision": "98808d683de9c8b2bd38cdece15da3b9dea77c925abcd2c24867285029d0853e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "warning", "viewport": "desktop", "revision": "9b46ac9387e1b9cc0698cc8c207a118d7724758bfabce9c7fd5a1d2a5fd10bb2", "decision": "approved", "date": "2026-12-30"},
  {"subject": "catalog", "stage": "running", "stateId": "warning", "viewport": "phone", "revision": "8aacda31368c9586f31cedec7671053d02937427ad383b17a48de07188086de7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.1", "viewport": "desktop", "revision": "3ff58b36ef53a9e295ed37b911335d697814aff859d3dcaccd6ae63099547caa", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.1", "viewport": "phone", "revision": "89721c4d6b4b47e6126f4985671a45c05b81f879d9146648d1ee46301a8519cb", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.2", "viewport": "desktop", "revision": "21cdad510c170b5b527f56d2a9cadb8fae007c328bfcb6278e45f2174a64e94c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.2", "viewport": "phone", "revision": "9bb8a698e40cffa476a11d86eea8a062f12b4ddd353473e11b2eea81885d41c1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.3", "viewport": "desktop", "revision": "c0ec99eea82c35cb3e27366c4e76ccdbb823407fabcfc381f82c54acb7eb7ba4", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.3", "viewport": "phone", "revision": "7379d90c33dce5c0e3cdaa2747e41936839f84c184345bb79641ab1af8659238", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.4", "viewport": "desktop", "revision": "cf3d5908810742bd3a8d174f59b65b1ed7eee80b1ec50d848de0358762bebc81", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.4", "viewport": "phone", "revision": "f43e276954f3b769ccc19c7266f62aa71803dcf29f317b9ccbd1e33216dcf66e", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.5", "viewport": "desktop", "revision": "862cc2ff917281d4eba775534e1d149b334ad273ffcd27611d472a9b1a581fe7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.5", "viewport": "phone", "revision": "90f3eb413160ce6a358cfdff51d93cf1238c17d4896096821fd988421c83bf98", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.6", "viewport": "desktop", "revision": "8840fd64d2e838c2fc6d60c07552b23a5356d0e32a43179b8f0fb70ea89a8f8a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.6", "viewport": "phone", "revision": "0ced4336f7a2cdb85eb239839eaf4de9ddbdb4870b11bebd773251d823014568", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.7", "viewport": "desktop", "revision": "076828d7291896bca3571ef315d441671834b5e33cd00f635bbde311320427c3", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.7", "viewport": "phone", "revision": "643f9404391f6eb2d127f452091fa5186a822f141df7557bfde48afc52295af9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.8", "viewport": "desktop", "revision": "02ac5da0f022d19a9ea1998660ded547837daf38f6cfbb342f3d6284cafb70bb", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "1.8", "viewport": "phone", "revision": "ea546d8fa536d062178f596c65d9b966b6249ed7de0c5a3dbe8d6f2e82185af3", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "2.1", "viewport": "desktop", "revision": "290766bdb5c3146edca1c13fa43d9c03feb63fd582d7e0d622156db41ee54511", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "2.1", "viewport": "phone", "revision": "62ddc31dd311744251ba4d4dc82c624b1e6839772c15c61812066432fbd69f32", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "2.2", "viewport": "desktop", "revision": "712fb4a1c85c6e2746b43d8271d25032a76988cb4723821fb6ddd8cd4bd29c45", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "2.2", "viewport": "phone", "revision": "42ad9c4bbf78351a3c92549fd1974d7d65b2bbba8bc7a1a2f9ba6aa19c36eec0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "2.3", "viewport": "desktop", "revision": "e8053aae30dc71f2f04f7445d4c0c0a5a9cffe4493efbc18ddfc25aacd811abf", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "2.3", "viewport": "phone", "revision": "eab5d0bf7b400d96da64a53a33149d8fe9d9a5dda384532f81013022cdb63518", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "2.4", "viewport": "desktop", "revision": "fc76da6b081c3b18838fca3cf60d46850e555b103e22028767191e1aca2dc7f7", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "2.4", "viewport": "phone", "revision": "74af9b57b20fb0fa18096c45a988000d304fc2cf9a19918cbefd0a4f6912a339", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "3.1", "viewport": "desktop", "revision": "32c071215cb3d491aa2d2cb050db499430f203acd95f44f4f613297850e46267", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "3.1", "viewport": "phone", "revision": "3d1fd7fa36f3ab62c30e8e7f6b71de342e30ac95df55f2d393d64ef510221806", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "3.2", "viewport": "desktop", "revision": "b966a5bade6b3b765a77e395c9931b6e5b8e67426f8b0942347a3e5bfd09adfc", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "3.2", "viewport": "phone", "revision": "c2be9b22e3efcedeb16d6488737464f176038e77dd32c5b8daedb0b4a1366044", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "3.3", "viewport": "desktop", "revision": "eb1a9fd0e059c90717b8219bd1052c88d620868f312d848ac2dc6997350ebc22", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "3.3", "viewport": "phone", "revision": "5c57fbca8ea3690ee935a14832f799d8403033909df927453a8ef2b577580649", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "3.4", "viewport": "desktop", "revision": "640bb9e93bbcbc48500d3c34cc61b454a4cd477628385a29b67ae0dd6ef6af52", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "3.4", "viewport": "phone", "revision": "5c4ca1011bcf600a5ac6023213da0ff1bb93c233335c5fd91bde6c7ef90abdc0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "3.5", "viewport": "desktop", "revision": "7fea814e8f7a72a52760720ac3546faa5b07e09920182df312dbe5bb8dcba052", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "3.5", "viewport": "phone", "revision": "8436de4beb666ddbe30fb090a104ae9406987e6c9b797fbc4378a388e72a8622", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.1", "viewport": "desktop", "revision": "6012ca13f7483efcb9e2d3fcb2440d7ec831c50d598e25cfcc19d7fc3481f82d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.1", "viewport": "phone", "revision": "57636b0b8bd3f34d59113632a0a304714430aa0c9f87ce64a99f3b3505f29f0c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.10", "viewport": "desktop", "revision": "c167246351e5877edc30dbfa0f52957c20090f31dbb437434b4ce48978d8dbe9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.10", "viewport": "phone", "revision": "8d0b635b4fc38196e8622cd4463550d4dfd4bbb439e61934d53b6db72333c85d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.11", "viewport": "desktop", "revision": "900a6ba39a5665000e8e4e6cca1baced397cc0260c110ed142749b3a61194be5", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.11", "viewport": "phone", "revision": "a8a242702b0faba046020875a80ed2dc8c2ef551d92f1927a37431fe3b20a3f6", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.12", "viewport": "desktop", "revision": "eecb208b9558d85958b1a6a2a81813cee298ebba84633a4edcf935ed4df8ecdf", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.12", "viewport": "phone", "revision": "31204271b1ca5edff69f24478aed1ec3f29d86cda978318726ac1aee482c4f96", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.1a", "viewport": "desktop", "revision": "63a41be60238295354781c69db7afe66f51132d01f3563a434f31b079a06055d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.1a", "viewport": "phone", "revision": "aba6e6ad44568dcc25d9491124fb7c84a46322f6ff0a0ba09e87b0d99ad2f83b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.2", "viewport": "desktop", "revision": "865ad1bee90bd11fcb0b6b383ddd4f9397537dd2d5ab501d22789f298c0db115", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.2", "viewport": "phone", "revision": "e9c3097ad0e64b3ceb2d3f5849d1f5ee6cd5aab4b756be281fa24790c913e60c", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.3", "viewport": "desktop", "revision": "a51d289264895dc09a57d4938ede15bd707283eb21837b15543b65b5c5e1a0f9", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.3", "viewport": "phone", "revision": "f7207f46fc60d3b16c08a7f2f8f62351074217987682c83dbe94c4ed2d044864", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.4", "viewport": "desktop", "revision": "5a20f11a6d452e57e0f56e8d433860a1042ecf6aa0151cc5669ce13540f9aab2", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.4", "viewport": "phone", "revision": "3977bb49b8ee336a8d6714509fdaf7e5477be0d161f70a246884322c545d355d", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.5", "viewport": "desktop", "revision": "a183ae75698f98dfc885c4d827efd12e8915729862d5b7fe0263301197647063", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.5", "viewport": "phone", "revision": "492aa6ed785c9306ae5d10e6a3f74ebc83660903b51390de048a05d398fd8766", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.6", "viewport": "desktop", "revision": "580b30c27c85ce56aa03a5eab8c916bf2c08ec29b8a15e15c55a08af3737ceda", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.6", "viewport": "phone", "revision": "61af83986d0e64d909ff6ecb8d3b767a562aebd173da0104fa7c7f8ba32c7e39", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.7", "viewport": "desktop", "revision": "fe974de4b649406488b876f492b708955639c80a2179c4945c153f1e67f8629b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.7", "viewport": "phone", "revision": "0a676c41b4930af690cab3eec47bc226b1cad42665797b3c3a45850f7793392a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.8", "viewport": "desktop", "revision": "ddbc13cd9b3b823594a681a5b4bda1f5b19d0f5cfc892e2d9a08b5048b369296", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.8", "viewport": "phone", "revision": "cc29d8975f8739b5319270429800a2adff8615187ab951d0f1fb14dbcdc300ea", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.9", "viewport": "desktop", "revision": "e7daad74f416207ecfd7d5a86ea050cff5626d41e8250d707b9265fae67b967b", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "4.9", "viewport": "phone", "revision": "cce61d1823a74b55caec34de7073ad26abdf261bc07ff1cd0573c08e721dabc0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "5.1", "viewport": "phone", "revision": "0def436c01f0ba720ad2f0a85b8262e72f9965809a6ab4cbd40818ddd67e8c3a", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "5.2", "viewport": "phone", "revision": "a875f64b17aa3d20d9e14c1472a703026a8f4a7836b2393d5eb6a84fee3749d1", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "5.3", "viewport": "phone", "revision": "9e05432ba3ac07c6d2923b9d9582306c4f1ede0827a82716570f95259a0afe75", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "5.4", "viewport": "phone", "revision": "af40917a9d2c4da79edc0b61f3820b6a13cb630985cfcfaac954868b60118a10", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "5.5", "viewport": "phone", "revision": "f00aec4fc0dffcbf6d6405d1393060411fb9aa8089d96fd0eee6833a15a90bd0", "decision": "approved", "date": "2026-12-30"},
  {"subject": "notes", "stage": "running", "stateId": "5.6", "viewport": "phone", "revision": "39cb834c9f8b7cc8c96633f4b32cc649cea8bb412d52c8f55c6d82b82da69a79", "decision": "approved", "date": "2026-12-30"}
]
```
