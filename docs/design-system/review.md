# Review a Maxitor interface

[Catalog and entry points](README.md) · [Core and plugin responsibilities](../plugins/responsibilities.md) · [Review exercises](../../specs/097-maxitor-design-system/review-exercises.md)

Use this procedure for a mockup, a change to an existing page or an implementation request. Authors and reviewers can follow it by hand from a clean checkout. Keep the proposal, shared implementation and consuming screens in the same issue, branch and pull request. A verified addition can be used on that branch before a release or merge.

## Start with the catalog

Open the catalog from the [guide](README.md) or choose **Design system** in the account menu. The direct link works signed out. All examples use demonstration data. Search by production name or entry ID. Read **Usage**, **States** and **Implementation**, inspect **Source files** and try the example at desktop and phone widths. Use **Expand** for the full window and **Reset** to repeat the case. Check the [entry definitions](../../packages/maxitor/maxitor-core/web/components/design-system/catalog/) and actual consumers before drawing.

### Reuse an owner marker and filter

An **Owners** filter can reuse the **Authors** interaction with new words and data. Search for `panel.person`. In **Long content**, compare Mina Park de la Cruz Richardson with Lee. The [person marker](../../packages/maxitor-panel/src/content/PersonDisk.tsx) takes the initials of the first two words and uses grey for a missing palette colour. Keep a readable name beside it. In `DataTable` (`panel.list`), set the column’s `kind` to `person` to reuse the [person cell](../../packages/maxitor-panel/src/content/DataTable.tsx). For a list filter, keep `panel.choice-filter` and supply the page's keys and labels.

```tsx
import { PersonDisk, type ChoiceFilter } from "@maxitor/panel"

const owners: ChoiceFilter = {
  title: "Owners",
  param: "owner",
  search: "Find an owner",
  rows: [{ key: "member-7", label: "Mina Park", colour: "teal", mark: "MP" }],
}

export function Owner() {
  return <><PersonDisk name="Mina Park" colour="teal" /> Mina Park</>
}
```

Pass `filters={[owners]}` to `PanelPage`. Switching that row off hides Mina's records. An omitted parameter selects all rows and an empty value selects none. In the catalog, choose **Empty** for `panel.choice-filter` and use **Clear filters** to recover the ten sample cards. See the [example binding](../../packages/maxitor/maxitor-core/web/components/design-system/PageExamples.tsx) and [filter types](../../packages/maxitor-panel/src/shell/types.ts).

### Compose a screen

Assigning an owner writes a record. Compose `panel.button`, `panel.dialog`, a list of eligible people with `panel.person` and a confirmation action. Let the plugin decide eligibility, validate and save. Leave the marker and dialog unchanged. This arrangement needs its own screen review. A supported variant such as the dialog's phone sheet keeps its existing ID. A new reusable interaction within the same control requires a proposed variant. A distinct interaction with its own contract may need a new shared element.

Use `PanelPage` for placement. Keep page filters at the upper left, view tools at the lower left and page actions at the upper right on desktop. In comparison the change stepper takes the actions' place. Check the phone arrangement, including the keyboard. Use one camera and one moving dot field per content region. An embedded diagram already supplies its projected canvas.

### Reject a substitute

Reject a hand-drawn minus over a red circle. It bypasses the production disk and can disappear when a category has no rows. Use `panel.status` and [`changeFilterRows`](../../packages/maxitor-tokens/index.ts) with the statuses present. Calling `changeFilterRows(["changed"])` keeps all four signs visible. Only the absent labels fade. Use `StatusDisk` or `StatusIcon` in React. Standalone HTML embeds the [shared disk source](../../packages/maxitor-tokens/status-disks.js) through the sync script. Use the core's [tree marks](../../packages/maxitor/maxitor-core/web/components/frame/treeMarks.tsx) in mockups. Regenerate a stale block with `--write` on its corresponding script, then check the diff. Remove the obsolete drawing.

## Admit a missing behavior

Suppose an editor must fill a range of rows with different proposed owners, review each change and undo the last fill before saving. This is a hypothetical exercise. A single dialog can assign one person to several items. A table can display the result. The gap is keyboard range selection with a reversible preview.

1. **Propose in isolation.** Describe the gap, attempted entries and variants, alternatives, proposed owner, placement and intended consumers. For example, compare repeated dialogs with a range editor inside a dialog. Show only the candidate with sample rows, arrow keys, range extension, touch selection, undo, cancellation, a long name and a read-only row. Show both sizes. Propose `@maxitor/panel` as owner of the reusable range interaction. Keep assignment rules and writes in the plugin. Resolve competing proposals to one definition or explain the distinct interaction that warrants another variant.
2. **Obtain component approval.** Register the isolated candidate as a `component` subject and ask the maintainer to review its interactive states in chat. Record the exact decision before implementing it in a shared producer. Keep a pending, declined or revised proposal isolated. A declined candidate can be revised or dropped in favour of an existing composition.
3. **Implement and verify.** Add the approved producer and supported variants, one catalog entry or variant under its existing ID, a working example, usage guidance and regression tests in the producer's normal suite. Register the [scenarios and binding](../../packages/maxitor/maxitor-core/web/components/design-system/scenarios.ts) and mount the production renderer with local sample data. Check both sizes. Run the required tests and record current passing results. During initial catalog development, exercise the registered binding in isolation and keep that same `exampleId` in the finished host.
4. **Check admission before first use.** Match the current component decisions, shared sources, live example, usage link and passing test evidence. Any missing item holds the addition back, even with an author-set `ready` flag. Only the inventoried production baseline predates this process. A new variant on an existing entry goes through all four steps.
5. **Review each screen.** Once admitted, use that one definition in the queue mockup and the roster mockup. Present each interactive screen to the maintainer and record its own `screen` decision before implementing it. Approval of the queue leaves the roster pending. Compare each implemented screen with its approved mockup. The catalog itself also requires separate `running` acceptance on both sizes for issue #123.

## Keep the evidence with the feature

Use the feature's own `specs/<feature>/` folder. The [data model](../../specs/097-maxitor-design-system/data-model.md), [design scope](../../specs/097-maxitor-design-system/design.json) and [scenario file](../../specs/097-maxitor-design-system/mockup/scenarios.json) illustrate the format.

Keep the inputs and the output of a proposal distinct. In the example the `range-fill` subject lists the existing controls it uses in `entries`. It declares its new control in `"provides": [{"entry": "panel.range-fill"}]`. For an addition to an existing control, identify the affected variants in that object as well. Link the usage page with `"usage": ["docs/design-system/page-controls.md"]`, and list the production bindings and test inputs. A consuming screen references `panel.range-fill` in its entries and links back with `"proposals": ["range-fill"]`. A second screen does the same and receives its own decision.

| File | What an independent reviewer must find |
| --- | --- |
| `design.json` | A stable subject ID and kind, preview, actual scenario source, consumed entry IDs and variants, implementation paths, proposal links, bindings, fixtures and required test commands with paths. Declare visual dependencies that imports cannot reveal. |
| `spec.md` under `## Design approval` | The maintainer's explicit chat decision in prose and a fenced JSON array. For each reviewed pair store `subject`, `stage`, `stateId`, `viewport`, `revision`, `decision` and `date`. Keep superseded decisions separately. |
| `verification.md` under `## Test evidence` | A fenced JSON array with `subject`, `testedRevision`, `command` and `result` per required command. Record `passed` only for an actual successful run on those inputs. Describe the sequence of approval, admission, first use, screen approval and comparison. |

Use [the revision calculator](../../scripts/design-system/revision.mjs) from the repository root with Node 22. This read-only example lists the two Notes 4.8 screen revisions. Substitute the current feature and select the relevant subject and state for a new review.

```sh
node --input-type=module <<'JS'
import { readFileSync } from 'node:fs'
import { reviewedRevisions } from './scripts/design-system/revision.mjs'
const design = JSON.parse(readFileSync('specs/097-maxitor-design-system/design.json', 'utf8'))
for (const pair of reviewedRevisions('.', design)) {
  if (pair.subject === 'notes' && pair.stateId === '4.8') console.log(pair)
}
JS
```

Require exactly one current `approved` decision for each required subject, stage, state and viewport at its calculated revision. Compare the actual cases in the mockup with the declared pairs. A new phone-only drawer adds one pair. A changed shared asset reopens every dependent pair. For running acceptance include the delivered sources. Keep history separate from current decisions. An issue checkbox, screenshot or passing command cannot grant approval.

Calculate `testedRevision('.', subject, command, design.dependencies)` for each declared command. Implementation, example binding, fixture or test changes require fresh results even when the preview stays identical. Reviewers check the [inputs and chronology](../../specs/097-maxitor-design-system/contracts/review.md#tested-revision). Keep an implementation-only correction mapped and tested while retaining independent approvals.

## Change or retire a definition

List affected consumers from the index, then search imports, variants, standalone examples and placements for omissions. Exercise the earlier supported states alongside the change. Update usage, examples and tests together. Reopen affected component and screen decisions when their designs change. A replacement entry lists prior IDs in `replaces`. Migrate live references, remove obsolete renderers and preserve the historical relationship. Keep previous IDs resolvable. Check for broken references, duplicate owners and cycles. Identify the successor beside any retained historical mockup and check the active screen before refreshing the example.

## Apply the procedure in Spec Kit

| Stage | Work to leave in the checkout |
| --- | --- |
| `/speckit-specify` and `/speckit-clarify` | Identify screens, commands, nested surfaces, states, viewport pairs and the design decision maker. Separate open ideas from agreed behavior. |
| `/speckit-plan` | Map controls and placement to entries, variants and production sources. List gaps, consumers and comparison cases. |
| `/speckit-tasks` | Order isolation, approval, shared work, evidence, first use, separate screen reviews and implementation. Assign checks to the phase changing the behavior. |
| `/speckit-checklist` and `/speckit-analyze` | Flag private copies, gaps and untestable cases. Distinguish a future review in a plan from missing evidence for completed work. Resolve critical findings before coding. |
| `/speckit-implement` and `/speckit-converge` | Read the production code and verify current decisions at each boundary, including on the short path. Correct the source of each discrepancy and check its consumers. |

[Repository instructions](../../AGENTS.md) and [rule 72](../../.specify/memory/constitution.md#shared-user-interface-components) apply throughout. UI guidance is conditional. Leave non-UI work on its ordinary path. The `maxitor-ui-author` and `maxitor-ui-review` skills for Claude, Cursor and DSH point to this procedure. A manual contributor can follow the table directly.

## Review from a clean checkout

1. Reconstruct coverage from the [scenario inputs](../../specs/097-maxitor-design-system/contracts/review.md#reviewed-revision), sources and records. Check every named screen and nested frame, dialog and sheet on its applicable sizes. Include keyboard focus, Escape, touch, long labels, empty selection, loading, retry, denial and read-only cases where supported.
2. Reproduce the approved mockup, running screen and catalog with equivalent data and dimensions. Confirm the installed version and sources. Compare visible controls, ownership, signs, interactions and access. Check that adjacent panels retain independent filters and cameras. Record expected and observed behavior, size, state, revision, evidence, proposed owner, correction and regression result. Keep blocked checks and pending decisions visible.
3. Run the relevant producer tests and read-only checks. For an owner filter and generated marks, the following commands run from the root.

```sh
node --experimental-strip-types --test packages/maxitor-panel/tests/filters.test.ts
node scripts/sync-status-disks.mjs
node scripts/sync-mockup-icons.mjs
```

The [local and PR check](../../specs/097-maxitor-design-system/contracts/review.md#local-and-pr-interface) runs `node scripts/check-design-system.mjs --base origin/main` when targeting `main`. Use the actual target ref with available history. Inspect the reported path, rule, expected source or missing pairs and remedy. Keep visual fidelity, accessibility, novel lookalikes, actual review order and the maintainer's judgment in the human review. See the [verification guide](../../specs/097-maxitor-design-system/quickstart.md) for phase tests and the distinct pushed-commit checks.

The command prints a revision for each affected state and viewport. On the #123 branch compared with its original base, the final summary was `Design system · 274 affected pairs · 0 problems`. The 137 screen decisions and the 137 running decisions cover the same states at two review stages. An unrelated change can have zero affected pairs.

For a new screen, declare the preview and scenarios before implementation. When you deliver the page, include its production paths in `implementation`, its entry points in `bindings`, any sample files in `fixtures` and the real verification commands and files in `tests`. Include phone-specific code in the appropriate scenario override. Import aliases and other dependencies invisible to local imports need explicit edges in `dependencies`. Keep the test result outside these inputs. The checker reads the evidence without running commands declared by a feature.

## Future plugin reviews

These four plugins are future work. The proposed commands below describe review cases. Each plugin must specify its own navigation entries, action names, authorization and errors before implementation. Start with the [concept scenarios](../../specs/059-maxitor-concept/ux.md) and [core API](../plugins/core-api.md). In that plugin's Spec Kit folder map **every visible command** to its entry, owner, panel hook or plugin action, required identity, permissions, time and write constraints, and unavailable or error state. Flag missing shared capabilities before coding.

| Future issue and initial view to try | Commands and ownership to verify | Limits and recovery |
| --- | --- | --- |
| Backbone #144 · item details | **Assign owner** and **Change owner** use `panel.person` and `panel.dialog`. The plugin lists eligible people and saves an assignment from a `PanelPage` action. The core supplies [membership and names](../plugins/core-api.md#organization-and-time). | Require a member with edit rights on this item and an eligible assignee. Try a long name, a removed member and read-only history. Preserve the previous owner on refusal. |
| Landscape #22 · system list | **Show list**, **C1**, **C2** and **Open container** use `usePanelQuery()` and `usePanelRouter()` for [page navigation](../plugins/core-api.md#page-and-address). Landscape supplies permitted systems, relationships and containers. | Check access per record and moment. Inspect a container with graph integrations absent. Keep its readable details reachable and omit unavailable graph commands. |
| Container Graphs #77 · from an authorized container | **Open graph** requests the registered destination with `useOpenPanel()` where a plugin boundary is crossed. The plugin resolves the container's permitted graph. **Fit** and **Filter** use [the diagram adapter](../../packages/gnomon-graph-viewer/src/panel/index.ts) with `DiagramPanel` and `useDiagramControls()`. **Compare** reads [host time](../plugins/core-api.md#history) through `useMoment()`. | Check the selected installation, graph permission and revision availability. Distinguish container record time from graph revision. Refuse an unavailable target without disclosing its contents. Check Back into the container. |
| Graph Preview #148 · independent link | **Open preview** asks the plugin to resolve the link and check access. **Filter**, **Zoom** and **Fit** reuse the `DiagramPanel` controls for a plugin page. Declare `NO_HISTORY` where history is unsupported. | Check the link's required identity and scope. Try an invalid or inaccessible link. Provide the authorized preview without requiring a container or organization graph history. |

For each case try direct opening, default tab, reload, Back, enabled and unavailable commands, Now, each supported comparison and [Follow](../plugins/core-api.md#follow-support-and-record-access). Verify which modes are unsupported. For a write check `useTabReadOnly()`, the selected moment, [fresh tab headers and the backend guard](../plugins/core-api.md#writes-and-private-editors), then object permissions and transaction rules. Repeat for each later screen. Compare the approved mockup with the installed plugin on desktop and phone in that plugin's own issue.
