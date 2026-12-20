// web/app/[org]/notes/notes.ts — what the template's pages decide without a browser: the words of every refusal of
// its actions, which notes are new since the page last read, the order of the cards and where they lie on the canvas.
// Decisions and the separate, read-only blocker request are tested by web/tests/notes.test.ts.

/** A refusal of one of the template's actions, as its backend answers it: a reason and its details. */
export type Refusal = { error: string; [detail: string]: unknown };

/** The canvas's grid of cards: their width, the gap between them, how many stand in a row, and a row's height. */
export const CARD_WIDTH = 280;
export const CARD_GAP = 16;
export const CARD_COLUMNS = 3;
export const CARD_ROW = 180;

/** A moment as people read it: `12 Nov 2026, 14:05`, in UTC like the address. */
export function when(moment: string | null | undefined): string {
  if (!moment) return "";
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const [date, time = ""] = moment.split("T");
  const [year, month, day] = date.split("-");
  return `${Number(day)} ${months[Number(month) - 1]} ${year}${time ? `, ${time.slice(0, 5)}` : ""}`;
}

/** The words a page says for a refusal of the template's actions; every reason has its own. */
export function refusalText(refusal: Refusal | null, status = 0): string {
  const name = (key: string) => String(refusal?.[key] ?? "someone");
  switch (refusal?.error) {
    case "changed_since":
      return `${name("changed_by")} changed this note on ${when(String(refusal.changed_at ?? ""))} after you opened it. Your text is kept: save again to replace theirs, or cancel to read their version.`;
    case "deleted":
      return `${name("deleted_by")} deleted this note on ${when(String(refusal.deleted_at ?? ""))}. Your text is kept: copy it into a new note if it still matters.`;
    case "reference_in_use":
      return "This note is still in use.";
    case "nothing_to_publish":
      return `Nothing changed since revision ${Number(refusal.revision ?? 0) || "—"}: there is nothing to publish.`;
    case "no_such_item":
      return "This item no longer exists.";
    case "no_such_note":
      return "This note no longer exists.";
    case "moment_not_come":
      return "That moment has not come yet: the page reads now.";
    case "title_taken":
      return `The title “${String(refusal.title ?? "")}” is taken by another item.`;
    case "forbidden":
      return "You may not do this here.";
    case "not_found":
      return "Not found: you may no longer belong to this organization.";
    default:
      return status >= 500 || status === 0 ? "The notes could not be reached. Try again in a moment." : "This could not be done.";
  }
}

/** The notes the page did not hold before it read again: a colleague's note, marked new. The first reading marks none. */
export function newSince(known: ReadonlySet<string> | null, ids: readonly string[]): Set<string> {
  if (known === null) return new Set();
  return new Set(ids.filter((id) => !known.has(id)));
}

/** The cards' order: the note changed last first, so a note just written stands first. */
export function latestFirst<Note extends { updated_at: string }>(notes: readonly Note[]): Note[] {
  return [...notes].sort((a, b) => (a.updated_at < b.updated_at ? 1 : a.updated_at > b.updated_at ? -1 : 0));
}

/** The part of the canvas the cards take: the grid's width and its rows' height. */
export function cardsBounds(count: number): { x: number; y: number; width: number; height: number } {
  const rows = Math.max(1, Math.ceil(count / CARD_COLUMNS));
  return { x: 0, y: 0, width: CARD_COLUMNS * CARD_WIDTH + (CARD_COLUMNS - 1) * CARD_GAP, height: rows * CARD_ROW + (rows - 1) * CARD_GAP };
}

/**
 * Published's head line, as the accepted mockup of #121 writes it:
 * `Anna Kovaleva published it 10 Nov 2026, 09:40 · release handbook 2026.11 · 7 notes by 3 authors · read only`.
 */
export function publishedLine(revision: { publisher_name: string; at: string; release?: string | null }, notes: readonly { writer_id: string }[]): string {
  const authors = new Set(notes.map((note) => note.writer_id)).size;
  const counted = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
  return [
    `${revision.publisher_name} published it ${when(revision.at)}`,
    revision.release ? `release ${revision.release}` : null,
    `${counted(notes.length, "note", "notes")} by ${counted(authors, "author", "authors")}`,
    "read only",
  ]
    .filter(Boolean)
    .join(" · ");
}

/** A revision's line: `v3 · First release · 2026.11`. */
export function revisionLine(revision: { ref: string; title: string; release?: string | null }): string {
  return [revision.ref, revision.title, revision.release].filter(Boolean).join(" · ");
}

/** Read the target-only locator from this attempt. Never trust source details in a refusal. */
export function referenceLocator(refusal: Refusal | null, status: number): string | null {
  const locator = refusal?.target_locator;
  return status === 409 && refusal?.error === "reference_in_use" && typeof locator === "string" && locator.length > 0 ? locator : null;
}

export type ReferenceDetail = { plugin: string; title: string };

/** The user explicitly asks the core to verify which links they can inspect right now. */
export async function inspectReferences(locator: string, signal?: AbortSignal, request: typeof fetch = fetch): Promise<ReferenceDetail[]> {
  try {
    const answer = await request(`/api/v1/plugins/references/blockers?target_locator=${encodeURIComponent(locator)}`, {
      credentials: "same-origin", cache: "no-store", redirect: "error", signal,
    });
    if (!answer.ok) return [];
    const body = await answer.json();
    if (!Array.isArray(body?.visible)) return [];
    const visible: ReferenceDetail[] = [];
    for (const row of body.visible) {
      if (typeof row?.plugin === "string" && row.plugin.trim() && typeof row.title === "string" && row.title.trim()) {
        visible.push({ plugin: row.plugin, title: row.title });
      }
    }
    return visible;
  } catch {
    return [];
  }
}

/** A deep link can locate a card only in the current, authorized and filtered result. */
export function publishedAnchor(note: unknown, visible: readonly {id: string}[], now: boolean): string | null {
  return now && typeof note === "string" && visible.some(row => row.id === note) ? `note:${note}` : null;
}

/** A locator cannot identify a draft row. With several deletions the author reverts a chosen card in Draft. */
export function singleDeletion(changes: readonly {note_id: string; state: string}[]): string | null {
  const removed = changes.filter(change => change.state === "deleted");
  return removed.length === 1 ? removed[0].note_id : null;
}

/** Each explicit submit takes a fresh snapshot, leaving the editable form intact on refusal. */
export function publicationBody(
  itemId: string,
  form: { title: string; comment: string; release: string },
  choices: Record<string, "overwrite" | "give_up"> | null,
) {
  return {
    item_id: itemId, title: form.title, comment: form.comment, release: form.release.trim() || null,
    resolutions: choices ? Object.entries(choices).map(([note_id, choice]) => ({ note_id, choice })) : null,
  };
}
