# 11. Comparing

Continue from [10. History on the scale](10-history-on-the-scale.md) and go on to [12. Presence and following](12-presence-and-following.md).

The card's mode switch compares two moments: **Diff** draws B with what changed since A marked on it, **Side by side** draws A and B in two panels. The passport says which comparisons the plugin's pages may draw, and a page may narrow the list:

<!-- quote: packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml -->
```yaml
history:
  compare: [diff, side_by_side]
```

Neither page narrows the list: Draft too offers Diff and Side by side — its two panels show the person's draft at A and at B. On Draft a note the other moment lacks wears its own state through `arrival` — a changed note glows amber, not green.

## The page draws one canvas from its context

The core lays the panels out and tells each page its context with `panel.location`: in Diff `at` is B and `against` is A; in Side by side panel A gets `at` A and `against` B with `side` `a`, panel B the other way round. A page reads it with `useMoment()` and never knows how many panels there are:

<!-- quote: packages/maxitor-plugin-template/web/app/[org]/items/[item_id]/published/PublishedView.tsx -->
```tsx
  const { side } = useMoment();
```

Use the same list or card rendering as in the one-moment view, with change marking added. Declare page choices with `PanelPage.layers` as in [chapter 8](08-the-page.md#create-page-pills-through-the-core-api). Each visible panel renders its pills outside its own canvas transform. Changing `view` leaves the core's `at`, `from` and `mode` intact; do not write those parameters from the page. On a phone, the core's A/B switch selects the visible panel, while the page pills still select Cards/Table within the view.

Published reads the notes at both moments. The page compares each note by ID and body. A draft also compares the state separately, so a change of state counts even when the words match. The change list shows the note title without an internal state prefix.

<!-- quote: packages/maxitor-plugin-template/web/app/[org]/notes/compare.ts -->
```ts
  const status = new Map<string, NoteChange>();
  if (other === null) return { status, ghosts: [], steps: [] };
  const before = new Map(other.map((note) => [note.id, note]));
  for (const note of shown) {
    const was = before.get(note.id);
    // A note the other moment lacks is added — removed on A's side —, unless the page says what its arrival is.
    status.set(note.id, !was ? (arrival?.(note) ?? (side === "a" ? "removed" : "added")) : was.body !== note.body || was.state !== note.state ? "changed" : "unchanged");
  }
  const ghosts = side === null ? other.filter((note) => !status.has(note.id)) : [];
```

Each card carries `data-change` and `data-room-anchor="note:<id>"`. `@maxitor/panel` draws the rest as the graph's ERD does: the change's colour on the card's frame and a soft halo under it, and, while the filter's Changes paints, everything unchanged faded.

## The stepper, the card and the counts

`ChangeStepper` walks the changes — Shift + ↑ ↓ from anywhere, the core passing them on as `panel.step` —, `DiffCard` shows what changed in the one it stands on, and `useCounts` sends the core time pill its "+2 −1 ~1". These comparison counts are separate from the optional counts in `layers.options`:

<!-- quote: packages/maxitor-plugin-template/web/app/[org]/items/[item_id]/published/PublishedView.tsx -->
```tsx
  useCounts(other !== null && side !== "a" ? countsOf(compared.steps) : null);
```

<!-- quote: packages/maxitor-plugin-template/web/app/[org]/items/[item_id]/published/PublishedView.tsx -->
```tsx
      stepper={other !== null ? <ChangeStepper entries={compared.steps} position={position} onGo={setPosition} /> : undefined}
```

The shell puts the stepper first in the panel's corner; the page's actions are gone in a comparison, since nothing is written there.

The card stands beside the note the stepper is on, as the graph viewer's does: `beside` names the note's anchor, and the card follows it while the canvas brings the note into the middle. Draft does the same with its changes.

<!-- quote: packages/maxitor-plugin-template/web/app/[org]/items/[item_id]/published/PublishedView.tsx -->
```tsx
          beside={step.key}
```

## Following one note through both panels

In Side by side, B's head has **Track**. What the pointer is on in one panel is lit in the other; what is chosen in one is brought into the other's view. The core finds it by its anchor: a note is `note:<id>` in both. A panel that cannot show it says why — "Not in A", or "Hidden by the filters". The page writes nothing for this: the canvas of `@maxitor/panel` answers by the anchors it draws.

## Check it

On Published choose Diff with A before the last publication: the notes it changed glow amber, the new ones green, the removed ones stand faint and red, the rest is faded — point at a faded note and it is drawn whole —, and the pill counts them. Press Shift + ↓: the stepper stands on the first change and its card opens beside it. Choose Side by side: point at a note in B that A did not have — A says "Not in A".

If your page adopts the chapter 8 pills, switch Cards/Table in Diff and Side by side and verify that the comparison moments are preserved. Pan and zoom each visible canvas on desktop and phone: content moves, and that panel's pills remain fixed. On the phone, check both A and B through the core switch.
