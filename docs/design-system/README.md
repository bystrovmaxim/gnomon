# Maxitor design system

[Open the local catalog](http://localhost:3000/design-system) · [Open the catalog on the test stand](http://localhost:3123/design-system)

The catalog runs with the [core web application](../how-to/run-the-core-locally.md). Open the link for your stand or append `/design-system` to its address. No account, organization or installed plugin is required. If you are signed in, open the account menu from your avatar and choose **Design system**. The command is available on the organization chooser, the registration page and in the workspace.

## Try a control

1. Search for `ChoiceFilter` or `panel.choice-filter` and open [Choice filter](http://localhost:3000/design-system#page-controls/choice-filter). On a phone, use **Browse catalog** to reach search.
2. In **Example state**, choose **Empty**. The sample has ten cards and the current selection hides all ten. Choose **Clear filters** to see them again.
3. Use **Expand** for a full window and **Close** to return. **Reset** restarts the selected example state. Copy the address to share the entry. Each reader gets a fresh example with sample data.
4. Read **Usage** and **States**. Under **Implementation**, open **Source files** and **Variants and consumers** to find the code and the screens that use it.

## Find the right group

Each guide links the live examples, their starting states and the code that owns them. The live links use port 3000. On another stand, keep the same fragment after `/design-system`.

| Guide | What to look for | Live catalog |
| --- | --- | --- |
| [Foundations](foundations.md) | Colors, signs, type, spacing, layers and the phone breakpoint | [Open foundations](http://localhost:3000/design-system#foundations) |
| [Frame](frame.md) | Account commands, the organization tree, drawer, people and page hosting | [Open frame](http://localhost:3000/design-system#frame) |
| [Time](time.md) | Now, history, milestones, Diff and Side by side | [Open time](http://localhost:3000/design-system#time) |
| [Page controls](page-controls.md) | Filters, layers, actions, dialogs and change navigation | [Open page controls](http://localhost:3000/design-system#page-controls) |
| [Content](content.md) | Cards, lists, Notes and diagrams on the canvas | [Open content](http://localhost:3000/design-system#content) |
| [Placement](placement.md) | What moves with the scene, what stays fixed and how each host arranges its controls | [Open placement](http://localhost:3000/design-system#placement) |

## Design and review a screen

Follow the [manual review procedure](review.md) and [rule 72](../../.specify/memory/constitution.md#shared-user-interface-components). Before drawing, map each interaction to an existing control, supported variant or composition. For missing behavior, show the maintainer an isolated proposal, its alternatives and the proposed owner. Keep it separate until approved.

Before first use in a screen mockup, put the approved behavior in shared code, provide a working example, document its use and pass the regression tests. Obtain separate maintainer approval for each screen before implementing it. Compare the running result with the approved mockup at each applicable state and size. Record decisions and tests against the revisions reviewed.

Try the [page exercise](../plugins/tutorial/08-the-page.md#choose-a-filter-before-drawing) and [verify it](../plugins/tutorial/13-tests.md#verify-the-catalog-choice) with the Notes template.

## Check a change

The first [Smaller points](http://localhost:3000/design-system#time/small-points) example had no minor publications. Hiding them left the timeline unchanged. The example now includes a minor publication, v2. In **Default**, press the three-dot button twice. Only v2 should disappear and return. The workspace preference stays untouched.

From the repository root run `node scripts/check-design-system.mjs --base origin/main` with Node 22 and the target branch available. The [review guide](review.md#review-from-a-clean-checkout) explains the output, the source of each decision and what still needs human review.
