// @maxitor/tokens — the names code needs; the values themselves live in tokens.css.

/** The colours of the palette a plugin may name in navigation.yaml, as the navigation schema lists them. */
export const PALETTE = ["grey", "blue", "green", "amber", "red", "violet", "teal", "pink"] as const;

export type PaletteColour = (typeof PALETTE)[number];

/** The CSS value of a palette colour, for a style written in code. */
export function paletteColour(name: PaletteColour): string {
  return `var(--mx-palette-${name})`;
}

/** The phone's width: below it the tree is a drawer and the controls fold. Equal to --mx-phone in tokens.css. */
export const PHONE_MEDIA = "(max-width: 520px)";

type ChangeStatus = "added" | "removed" | "changed" | "unchanged";

/** The sign of each change, as the graph's ERD writes it in a list and on a disk. */
export const CHANGE_SIGN: Record<ChangeStatus, string> = { added: "+", changed: "~", removed: "−", unchanged: "=" };

/** The complete Changes filter: every status has its production sign, even when no element has that status. */
export function changeFilterRows(present: Iterable<ChangeStatus>) {
  const statuses = ["added", "changed", "removed", "unchanged"] as const;
  const colours = { added: "green", changed: "amber", removed: "red", unchanged: "grey" } as const;
  const found = new Set(present);
  return statuses.map((key) => ({
    key,
    label: key[0].toUpperCase() + key.slice(1),
    colour: colours[key],
    mark: CHANGE_SIGN[key],
    absent: !found.has(key),
  }));
}
