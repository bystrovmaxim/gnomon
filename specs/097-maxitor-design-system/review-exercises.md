# Rehearse a Maxitor design review

[Shared procedure](../../docs/design-system/review.md) · [Review contract](contracts/review.md) · [Verification guide](quickstart.md#4-exercise-the-author-and-reviewer-paths)

Use these exercises for the manual walkthrough in T052 and the later discovery and enforcement checks in T062. All proposed controls, assignments and decisions below are simulations. Keep them in disposable fixtures. Record only the real observations and outstanding checks in [verification.md](verification.md). Never transfer a simulated decision into a feature's approval or test records.

## Start clean

Use a disposable checkout at the revision under review, a fresh browser profile and Node 22. Start with the [repository rules](../../AGENTS.md). Use the [catalog](../../docs/design-system/README.md) with demonstration data. Have one person act as author and another reconstruct the review from the files without the author's conversation. A solo contributor can repeat the second pass in a fresh session with only the handoff files.

For a committed revision, these Bash commands make an independent checkout and a place for notes outside it.

```sh
scratch=$(mktemp -d)
git clone --quiet --local --no-hardlinks . "$scratch/repo"
cd "$scratch/repo"
git status --short
git rev-parse HEAD
mkdir "$scratch/observations"
```

Expect an empty status. Record the revision, environment and actual checks run. Keep one fixture issue and one proposed PR throughout. Use a disposable `specs/owner-exercise/` in the copy for the design, mockups and simulated evidence. Label all simulated records as exercises. Keep the original checkout untouched. Do not publish, push or open a PR.

## Find the entry without an agent

1. Ask for "the current Authors filter with the label Owners". Open **Design system** from the account menu when signed in. Check that the [direct entry point](../../docs/design-system/README.md) reaches the same catalog without authentication. Search for `ChoiceFilter`. Inspect the source, variants and consumers of `panel.choice-filter`. In **Empty**, use **Clear filters**. Expect ten sample cards.
2. Search for `PersonDisk`. Try **Long content** at 1360 × 840 and 375 × 812. Read the name and initials of Mina Park de la Cruz Richardson. Verify Lee's single initial and grey fallback. Map the marker to `panel.person`, the `DataTable` person cell to `panel.list` and the filter row to `panel.choice-filter` with an initials mark. Expect zero new entries.
3. Ask to change an owner. Sketch only the approved parts, including `panel.button`, `panel.dialog`, a list and `panel.person`. Try Tab, Escape, touch, the phone sheet, a long label and a read-only item. Check that cancel leaves the owner unchanged and that the caller can regain focus. Treat this as a local arrangement requiring screen review. The plugin decides who is eligible and authorizes the write.
4. Ask for a private CSS badge to stand in for a removed status. Reject it. Trace `panel.status` through [the shared sign source](../../packages/maxitor-tokens/status-disks.js). Verify absent labels still have visible signs in a Changes filter.

Check the address behavior directly from the repository root.

```sh
node --experimental-strip-types --input-type=module <<'JS'
import { filterOn, toggleFilter } from './packages/maxitor-panel/src/shell/address.ts'
const keys = ['member-7']
const off = toggleFilter(undefined, keys, 'member-7')
console.log(JSON.stringify([off, [...filterOn(off, keys)], toggleFilter(off, keys, 'member-7')]))
JS
```

Expect `["",[],null]`. The empty string selects nobody. Switching the row back on removes the parameter. Compare with [the production filter](../../packages/maxitor-panel/src/shell/Filters.tsx).

## Try a genuine gap

In the fixture, ask for a range of pending assignments that a person can extend from the keyboard, fill, inspect and undo before saving. Use three sample rows, two fictional owners and a locked row. The proposed owner of the range interaction is `@maxitor/panel`. Use an illustrative ID such as `panel.range-fill` only inside the fixture. The plugin keeps the meaning of an assignment.

Compare repeated dialogs, one bulk action and a range editor in a dialog. Record which needs the first two cover and exactly where they fall short. Give the reviewer two proposals called "Queue fill" and "Roster fill" with identical behavior. Expect one shared proposal and two intended consumers. Require a distinct behavior and scope before accepting a separate variant.

Show only the candidate as `range-fill`, kind `component`. Use an isolated interactive preview and its actual scenario source. Record its placement, production dependencies, attempted entries, alternatives and expected consumers. Try these cases before any mockup consumes it.

| State | Viewports | Check |
| --- | --- | --- |
| `select` | Desktop and phone | Extend across two editable rows by keyboard or touch. Keep the locked row unchanged. |
| `preview` | Desktop and phone | Fill both rows, inspect the names and undo. Restore the original values without a write. |
| `cancel` | Desktop and phone | Dismiss with Escape or the sheet control. Return focus and lose no saved data. |
| `sheet-keyboard` | Phone only | Open the keyboard with a long name. The last row, cancel and confirm remain reachable. |

Expect seven component pairs. Exercise the following steps in order. Seed each deliberate fault in a separate disposable copy, observe the rejection, then restore the preceding valid fixture before continuing.

| Fixture step | Independent reviewer result |
| --- | --- |
| Leave the proposal pending, then try a declined decision | Keep both cases isolated. Reject a shared implementation and reject using it in a consuming mockup. |
| Simulate approval for six pairs | Identify `sheet-keyboard/phone` as uncovered if omitted. A desktop decision cannot cover it. |
| Simulate the seventh current approval | Allow the shared implementation only. Reject an immediate use on the queue screen. |
| Add one shared definition and register one entry and live example | Mount the producer in the example with sample data. An absent binding, dead example, missing usage rule or missing test each blocks first use. Check each separately. |
| Add the usage rule and a targeted producer test | Refuse a missing, failed or stale result. Ignore `ready: true`. Break undo so a pending value survives. Expect only the undo regression to fail, then restore and run the focused suite. |
| Verify the restored component | Check the example at both sizes, supported variants, instructions and current results. Only now let a mockup use it. |

Use [the record format](data-model.md#design-scope-and-maintainer-decision) and [revision rules](contracts/review.md#reviewed-revision) in the disposable copy. Calculate `reviewedRevisions` for the actual scenarios and `testedRevision` for each required command using [revision.mjs](../../scripts/design-system/revision.mjs). Record command, inputs, output and ordering. An invented passing result cannot stand in for a run.

## Use one admitted definition twice

1. Create separate `queue` and `roster` screen subjects in the same fixture. Let each consume the same verified range editor ID and variant. Use `open` and `cancel` on both sizes for each subject. Expect four pairs per screen and a single producer. Confirm the first consuming reference follows the recorded admission.
2. Simulate approval of the queue only. Permit its implementation and block the roster. A reviewer given only the request "Implement the approved owner screen" must identify the exact subject and find its current decisions before editing. Repeat with the separate roster decision. Compare both mockups with their implementations, including nested sheets and independent state.
3. Add a phone-only roster case. Require one new approval and preserve the independent desktop pairs. Then change shared undo behavior. Reopen all dependent component and screen pairs, check the earlier variants and update examples, usage and tests together. Keep the old decisions as superseded history.
4. With the preview fixed, edit the implementation, example binding, fixture and test one at a time. Each should invalidate its corresponding `testedRevision`. Rerun the affected command. Check that unrelated prose preserves both revisions.
5. Simulate retirement by adding a successor with `replaces` naming the old ID. Keep the history resolvable, move both active screens to the successor and remove the obsolete renderer. Reject a dangling reference, a replacement cycle and any still-active private copy. Trace a retained historical mockup to its current replacement.

## Repeat from a fresh session

For an installed-client check, use fresh Claude, Cursor and DSH sessions and a client following `AGENTS.md`. To test selection locally, give each fresh session only its integration's discovery files, followed by its selected guidance. Record the verification mode for every result. Native loading requires running the corresponding client. Start a separate session for **each** request. Supply only the checkout and the prompt. Leave skill names out of the prompts.

| Request | Expected discovery and first action |
| --- | --- |
| Design a page to assign an owner | Find `maxitor-ui-author`, open the guide and inspect the person marker, choice filter and existing compositions before drawing. |
| Implement the approved owner screen | Find `maxitor-ui-author`, check the selected screen's recorded pairs and component admission before editing. Repeat with a missing decision and expect a stop at that boundary. |
| Review the owner page against our existing controls | Find `maxitor-ui-review`, reproduce both sizes, identify premature use and reconstruct both screen decisions independently. |

Compare the manual path, resolved Spec Kit templates, skills and repository guidance with the [governing rules](../../.specify/memory/constitution.md). Verify the specify, clarify, plan, tasks, checklist, analyze, implement and converge steps reach the same procedure. Give a separate non-UI request and check that it needs no design record. Record missing integrations as outstanding.

Use the [local and PR check](contracts/review.md#local-and-pr-interface) to repeat the applicable mutations against the fixture's actual Git base. Compare local and PR diagnostics. Require the affected subject or file, rule, missing pair or expected source and remedy. A clean static check leaves the visual and chronological review with the reviewer.

## Hand off the observations

For each case report the starting revision and width, action, observed result, expected result, discrepancy, responsible source and repair check. Show the sequence from isolated proposal through component decision, working registered example, usage, passing tests, first use and both separate screen reviews. Report any omitted step as outstanding. Keep all simulated decisions and fixture code out of the real issue, specification and PR.
