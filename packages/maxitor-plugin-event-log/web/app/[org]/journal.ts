export type Entry = {
  id: string;
  position: number;
  written_at: string;
  saved_at: string;
  writer: string;
  event: string;
  channel: string;
  level: string;
  detail: { item_id: string; title: string; old_title: string | null } | null;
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

export function describe(row: Entry): string {
  const detail = row.detail;
  if (!detail) return "";
  return detail.old_title === null ? detail.title : `${detail.old_title} → ${detail.title}`;
}
