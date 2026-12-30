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

## Design approval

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
