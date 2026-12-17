# Feature Specification · Shared diagrams for Maxitor and its plugins

**Feature Branch** `feature/issue-145-shared-diagrams`

**Created** 2026-12-17

**Status** Clarified

**Input** [Issue #145](https://github.com/bystrovmaxim/gnomon/issues/145) · Step 14 of [Maxitor plugins](https://github.com/bystrovmaxim/gnomon/issues/72)

A developer fixes how Maxitor draws two relationships between the same objects. A plugin author should be able to adopt that fix by updating a library, with no need to rebuild the diagram from scratch. Readers should recognize the same objects, controls and relationships in the viewer and in a plugin.

The first consumer is the existing viewer. Two small Maxitor test plugins demonstrate how each consumer pins its own drawing library version. The viewer keeps its present data sources, server calculations and interaction with the browser. A user can keep working from a saved link without converting any graph or installing anything new.

A **host** is the viewer or plugin that chooses the data a reader may see and what the reader can do. The **library** draws that data, handles interaction within the diagram and reports what the reader did. Maxitor already provides navigation, history, presence and Follow. A plugin uses these facilities and checks which records its reader may access.

## Scope of this increment

Move the current drawings into one versioned package. First prove that the viewer still works after each move. Then reuse the same package in Diagrams A and Diagrams B. Use existing Maxitor services for installation, history and collaboration. Only the diagram bindings, bundled example data and local demo offers belong to the integration work.

Change the drawing library version only in a test build of Diagrams A. Keep the original Diagrams B build on R1. Installing the two examples through the marketplace is a separate check. Updating installed plugins is outside this issue.

## Clarifications

### Session 2026-12-17

- Q: Which tools come with a diagram in a Maxitor plugin? → A: Each plugin gets the existing tools for that diagram in the standard Maxitor panels. Customizing the set of tools is outside this release.
- Q: Where do the two test plugins get their diagram data? → A: Each plugin ships with the same example from the real Maxitor graph, with two fixed revisions for comparison. Neither needs a running graph viewer server.
- Q: Where should the two test plugins be available? → A: List both in the local `demo` marketplace for manual installation. Keep both out of the production marketplace.
- Q: How do we verify that plugins choose their library versions independently? → A: Build both with R1. Rebuild only A with R2, then restore its R1 pin and rebuild A again. Use isolated build directories and the same graph inputs.
- Q: Who can view and compare the two example revisions in each test plugin? → A: Every active member of the organization can view and compare both revisions. Verify restricted access separately in automated tests.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Trace an invitation in the existing viewer (Priority: P1)

An architect opens a saved link, investigates who can accept an invitation and compares two revisions. The architect needs to be able to trust the diagram and the revision it describes.

**Why this priority** Every current reader depends on these diagrams. An incorrect relationship, a lost selection or an interaction that exceeds its performance budget would make the change a regression even if the new plugins worked.

**Independent Test** Before moving any drawing behavior, record the following journey in the current viewer using the [Maxitor example graph](../../packages/maxitor/maxitor-web/graph.json). Repeat it with the same graph, saved addresses, settings and viewport in the candidate. Use two fixed revisions of this example for the comparison. Both test plugins carry the same pair. This test requires neither test plugin.

| Diagram | What the reader does | What must match the reference |
| --- | --- | --- |
| Full map | Find `OrganizationDomain`, zoom in, filter a kind, zoom out and return | The outline, visible objects, positions, counts and the detail revealed at each level |
| Entity relationship diagram (ERD) | Inspect `InvitationCoreEntity`, change grouping and fold and reopen a frame | The three relationships to `UserCoreEntity` remain distinguishable by `invited_by`, `accepted_user` and `decided_by`. Fields, endpoints and frames match in every layout. |
| Use cases | Inspect `AcceptInvitationAction` in the organization and in the whole system | `AccountRole`, the action, their connection, other visible actors and the directions of relationships |
| Lifecycle | Open the invitation's status and follow `sent` to `accepted` | The same initial state, outcomes, transitions, entry and exit marks |
| Events | Find `InvitationAcceptedEvent` from the domain, event and emitting action. Open and close its connections. | The same event fields, connections to the domain and `AcceptInvitationAction`, visible neighbors and counts |

**Acceptance Scenarios**

1. **Given** a permitted source and a saved address, **when** the reader opens it, changes diagrams and reloads, **then** the viewer restores the same source, moment, diagram and settings as the reference.
2. **Given** two revisions with a renamed object, an added relationship and a removed object, **when** the reader switches between One, Diff and Side by side, **then** the proper revision appears on each side, including on a narrow screen. Each supported comparison preserves the change signs, counts, filtered order and before and after details.
3. **Given** a large graph, **when** a reader opens, filters and navigates it, **then** the map reveals detail progressively, the 1,000-table ERD remains usable and every timing satisfies SC-006.

### User Story 2 - Show familiar diagrams in a plugin (Priority: P1)

A plugin author needs a diagram in a Maxitor page. The author chooses a permitted example, opens the diagram and uses the reader's selection to show the corresponding record. The diagram comes with its existing controls in Maxitor’s standard panels. For example, the ERD already offers filters, layout selection, logical and physical grouping, and folding.

**Why this priority** Sharing one maintained library lets future plugins adopt the viewer's behavior without duplicating it or depending on each other.

**Independent Test** On a clean local `demo` stand with the graph viewer server stopped, open the Maxitor marketplace as an organization administrator. Confirm that both test plugins are listed and install one manually. Sign in as an ordinary active member of the organization. Open all five families from the bundled Maxitor example, navigate each diagram and select a known object. Open both revisions and compare them using Maxitor’s standard history controls. Inspect the identity received by the plugin and the details it chooses to show. Repeat with the other plugin installed alone.

**Acceptance Scenarios**

1. **Given** an active organization member using an installed test plugin, **when** the reader opens each family, **then** the plugin displays the expected objects and connections using its chosen library release. The reader gets the same tools as in the current viewer for that diagram and data. The plugin needs no other diagram plugin or separate installation of the library.
2. **Given** a diagram with distinct relationships between the same two objects, **when** the reader selects one relationship and clears the selection, **then** the host receives one selection identifying that relationship and one clear. It can open the correct details.
3. **Given** a test reader with access only to revision A, **when** the test opens A's date in Maxitor's One mode, **then** the diagram and its standard controls work without comparison or any request for revision B. In a separate check, a direct link to B is denied without displaying either revision.
4. **Given** incomplete data for one diagram, **when** the plugin supplies corrected data, **then** the same region displays the diagram without a page reload. A failure never appears as a deliberate clear.

### User Story 3 - Follow a colleague on a Maxitor diagram (Priority: P1)

Anna is already viewing an invitation in a plugin. Boris starts following Anna from the people shown in Maxitor. He can see what she is pointing at on a smaller screen, look elsewhere, then return to her view. Vera is working independently on the same page.

**Why this priority** A diagram in a plugin must behave like the other Maxitor pages. People already know how to find a colleague, follow them and return to independent work.

**Independent Test** Use three signed-in people in one organization. Start on a standard Maxitor page and follow Anna into one test plugin. Repeat in the second plugin. Use the [existing Maxitor Follow journey](../../docs/plugins/tutorial/12-presence-and-following.md) as the reference. For each diagram, point at a known object before and after zooming, resizing and moving the view.

**Acceptance Scenarios**

1. **Given** Anna and Boris on a permitted page, **when** Boris starts Follow from Maxitor, **then** the same page remains open with the standard participants and controls. Neither person has to join another session. Vera sees no group pointers or changes to her page.
2. **Given** different screen sizes, **when** Anna points at, clicks or focuses a visible object, **then** Boris sees the feedback on that object in the correct diagram and comparison pane. A remote click never performs the action for Boris.
3. **Given** Boris is following, **when** Anna pans, zooms, changes a filter or opens a supported historical comparison, **then** Boris follows her permitted view without double movement. He can pan away and return to the latest frame with the standard control.
4. **Given** a shared card, **when** Boris can read its object, **then** the card shows the details permitted to Boris. If Boris loses access to the object while the page remains accessible, its details and pointer disappear immediately and Follow continues on the page. If Anna opens a page Boris cannot access, he stays on his last permitted page.
5. **Given** an active Follow, **when** Anna switches her active tab or reconnects, **then** Maxitor applies its existing rules. The following tab remains read-only until Follow ends. Stopping Follow keeps the page usable with its current view.

### User Story 4 - Inspect two diagrams without mixing their data (Priority: P2)

An analyst keeps two diagrams open. Each contains an object with the same identifier, but their captions and permitted details differ. The analyst changes the first diagram while the second remains in use.

**Why this priority** A delayed result or shared selection could put the wrong details in front of a reader. Side by side also depends on keeping both revisions distinct.

**Independent Test** In one test plugin open two independent regions with overlapping identifiers, different labels and different settings. Delay a detail read in the first region, replace its input, hide and resize the other region, then close the first. Repeat with permission withdrawn during a read in a separate automated test.

**Acceptance Scenarios**

1. **Given** two independent regions, **when** the reader zooms, folds, filters or selects in one, **then** the other keeps its own appearance, position and selection. Keyboard actions affect only the focused region. Surrounding page controls still work.
2. **Given** a hidden region, **when** the host reveals it at a new size, **then** the drawing fits its region and a pointer selects the object it is over.
3. **Given** work in progress, **when** the host replaces the input or revokes access, **then** the old drawing and details disappear immediately. Late results cannot change either region, even if the new revision has the same name.
4. **Given** a closed region, **when** a delayed result arrives or the reader uses the remaining region, **then** the closed region produces no activity or notifications.

### User Story 5 - Change the drawing library in one plugin (Priority: P2)

A plugin author wants to try a drawing fix in Diagrams A while Diagrams B continues to use its verified library release.

**Why this priority** Each consumer chooses when to adopt a library change.

**Independent Test** Run the two example builds outside the checkout using the same two graph revisions. R1 and R2 identify releases of `gnomon-graph-viewer`. Use an isolated copy of A's build inputs. Run both examples and inspect the rendered results.

**Acceptance Scenarios**

1. **Given** A and B built with R1, **when** the author changes only A's library pin to R2 and rebuilds A, **then** A loads R2 and the unchanged B build still loads R1. Both draw the expected example.
2. **Given** an altered drawing asset and its original approved digest, **when** the author verifies the library inputs, **then** the build rejects the mismatch and preserves both valid outputs.
3. **Given** A built with R2, **when** the author restores the R1 pin and rebuilds A, **then** A loads the original R1 library contents and reproduces its reference drawings. B remains unchanged throughout.

### Edge Cases

| Condition | Expected result |
| --- | --- |
| A permitted filter matches nothing | Show a valid empty result and allow the reader to remove the filter. |
| An identifier occurs twice in the same set of objects, or a required relationship endpoint is missing | Identify the invalid part within that view. Draw no invented connection. |
| The same label belongs to two objects, or a label changes between revisions | Resolve selection and comparison by identity. A rename preserves the identity. |
| A comparison has no examples of one change kind | Keep its production sign in the filter. Distinguish a deleted element from an unchanged one. |
| A detail read fails or the reader loses permission | Distinguish the two outcomes. Clear restricted content and let the host decide whether to retry. Never try another source automatically. |
| An older drawing finishes after another source with the same identifiers has opened | Discard the result and any notification belonging to the old input. |
| A required drawing asset is unavailable or the device cannot draw a view | Give the host a recoverable failure for that view. Other diagrams and host controls remain usable. |
| A label contains markup or a link | Display it as data. The host controls navigation. No code or external request results from the label. |
| A drawing asset differs from its approved digest | Reject the altered input before bundling it. Leave the verified builds intact. |
| A returns to the earlier library release | Verify the original R1 source and asset digest in the rebuilt A. |

## Requirements *(mandatory)*

### Functional Requirements

#### Existing behavior

- **FR-001** The current viewer and the two test plugins MUST use one maintained implementation for the full map, ERD, use cases, lifecycles and events. The library MUST have its own release identity and work without a separate marketplace installation, running service or permission grant.
- **FR-002** The viewer MUST keep its existing drawing and layout behavior, data sources, diagram requests and responses, server calculations, progressive loading and saved addresses. Existing graph producers, tools and stored versions MUST keep working without conversion or a new preparation step.
- **FR-003** Each family MUST retain the layouts, grouping, filtering, folding, expansion, hover, details, pan, pointer-centered zoom and selection it currently supports. The library MUST supply each family’s existing controls through the standard Maxitor panels. Their availability follows the current rules for the data, permissions and mode. This release adds no plugin settings for hiding, replacing or adding diagram tools. Use the production styles, icons and change signs. Preserve the signs for absent change kinds and the distinction between removed and unchanged objects.
- **FR-004** The host MUST choose the source, scope, moment and ordered pair of revisions. A plugin MUST use Maxitor’s existing Now and comparison controls for the modes it supports. The library MUST preserve identities, change totals, original values, positions and filtered step order for supported comparisons. Keep each side's data separate when the screen can show only one side at a time.

#### Maxitor integration

- **FR-005** The library MUST define a typed, versioned contract for the data and interactions of each family. A host supplies authorized inputs and chooses how to read further details, navigate and display them. Each test plugin MUST include the same two fixed revisions of the Maxitor example graph from Story 1 and supply only the data the reader may access. Opening, comparing and following these diagrams MUST work without contacting the graph viewer server. A selection MUST identify the viewer, source, scope, revision, comparison side where applicable and exact object or relationship. A deliberate clear and a read failure MUST be distinct.
- **FR-006** Plugin diagrams MUST use the [standard Maxitor collaboration and camera behavior](../../docs/plugins/responsibilities.md). Maxitor manages participants, the active tab, Follow, history, gestures, shared movement and return to the leader. The diagram MUST identify its visible bounds and locate permitted objects consistently as the drawing changes. Panning, pointer-centered zoom, focus, selection and card placement MUST remain accurate when the Maxitor page resizes or opens a side panel. Opening a diagram MUST add no separate collaboration session, connection, entry flow or duplicate controls.
- **FR-007** A local gesture MUST have one effect. A movement, focus change or selection applied by the host MUST NOT be sent back as a fresh user action. Pointer and click feedback MUST stay with the correct object and pane across screen sizes. Remote feedback MUST never repeat a click or write data.
- **FR-008** Once a test plugin is enabled, every active member of its organization MUST be able to open both example revisions and compare them. Installation remains an administrator action. The plugin MUST use the current reader's access when resolving a shared object, historical value, tooltip or card. Follow MUST respect the standard group, organization, tab and read-only rules. A viewer without access MUST receive no restricted details or location from the diagram. When access is withdrawn, remove the old content immediately and ignore pending results.
- **FR-009** Independent diagrams MUST keep their own position, focus, filters, appearance, selection and pending work. Only explicit host coordination may link them. Replacing the input MUST invalidate prior results, even for identical identifiers. Closing a region MUST release its resources and stop further activity.
- **FR-010** The host MUST distinguish loading, an empty result, invalid or unsupported data, denied access, a failed read and unavailable drawing resources. Each failure MUST stay local to the affected view and permit retry or replacement. Diagnostics MUST omit credentials and protected content. Display supplied text safely and preserve the original inputs.

#### Delivery and evidence

- **FR-011** Each plugin MUST carry the sources and assets of its selected library release, declare the exact version and content digest, and install independently through the normal Maxitor dependency, integrity and build checks. Installation MUST work outside the development checkout. The local `demo` marketplace MUST offer both test plugins for separate manual installation through the standard Maxitor flow. Preparing the demo MUST NOT install either plugin automatically. The production marketplace MUST list neither test plugin.
- **FR-012** An automated build check MUST pin the drawing library independently for each test plugin. Build A and B with R1, then rebuild only A with R2 and again with R1. At each step verify the library actually loaded by each example and its drawing on both graph revisions. B’s pin, build and drawings MUST remain unchanged. Reject modified library contents that fail the approved digest check.
- **FR-013** Before extraction, record the current viewer's behavior, inputs, representative images, versions, environment and individual measurements. Compare with the candidate under matched conditions. A regression in SC-001 through SC-006 MUST block release. On 2026-12-18 the maintainer accepted only the seven measured SC-006 misses in the [phase 5 report](verification.md) for build `0b93a5e97475`. The checks retain their original results. Keep baseline failures visible separately.
- **FR-014** Every release MUST include complete documentation linked from the package README for Maxitor developers, plugin authors and maintainers. Cover prerequisites, supported versions, installation, how to find and install both test plugins in the local `demo` marketplace, all public inputs, options, defaults, results, notifications, failures and recovery. Supply runnable Maxitor examples with expected outcomes for every family, comparison, permissions, Now, Follow, selection, camera, resizing, simultaneous views and cleanup. Explain styling, icons, drawing assets, background work, keyboard use, accessibility, troubleshooting, dependency checks, version compatibility and migration. Show how to change and restore the library pin in one plugin, rebuild it and verify which release each example loads. Identify tested combinations. Include a maintainer walkthrough for adding a diagram family to the package. Trace a working family from a typed scope through authorized reads, drawing, interaction, tests and the reviewed consumer pin. Explain when a new scope on an existing family is sufficient. No runtime registration API is required.

### Key Entities

- **Diagram input** — the authorized content of one family for a source, scope and revision. A comparison names two revisions in order.
- **Diagram element** — an object or relationship identified independently of its caption. Multiple relationships may have the same endpoints.
- **Viewer instance** — a region on one page with its own input, interaction state and lifetime. The host can coordinate two regions for comparison or Follow.
- **Shared location** — a visible object's identity and position within the relevant page, diagram and pane. Each participant resolves it against their permitted data.
- **Library release** — a versioned set of drawing sources, assets, documented behavior and verification evidence. Each consumer records exactly which contents it carries.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 · Viewer parity.** Complete the Story 1 journey in all three project browser engines. Check all five diagram families, every ERD layout in logical and physical grouping (ten combinations) and supported comparison modes on wide and narrow screens. Match visible identities, fields, endpoints, groupings, labels, change signs, counts and step order. Compare images at the same size. Require zero unexplained changes in placement, clipping or controls and zero broken saved links or existing sources.
- **SC-002 · Native collaboration.** Run Story 3 with a leader, a follower and an independent person across all five families in both test plugins. Use different viewport sizes, including a phone, and both panes of a supported comparison. Require correct object and pane for every visible pointer, focus and click. Require zero duplicate sessions, controls, repeated gestures, feedback loops, unintended writes, disclosures or changes to the independent reader. Check detach, return, active-tab changes and Stop. Exercise denial, revocation and recovery in separate automated tests. Check that reconnecting within the existing Follow window restores the correct view and leaving Follow returns control. Follow the rules of [Maxitor presence and Follow](../088-presence-following/spec.md).
- **SC-003 · Reuse.** In each test plugin open, pan, zoom and select in all five families. All ten exercises must match the current viewer for visible objects, relationships and available diagram tools under the same conditions. Check that each tool appears once and has the same effect. A single selection followed by a clear must produce exactly the corresponding two selection notifications. Exercise the three invitation relationships separately. Verify that an ordinary active member and an administrator can each open both revisions and see the known changes in each plugin. In separate automated tests, allow the reader only one revision and require zero data from the other. Verify that nonmembers and former members receive no diagram data. Require zero requests to the graph viewer server during the plugin exercises in SC-002 and SC-003.
- **SC-004 · Isolation and recovery.** Complete 20 cycles of opening, resizing, replacing and closing one of two viewers. Require zero misdirected interactions, stale results or activity after close. After each cycle the number of active viewers returns to its previous value. Exercise every edge case. Each affected view must recover after correction without reloading the page, losing the other view or changing input data.
- **SC-005 · Independent library versions.** Verify two local demo offers, zero automatic installations, manual installation separately and together, and zero production offers. Two clean builds from the same library inputs must carry identical library contents. In the isolated build check observe A/B on R1/R1, R2/R1 and R1/R1. Verify the loaded library versions and digests, unchanged graph hashes and expected drawings at each step. B is built once and its artifact digest stays identical. A modified drawing asset with the original declared digest must fail verification.
- **SC-006 · Performance budgets by operation.** Compare production builds of the current viewer before and after extraction on the same hardware and browser version with the same data, viewport, layout, cache state and actions. Use the [large map](../040-full-graph-map/spec.md) and one [large ERD](../071-erd-frames-folding/spec.md) targeting 1,000 tables (SC-007), with 1,020 tables in 30 whole copies of the fixed model. Measure first picture, longest pause, filtering, folding, detail opening and pan and zoom frame times where applicable. For existing shared interactions, also measure the observer’s frame intervals during movement and the time until a change is visible to the observer. Record five matched pairs for each condition. Compare each unrounded median with its own paired reference under the [agreed budgets](contracts/verification.md#operation-budgets). Allow up to 2 ms for mean frame intervals, 16.7 ms for worst frame intervals, pauses and visible reactions, and 100 ms for the warm first picture and layout settling. Allow 3% for cold map preparation, capped at 2 seconds. Overview bytes must not increase. Report all differences. Improvements in other operations cannot offset a failure. Retain all previously met targets and require the 1,000-table ERD to draw completely and remain interactive.
- **SC-007 · Reproducibility.** Match the guide against the entire public contract and require 100% coverage, zero broken internal links and the expected result for every example. A plugin author using only the distributed materials and documented prerequisites on a clean stand can open all five families, use Follow, recover from a malformed input, run two diagrams, install both plugins and repeat the library version check without assistance or changes to normal installation checks.

## Assumptions

- The current viewer and the existing [Maxitor integration rules](../../docs/plugins/core-api.md) define the starting behavior. Retain how the viewer works while using Maxitor's standard page mechanisms in plugin contexts. No redesign of the viewer, collaboration system or server data path is planned.
- The two small plugins are test consumers. The two example graph revisions stay fixed across the R1 and R2 library releases, so a release change can be tested with identical data. [Container Graphs](https://github.com/bystrovmaxim/gnomon/issues/77) and [Graph Preview](https://github.com/bystrovmaxim/gnomon/issues/148) will have their own product designs and implementation tasks. They may adopt the library independently.
- The [existing large ERD gaps](https://github.com/bystrovmaxim/gnomon/issues/87) remain separately tracked. The same operation budgets apply to measurements that already missed a target.
- Third-party website embedding, graph export for publication and a standalone website distribution are outside this issue.
