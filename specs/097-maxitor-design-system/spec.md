# Feature Specification · Maxitor design system

**Feature Branch** `feature/issue-123-maxitor-design-system`

**Created** 2026-12-29

**Status** Clarified · The catalog design and constitutional wording await maintainer review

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
- **FR-006** Shared icons, change marks and filter signs MUST use their production sources. Generated examples MUST agree with those sources. Every canvas MUST show exactly one moving field of dots. A page without a canvas MUST retain its intended frame background. Styles from sign-in, the frame, timeline, panel and diagrams MUST stay within their intended scope.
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
