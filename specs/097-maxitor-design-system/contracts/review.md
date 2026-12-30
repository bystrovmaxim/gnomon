# Review contract · Reuse, additions and checks

[Design records](../data-model.md) · [Verification guide](../quickstart.md) · [Repository rules](../../../AGENTS.md)

## Author and reviewer

Use `docs/design-system/` as the shared procedure. Provide `maxitor-ui-author` and `maxitor-ui-review` project skills in `.claude/skills/`, `.cursor/skills/` and `.dsh/skills/`. Describe ordinary tasks in their activation text. Route matching requests through the project instructions, including AGENTS-based clients and the always-applied Cursor rule. A manual contributor follows the same guide and commands. Keep one procedure and short links from each integration.

| Stage | Required output for an interface change |
| --- | --- |
| Specify and clarify | Identify affected screens, states, viewport pairs, nested surfaces and who decides the design. |
| Plan | Map controls and placement to catalog IDs, identify gaps and existing consumers, select examples and record how to compare them. |
| Tasks | Sequence proposals, admission, mockups, decisions, production work and evidence. Assign checks to the phase that changes the behavior. |
| Checklist and analyze | Flag an uncovered control, private copy, absent decision or untestable interaction. Distinguish a future approval step in a plan from missing evidence for work already performed. |
| Implement | Read the production sources, record explicit decisions and check readiness before crossing each boundary. Follow the same sequence on the short convergence path. |
| Review | Reproduce the states from the checkout. Compare each nested surface, interaction, keyboard path and viewport. Record observed differences and any pending maintainer action. |

Use the project override mechanism for conditional Spec Kit template sections. Keep non-UI work free of design paperwork. Test that all installed integrations and the repository instructions still reach the same guide after template resolution. In separate fresh sessions, request a design, an implementation and a review without naming a skill. For “Implement the approved owner screen”, the author must find the catalog entries and verify the recorded approval before editing production code.

## Future plugin reviews

Use the approved catalog for each screen in the plugin's own Spec Kit folder. Start with the relevant scenarios from [the concept model](../../059-maxitor-concept/ux.md). Identify the initial tab, deep links, Back, enabled commands, unavailable states and supported Now, comparison and Follow interactions. For each visible command, name the [core capability](../../../docs/plugins/core-api.md) or plugin action, its owner, navigation entry and panel hook, required identity, permissions, time and write constraints, and error state. Flag missing shared capabilities before coding.

| Plugin | Review exercise |
| --- | --- |
| Backbone #144 | Find the existing person marker. Show assigning and changing an owner, including a long name and a read-only state. |
| Landscape #22 | Compare list, C1, C2 and container controls. Check the container when graph integrations are absent. |
| Container Graphs #77 | Start from a container. Compare diagram tools, time controls and embedded navigation against the same production entries. |
| Graph Preview #148 | Review independent opening by link and reuse the diagram controls without a container or organization graph history. |

Repeat the review when a later screen is introduced. Verify the installed plugin and the approved mockup together in that plugin's issue.

## Admission on one branch

1. Search the inventory by behavior. Try an existing element, supported variant and composition. A different label or data set reuses the control. A local page arrangement still needs screen review.
2. For a real gap, show only the candidate with its owner, alternatives, placement, interaction and states on both sizes. A pending or declined proposal remains isolated. The maintainer decides in chat.
3. Record the decision in the working specification. Implement the approved shared definition, register its live example, document usage and add regression tests. Run the targeted tests and record [test evidence](#tested-revision). Keep the tests executable in the producer's normal suite.
4. Only then may a consuming mockup reference the new entry. Record its own screen approval before production implementation. Stay in the same issue and PR. Two consuming screens reference the same entry and have separate review scopes.
5. When changing a shared definition, list affected consumers, preserve previous supported states, update the usage rules and examples and check each affected scope. Remove obsolete active implementations. A retired mockup can remain historical evidence.

For #123, inventory existing producers first. If the catalog itself needs a new element before its host exists, follow steps 1–3. Register an `exampleId` and mount its production binding in isolation with demonstration data. Exercise both sizes, document usage and record passing tests before the catalog mockup uses it. The finished catalog mounts that same binding under the same ID.

Present the catalog and its menu as an interactive mockup and then the running catalog for acceptance. Capture decisions from the first phase that needs them, including before the checker itself exists. Reconcile all current records when the checker lands. Never generate retroactive approval for the pre-existing inventory or the 36 historical Notes scenarios. Record current corrections under #123.

## Reviewed revision

Use one `design.json` beside each participating `spec.md`. A subject declares its preview files, shared visual dependencies, actual scenario source and affected implementation paths. Use the same enumerated cases to drive the preview and to compute the required state and viewport pairs. Identify the corresponding cases in standalone HTML, including menu states and nested dialogs. An entirely removed subject or case remains visible in the base comparison.

Compute a separate SHA-256 `revision` for each required pair. Encode `subject`, `stage`, `stateId`, `viewport`, the case definition for that viewport, the consumed variants and their visual revisions, and the reviewed preview, styles and assets as deterministic UTF-8. Sort paths relative to the repository and include the content and transitive visual dependencies used by that pair. Exclude other cases, the full list of pairs, decisions, dates, logs, commit IDs and unrelated prose.

Separate case inputs from shared content, including in a single HTML preview. Adding a phone drawer leaves an independent desktop revision valid. Approval of the new phone pair completes coverage. Changing a shared style reopens every pair that uses it. For a component proposal use its isolated preview inputs so implementing it preserves the proposal revision. For running acceptance include the delivered visual sources for the pair. Compare the implementation with the approved mockup separately.

Match the [decision records](../data-model.md#design-scope-and-maintainer-decision) by subject, stage, state ID, viewport and revision. Require one current `approved` decision per required pair. Report duplicates, missing or extra pairs, conflicting decisions, missing files and changed inputs. Keep dated superseded decisions separately as history. A matching record proves coverage only. Software cannot verify the chat decision or infer visual acceptance.

## Tested revision

Check the test paths and commands in `design.json` against the producer's suite and the catalog binding independently of the [result record](../data-model.md#comparison-and-verification-evidence). For each required command compute a separate SHA-256 `testedRevision` over the subject ID, command and sorted repository-relative paths with the current contents of the implementation, example binding, fixtures and tests, including their local dependencies. Exclude the result record, approval text and commit ID.

Record the revision used for the run. Recompute it locally and on the PR. Reject missing inputs, missing or conflicting results, a failed command or a stale digest. With the preview fixed, changing the producer, binding or a test must invalidate its earlier result. Rerun the affected tests before use. Reviewers verify the actual order of approval, test execution and first use from the recorded walkthrough.

## Local and PR interface

Run `node scripts/check-design-system.mjs --base <git-ref>` from the repository root with Node 22. This read-only command reads tracked files and relevant working-tree additions, including untracked mockups. Compare against the merge base with the target branch. A missing base or unreadable input is an explicit failure. Report each affected pair and its calculated revision, gaps in coverage and stale test evidence without modifying approvals or regenerating files.

| Independent input | Reject | Direct the author to |
| --- | --- | --- |
| Existing icon synchronization functions, token styles and known private renderer patterns in first-party UI and mockup roots | Stale or missing generated blocks, copied renderers and known text or CSS substitutes | The exact production source, entry and applicable sync command |
| Producer declarations in panel exports, frame and scale controls, viewer and diagram control surfaces, tokens and variant definitions | New unregistered shared control or variant, duplicate primary ownership, missing binding, state, usage link or declared test | The producer and missing catalog field |
| Base and working-tree UI paths, preview cases, design records and supplied revision inputs | Unmapped new screen or changed visual surface, erased required record, pending or declined use, mismatched digest, uncovered phone state or obsolete reference | The feature, subject, affected pairs and review step |
| Catalog bindings, guide anchors, workflow pointers and named test evidence | Dead links, divergence across skills, use without current admission or missing, stale or failed test evidence | The owner, matching guide, required command and current tested revision |

Use a finite list of producer roots and known patterns from the phase 1 inventory. Enumerate exports and supported variants independently of the catalog, including new files under those roots. Classify nonvisual helpers explicitly. Compare deletions and renames against the base even when registration files disappear. Preserve the unchanged historical baseline. Existing checks for generated assets still apply to all covered mockups. A change to an internal implementation that preserves the design requires a mapping and regression evidence, without changing its reviewed preview. Reviewers inspect novel lookalikes, composition quality, accessibility, actual chronology and any behavior that static checks cannot prove.

Exit zero for a consistent change. Return nonzero with path or screen, rule, expected source and remedy on failure. Never write a decision. A static result and evidence of a past test cannot replace the actual producer tests or the maintainer's review.

Invoke the same command in the local runner and in the unconditional `changes` job of [CI](../../../.github/workflows/ci.yml) with the actual base and PR tree. Use full history and no application install, secret, browser, local feature pointer or agent. Run even when only a specification, mockup or documentation changed. Keep existing heavy job selection. Exercise the job wiring, reporter and individual violations with disposable fixtures. The stand walkthrough and pushed-commit browser checks remain distinct evidence.
