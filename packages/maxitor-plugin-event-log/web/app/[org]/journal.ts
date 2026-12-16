export type Entry = {
  id: string;
  position: number;
  written_at: string;
  saved_at: string;
  writer: string;
  event: string;
  channel: string;
  level: string;
  fields: Record<string, unknown> | null;
};

export type Entries = { entries: Entry[]; cursor: string | null; gaps: string[] };

export function queryAt(selected: string | null, watermark: string | null) {
  return selected ?? watermark;
}

export function viewState(rows: readonly unknown[] | null, status: number | null) {
  if (status === 401 || status === 403 || status === 404) return "denied";
  if (status !== null) return "retry";
  if (rows === null) return "loading";
  return rows.length ? "ready" : "empty";
}

/** Forget requests started under an earlier grant, moment or page instance. */
export function readScope() {
  let current = 0;
  return {
    start: () => ++current,
    current: (token: number) => token === current,
    clear: () => { current += 1; },
  };
}

/** The full payload stays available even when the compact row has room for only a summary. */
export function fieldRows(fields: Entry["fields"]) {
  return Object.entries(fields ?? {}).map(([name, value]) => ({
    name,
    value: typeof value === "string" && value !== "" ? value : JSON.stringify(value, null, 2),
  }));
}

export function describe({ fields }: Pick<Entry, "fields">): string {
  if (!fields) return "";
  const text = (name: string) => typeof fields[name] === "string" ? fields[name] : "";
  if (text("note_id") && (text("editor_name") || text("editor_id"))) {
    return [
      text("editor_name") || text("editor_id"),
      text("item_title"),
      "#" + text("note_id").slice(0, 8),
    ].filter(Boolean).join(" · ");
  }
  if (text("old_title") && text("new_title")) return text("old_title") + " → " + text("new_title");
  if (text("title")) return text("title");
  return Object.keys(fields).slice(0, 2).map(name => {
    const value = fields[name];
    return value !== null && typeof value === "object" ? name : name + " " + String(value);
  }).join(" · ");
}

const labels = new Map([
  ["ItemAddedEvent", "Item created"],
  ["NoteAddedEvent", "Note created"],
  ["NoteChangeRevertedEvent", "Draft change discarded"],
  ["PublicationRolledBackEvent", "Previous publication restored"],
]);

function words(identifier: string) {
  const parts = identifier.replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/([A-Z])([A-Z][a-z])/g, "$1 $2").split(/[ _-]+/).filter(Boolean);
  return parts.map((part, index) => {
    if (/^[A-Z]{2,}$/.test(part)) return part;
    return index === 0 ? part[0].toUpperCase() + part.slice(1) : part.toLowerCase();
  }).join(" ");
}

export function eventLabel(name: string) {
  return labels.get(name) ?? (words(name.replace(/Event$/, "")) || name);
}

export function sourceLabel(writer: string) {
  if (writer === "core") return "Maxitor";
  if (writer === "io.github.bystrovmaxim.event-log") return "Event Log";
  return words(writer.split(".").at(-1) ?? writer) || writer;
}

export function countLabel(count: number, more: boolean) {
  return count + (count === 1 ? " event" : " events") + (more ? " loaded" : "");
}

// The canvas fits the first screen. A short list must not enlarge a single event to fill the screen.
export const HEADER = 54;
export const ROW = 68;

export function feedLayout(viewport: number) {
  const available = Math.max(256, viewport - 64);
  const width = Math.min(780, available);
  const x = (available - width) / 2;
  return {
    x, width,
    bounds: { x: 0, y: 0, width: available, height: HEADER + 7 * ROW },
    row: (index: number) => ({ x, y: HEADER + ROW * index, width, height: ROW }),
  };
}

export function visibleRows(count: number, top: number, height: number) {
  const clamp = (n: number) => Math.max(0, Math.min(count, n));
  return {
    start: clamp(Math.floor((top - HEADER) / ROW) - 5),
    end: clamp(Math.ceil((top + height - HEADER) / ROW) + 5),
  };
}
