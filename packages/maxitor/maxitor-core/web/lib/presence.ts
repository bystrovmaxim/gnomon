import type { AnchorPoint, PeerPoint, CameraFrame, CameraFrames, CameraPane, PaneCards, SharedCard } from "@maxitor/panel/protocol";

// One instance belongs to one mounted organization frame. A duplicated browser tab starts from an empty binding.
export type Person = { id: string; name: string; followers: number; away: boolean };
export type WirePeer = PeerPoint & {point: (AnchorPoint & {pane:CameraPane}) | null};
export type PointerBatch = {reset: boolean; rows: WirePeer[]};
export type Presence = {
  pointerEpoch?: number;
  people: Person[];
  unavailable: boolean;
  followSupported?: boolean;
  takeLeadSupported?: boolean;
  canTakeLead?: boolean;
  cooldownUntil?: number;
  handoverNotice?: string;
  cards?: PaneCards;
  cameras?: CameraFrames;
  detached?: boolean;
  leaderId?: string;
  self?: string;
  leader?: string | null;
  blocked?: boolean;
  error?: string;
  checkingAccess?: boolean;
};
type Callbacks = {
  pointers?: (batch: PointerBatch) => void;
  context: (binding: string, revision: number, readOnly: boolean) => void;
  canRecover?: (page: string) => boolean;
  preserveDrafts?: (binding: string) => void;
  go: (page: string, query: string) => void;
  lost: () => void;
};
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
  private localCards: PaneCards = {};
  private leaderCards: PaneCards = {};
  private localCameras: CameraFrames = {};
  private leaderCameras: CameraFrames = {};
  private leaderId?: string;
  private shareCamera = false;
  private detached = false;
  private refreshTimer?: ReturnType<typeof setTimeout>;
  private cameraTimer?: ReturnType<typeof setTimeout>;
  private supportsPointers = false;
  private pointerEpoch = 0;
  private epochFloor = 0;
  private clockOffset = 0;
  private pointerSequence = 0;
  private lastMotion = -Infinity;
  private pendingMotion: (AnchorPoint & {pane: CameraPane}) | null = null;
  private motionTimer?: ReturnType<typeof setTimeout>;
  private supportsFollow = false;
  private supportsTakeLead = false;
  private cooldownUntil = 0;
  private canTakeLead = false;
  private lastHandover = 0;
  private noticeTimer?: ReturnType<typeof setTimeout>;
  private handoverNotice = "";
  private pendingActivity = false;
  private lastCameraActivity = -Infinity;
  private page = "/";
  private query = "";
  private topology = 0;
  private pendingFollow: string | null = null;
  private modeRevision = 0;
  private self?: string;
  private leader: string | null = null;
  private blocked = false;
  private checkingAccess = false;
  private error = "";
  private readonly callbacks?: Callbacks;
  private view = 0;
  private attempts = 0;
  private unavailable = false;
  private people = new Map<string, Person>();
  private batch: { rows: Map<string, Person>; revision: number; next: number } | null = null;
  private revision = -1;
  private readonly code: string;
  private readonly render: (state: Presence) => void;

  constructor(code: string, render: (state: Presence) => void, callbacks?: Callbacks) {
    this.code = code;
    this.callbacks = callbacks;
    this.render = render;
  }

  private show() {
    this.render({
      people: [...this.people.values()].sort((a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id)),
      unavailable: this.unavailable,
      pointerEpoch:this.pointerEpoch,
      followSupported: this.attached ? this.supportsFollow : undefined,
      takeLeadSupported: this.attached && this.supportsTakeLead,
      canTakeLead: this.canTakeLead,
      cooldownUntil: this.cooldownUntil,
      handoverNotice: this.handoverNotice,
      cards: this.leaderCards, cameras: this.leaderCameras, detached: this.detached, leaderId: this.leaderId,
      self: this.self, leader: this.leader, blocked: this.blocked, checkingAccess: this.checkingAccess, error: this.error,
    });
  }

  private clear() {
    this.batch = null;
    this.revision = -1;
    this.people.clear();
    this.show();
  }

  private resetPointers() {
    clearTimeout(this.motionTimer);
    this.motionTimer = undefined;
    this.pendingMotion = null;
    this.pointerEpoch = 0;
    this.callbacks?.pointers?.({reset:true,rows:[]});
  }

  motion(pane: CameraPane, point: AnchorPoint | null) {
    if (!this.pointerEpoch || this.socket?.readyState !== WebSocket.OPEN || this.socket.bufferedAmount > 4096) return;
    this.pendingMotion = point ? {...point, pane} : null;
    if (this.motionTimer !== undefined) return;
    const flush = () => {
      this.motionTimer = undefined;
      if (!this.pointerEpoch || this.socket?.readyState !== WebSocket.OPEN || this.socket.bufferedAmount > 4096) return;
      this.lastMotion = performance.now();
      this.socket.send(JSON.stringify({type:"pointer", epoch:this.pointerEpoch, view:this.view,
        seq:++this.pointerSequence, point:this.pendingMotion}));
    };
    const delay = this.lastMotion + 50 - performance.now();
    if (delay <= 0) flush();
    else this.motionTimer = setTimeout(flush, Math.ceil(delay));
  }

  navigate(page: string, query = "") {
    if (page === this.page && query === this.query) return;
    this.page = page;
    this.query = query;
    this.resetPointers();
    this.view++;
    this.localCards = {};
    this.leaderCards = {};
    this.localCameras = {};
    this.leaderCameras = {};
    this.error = "";
    this.clear();
    this.read();
  }

  observeCamera(side: CameraPane, frame: CameraFrame, personal: boolean) {
    this.localCameras[side] = frame;
    if (personal && this.leader && !this.blocked && !this.detached) {
      this.detached = true;
      this.show();
    }
    if (personal && !document.hidden && performance.now() - this.lastCameraActivity >= 300) {
      this.lastCameraActivity = performance.now();
      this.pendingActivity = true;
    }
    if ((!this.shareCamera && !this.pendingActivity) || this.cameraTimer !== undefined) return;
    this.cameraTimer = setTimeout(() => {
      this.cameraTimer = undefined;
      this.read();
    }, 80);
  }

  observeCard(side: CameraPane, card: SharedCard | null) {
    const previous = this.localCards[side];
    if (previous?.anchor === card?.anchor && previous?.kind === card?.kind) return;
    if (card) this.localCards[side] = card;
    else delete this.localCards[side];
    if (this.shareCamera) this.read();
  }

  returnToCamera() {
    this.detached = false;
    this.show();
  }

  activity() {
    this.pendingActivity = true;
    this.read();
  }

  command(target: string | null) {
    if (!this.supportsFollow || !this.attached || this.socket?.readyState !== WebSocket.OPEN) return;
    this.error = "";
    const requestId = crypto.randomUUID();
    if (target && this.binding) {
      this.pendingFollow = requestId;
      this.callbacks?.context(this.binding, this.modeRevision, true);
    }
    this.socket.send(JSON.stringify({type: "follow", target, request_id: requestId, revision: this.topology}));
  }

  takeLead() {
    if (!this.supportsTakeLead || !this.leader || !this.attached || this.socket?.readyState !== WebSocket.OPEN) return;
    this.socket.send(JSON.stringify({type: "take_lead", request_id: crypto.randomUUID(), revision: this.topology}));
  }

  blur() {
    this.pendingActivity = false;
  }

  read() {
    if (!this.attached || this.socket?.readyState !== WebSocket.OPEN) return;
    this.socket.send(JSON.stringify({ type: "view", page: this.page, ...(this.supportsPointers ? {pointers:true} : {}), ...(this.supportsFollow ? {query: this.query, collaboration: true} : {}), ...(this.supportsTakeLead ? {draft_recovery: this.callbacks?.canRecover?.(this.page) ?? false} : {}), ...(this.shareCamera ? { cameras: this.localCameras, cards: this.localCards } : {}), view: this.view, active: this.pendingActivity }));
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
        if (!this.stopped && this.binding) this.callbacks?.context(this.binding, 0, !!this.leader);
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
            this.shareCamera = false;
            this.topology = 0;
            this.pendingFollow = null;
            this.self = undefined;
            this.epochFloor = 0;
            this.supportsPointers = message.pointers === 1;
            this.clockOffset = performance.now() - (message.clock_ms ?? 0);
            this.supportsTakeLead = message.take_lead === 1;
            this.supportsFollow = message.follow === 1;
            this.attached = true;
            this.read();
            break;
          case "follow_result":
            if (message.request_id === this.pendingFollow) this.pendingFollow = null;
            if (Number.isInteger(message.revision)) this.topology = Math.max(this.topology, message.revision);
            switch (message.status) {
              case "ok": this.error = ""; break;
              case "cooldown": this.error = ""; break;
              case "cycle": this.error = "Following would create a cycle."; break;
              case "stale": this.error = "The group changed. Try again."; break;
              case "unavailable": this.error = "Following is unavailable for this person on this page."; break;
              default: this.error = "Could not change following. Try again.";
            }
            this.show();
            this.read();
            break;
          case "pointer_reset":
            if (message.view !== this.view || message.epoch < this.epochFloor) break;
            this.epochFloor = message.epoch;
            this.resetPointers();
            this.show();
            break;
          case "pointers":
            if (this.pointerEpoch && message.epoch === this.pointerEpoch && message.view === this.view) {
              const age = Number.isFinite(message.clock_ms) ? Math.max(0, performance.now() - this.clockOffset - message.clock_ms) : 0;
              const rows = (message.rows as WirePeer[]).map(row => {
                if (!row.point) return row;
                const ttl = (row.ttl ?? 0) - age;
                return ttl > 0 ? {...row, ttl} : {id:row.id, seq:row.seq, point:null};
              });
              this.callbacks?.pointers?.({reset:false, rows});
            }
            break;
          case "follow_state": {
            if (message.view !== this.view || message.revision < this.topology) break;
            this.topology = message.revision;
            const epoch = message.pointer_epoch >= this.epochFloor ? message.pointer_epoch || 0 : 0;
            if (epoch !== this.pointerEpoch) {
              this.resetPointers();
              this.pointerEpoch = epoch;
              this.epochFloor = Math.max(epoch, this.epochFloor);
            }
            this.self = message.self;
            this.canTakeLead = message.can_take_lead === true;
            this.cooldownUntil = message.cooldown_ms > 0 ? Date.now() + message.cooldown_ms : 0;
            if (!message.leader) this.handoverNotice = "";
            if (message.leader && this.binding && message.handover_revision > this.lastHandover) {
              this.lastHandover = message.handover_revision;
              this.callbacks?.preserveDrafts?.(this.binding);
              this.handoverNotice = `${message.handover_leader ?? message.leader} took the lead.`;
              clearTimeout(this.noticeTimer);
              this.noticeTimer = setTimeout(() => { this.handoverNotice = ""; this.show(); }, 7000);
            }
            if (this.leader && !message.leader && !message.share_camera) this.error = "Following ended.";
            if (!message.leader || (message.leader_id && this.leaderId && this.leaderId !== message.leader_id)) this.detached = false;
            this.leaderId = message.leader ? message.leader_id ?? this.leaderId : undefined;
            this.leaderCards = message.cards ?? {};
            this.leaderCameras = message.cameras ?? {};
            const startSharing = !this.shareCamera && message.share_camera === true;
            this.shareCamera = message.share_camera === true;
            if (startSharing) this.read();
            this.leader = message.leader;
            this.blocked = message.blocked;
            this.modeRevision = message.mode_revision;
            if (this.binding) this.callbacks?.context(this.binding, this.modeRevision, !!this.leader || !!this.pendingFollow);
            const dst = message.destination ?? (this.checkingAccess && message.readable === false ? ["/", ""] : null);
            if (this.checkingAccess && message.readable && (!dst || (dst[0] === this.page && dst[1] === this.query))) {
              this.checkingAccess = false;
              this.callbacks?.lost();
            }
            if (Array.isArray(dst) && (dst[0] !== this.page || dst[1] !== this.query)) this.callbacks?.go(dst[0], dst[1]);
            this.show();
            break;
          }
          case "following_changed":
          case "roster_changed":
            if (this.refreshTimer === undefined) this.refreshTimer = setTimeout(() => {
              this.refreshTimer = undefined;
              if (this.socket === socket) this.read();
            }, 60);
            break;
          case "snapshot":
          case "delta":
            this.accept(message);
            break;
        }
      };
      socket.onclose = ({ code }) => {
        if (this.socket !== socket || this.stopped) return;
        this.resetPointers();
        this.socket = null;
        this.shareCamera = false;
        this.leaderCards = {};
        this.leaderCameras = {};
        this.attached = false;
        // A live cookie may have been renewed while this socket kept its original expiry.
        if (code === 4411 || code === 4403) this.checkingAccess = true;
        if (code === 4409 || code === 4401) {
          this.binding = null;
          this.lastHandover = 0;
          this.handoverNotice = "";
        }
        if ([4403, 4406, 4410].includes(code)) {
          this.clear();
          if (code === 4403) this.callbacks?.lost();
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
    this.resetPointers();
    clearTimeout(this.refreshTimer);
    clearTimeout(this.cameraTimer);
    clearTimeout(this.retry);
    clearTimeout(this.noticeTimer);
    this.socket?.close();
  }
}
