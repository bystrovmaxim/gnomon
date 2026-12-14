// One instance belongs to one mounted organization frame. A duplicated browser tab starts from an empty binding.
export type Person = { id: string; name: string; followers: number; away: boolean };
export type Presence = { people: Person[]; unavailable: boolean };
type Chunk = {
  type: "snapshot" | "delta"; version: number; view: number; revision: number; chunk: number;
  complete: boolean; more?: boolean; people: Person[]; removed: string[];
};

export class TabPresence {
  private binding: string | null = null;
  private socket: WebSocket | null = null;
  private retry: ReturnType<typeof setTimeout> | undefined;
  private stopped = false;
  private attached = false;
  private pendingActivity = false;
  private page = "/";
  private view = 0;
  private attempts = 0;
  private unavailable = false;
  private people = new Map<string, Person>();
  private batch: { rows: Map<string, Person>; revision: number; next: number } | null = null;
  private revision = -1;
  private readonly code: string;
  private readonly render: (state: Presence) => void;

  constructor(code: string, render: (state: Presence) => void) {
    this.code = code;
    this.render = render;
  }

  private show() {
    this.render({ people: [...this.people.values()].sort((a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id)), unavailable: this.unavailable });
  }

  private clear() {
    this.batch = null;
    this.revision = -1;
    this.people.clear();
    this.show();
  }

  navigate(page: string) {
    if (page === this.page) return;
    this.page = page;
    this.view++;
    this.clear();
    this.read();
  }

  activity() {
    this.pendingActivity = true;
    this.read();
  }

  blur() {
    this.pendingActivity = false;
  }

  read() {
    if (!this.attached || this.socket?.readyState !== WebSocket.OPEN) return;
    this.socket.send(JSON.stringify({ type: "view", page: this.page, view: this.view, active: this.pendingActivity }));
    this.pendingActivity = false;
  }

  async connect() {
    if (this.stopped) return;
    try {
      if (!this.binding) {
        const reply = await fetch("/api/v1/presence/bind", {
          method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ code: this.code }), cache: "no-store",
        });
        if (this.stopped) return;
        if (!reply.ok) {
          if ([401, 403, 404].includes(reply.status)) {
            this.unavailable = false;
            this.clear();
            return;
          }
          throw new Error("binding unavailable");
        }
        this.binding = (await reply.json()).binding;
      }
      if (this.stopped) return;
      const url = new URL(`/api/v1/organizations/${encodeURIComponent(this.code)}/presence`, window.location.href);
      url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
      const socket = new WebSocket(url);
      this.socket = socket;
      socket.onmessage = ({ data }) => {
        if (this.socket !== socket || this.stopped) return;
        const message = JSON.parse(String(data));
        switch (message.type) {
          case "ready":
            if (message.version !== 1) return socket.close(4406, "unsupported version");
            socket.send(JSON.stringify({ type: "attach", version: 1, binding: this.binding }));
            break;
          case "attached":
            this.attached = true;
            this.read();
            break;
          case "roster_changed":
            this.read();
            break;
          case "snapshot":
          case "delta":
            this.accept(message);
            break;
        }
      };
      socket.onclose = ({ code }) => {
        if (this.socket !== socket || this.stopped) return;
        this.socket = null;
        this.attached = false;
        // A live cookie may have been renewed while this socket kept its original expiry.
        if (code === 4409 || code === 4401) this.binding = null;
        if ([4403, 4406, 4410].includes(code)) {
          this.clear();
          return;
        }
        this.later();
      };
    } catch {
      if (!this.stopped) this.later();
    }
  }

  private accept(chunk: Chunk) {
    if (chunk.version !== 1 || chunk.view !== this.view || chunk.revision < this.revision) return;
    if (chunk.chunk === 0) {
      this.batch = { rows: chunk.type === "snapshot" ? new Map() : new Map(this.people), revision: chunk.revision, next: 0 };
    }
    const batch = this.batch;
    if (!batch || batch.revision !== chunk.revision || chunk.chunk !== batch.next++) return;
    chunk.removed.forEach((id) => batch.rows.delete(id));
    chunk.people.forEach((person) => batch.rows.set(person.id, person));
    if (!chunk.complete) {
      if (chunk.more) this.read();
      return;
    }
    this.people = batch.rows;
    this.batch = null;
    this.revision = chunk.revision;
    this.attempts = 0;
    this.unavailable = false;
    this.show();
  }

  private later() {
    this.unavailable = true;
    this.clear();
    const wait = Math.min(10000, 400 * 2 ** Math.min(this.attempts++, 5));
    this.retry = setTimeout(() => void this.connect(), wait * (0.75 + Math.random() * 0.5));
  }

  stop() {
    this.stopped = true;
    clearTimeout(this.retry);
    this.socket?.close();
  }
}
