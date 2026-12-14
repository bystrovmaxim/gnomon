/** Follow notices persist within a signed-in tab. A panel's own text stays in memory. */
export type FollowNotice = { kind: "follow" | "handover"; name: string; person?: string };
type PanelNotice = { kind: "panel"; owner: string; text: string };
type Notice = FollowNotice | PanelNotice;
type Item = Notice & { id: number };

function restored(value: unknown): FollowNotice | null {
  // Older tabs saved English sentences, including the final full stop.
  if (typeof value === "string") {
    const match = /^(.+) (started following you|took the lead)\.?$/u.exec(value);
    return match ? {kind: match[2] === "took the lead" ? "handover" : "follow", name: match[1]} : null;
  }
  if (!value || typeof value !== "object") return null;
  const {kind, name, person} = value as Partial<FollowNotice>;
  if ((kind !== "follow" && kind !== "handover") || typeof name !== "string" || !name.trim()) return null;
  return {kind, name, person: typeof person === "string" ? person : undefined};
}

function matches(a: Notice, b: Notice) {
  if (a.kind === "panel" || b.kind === "panel") {
    return a.kind === "panel" && b.kind === "panel" && a.owner === b.owner && a.text === b.text;
  }
  return a.kind === b.kind && (a.person && b.person ? a.person === b.person : a.name === b.name);
}

/** A single queue for the workspace, independent of presence and panel lifetimes. */
export class Notifications {
  private readonly key: string;
  private readonly listeners = new Set<() => void>();
  private items: Item[] = [];
  private next = 0;

  constructor(code: string, account: string) {
    this.key = JSON.stringify(["maxitor.follow.notices", code, account]);
  }

  snapshot = (): readonly Item[] => this.items;
  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  restore() {
    try {
      const raw = sessionStorage.getItem(this.key);
      if (!raw) return;
      const saved: unknown = JSON.parse(raw);
      if (!Array.isArray(saved)) return;
      for (const value of saved) {
        const entry = restored(value);
        if (entry) this.add(entry);
      }
      this.changed(true);
    } catch {
      // Storage is optional. The in-memory queue still works.
    }
  }

  private add(event: Notice) {
    const found = this.items.find(item => matches(item, event));
    if (found) {
      // A live event can identify a legacy name or update a renamed person.
      if (event.kind === "panel" || found.kind === "panel" || !event.person ||
          (found.person === event.person && found.name === event.name)) return false;
      this.items = this.items.map(item => item === found ? {...event, id: found.id} : item);
    } else {
      this.items = [...this.items, {...event, id: ++this.next}];
    }
    return true;
  }

  follow = (event: FollowNotice) => {
    if (this.add(event)) this.changed(true);
  };

  panel = (owner: string, text: string) => {
    if (this.add({kind: "panel", owner, text})) this.changed(false);
  };

  dismiss(id: number) {
    const current = this.items.find(item => item.id === id);
    if (!current) return;
    this.items = this.items.filter(item => item !== current);
    this.changed(current.kind !== "panel");
  }

  private changed(persist: boolean) {
    if (persist) {
      const saved = this.items.filter(item => item.kind !== "panel");
      try {
        if (saved.length) sessionStorage.setItem(this.key, JSON.stringify(saved));
        else sessionStorage.removeItem(this.key);
      } catch {
        // Keep the in-memory copy when storage is full or unavailable.
      }
    }
    for (const update of this.listeners) update();
  }
}
