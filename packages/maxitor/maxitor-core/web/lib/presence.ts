import type { FollowNotice } from "./notifications";
import type { FormPreview, Previews, Surface } from "@maxitor/panel/windows";
import type { AnchorPoint, PeerPoint, PanelFocus, CameraFrame, CameraFrames, CameraPane, PaneCards, SharedCard } from "@maxitor/panel/protocol";

// A live tab has no binding in storage. Only a departing document can leave
// a single-use handoff, since a new tab can copy its opener's sessionStorage.
const reloadKey = "maxitor.follow.reload";
const reloadGraceMs = 15_000;

function takeReload(owner: string) {
  try {
    const raw = sessionStorage.getItem(reloadKey);
    sessionStorage.removeItem(reloadKey);
    const [navigation] = performance.getEntriesByType("navigation") as PerformanceNavigationTiming[];
    if (!raw || navigation?.type !== "reload") return;
    const saved = JSON.parse(raw);
    if (saved?.owner !== owner || typeof saved.binding !== "string" || !/^[a-f0-9]{96}$/.test(saved.binding)) return;
    if (!Number.isSafeInteger(saved.at) || saved.at > Date.now() || Date.now() - saved.at >= reloadGraceMs) return;
    return {
      binding: saved.binding as string,
      following: saved.following === true,
      handover: Number.isSafeInteger(saved.handover) && saved.handover >= 0 ? Number(saved.handover) : 0,
    };
  } catch {
    // Disabled storage or a malformed handoff falls back to normal admission.
    return;
  }
}

export type Person = { id: string; name: string; followers: number; away: boolean };
export type WirePeer = PeerPoint & {point: (AnchorPoint & {pane:CameraPane}) | null};
export type PointerBatch = {reset: boolean; rows: WirePeer[]};
export type HeaderMenu = "people" | "me" | "orgs" | "invite" | "methods" | `person:${string}`;
export type HistoryPreview = {
  legend: boolean;
  hideSmall: boolean;
  view?: {from:number; to:number};
  hover?: {x:number; y:number};
};
export type TreeView = {branches:string[]; collapsed:boolean};
export type ShellView = {
  panels?: Partial<Record<CameraPane, PanelFocus>>;
  tree?: TreeView;
  menu?: Exclude<HeaderMenu, `person:${string}`> | "person";
  person?: string;
  history?: boolean;
  scale?: HistoryPreview;
};
export type Presence = {
  pointerEpoch?: number;
  people: Person[];
  unavailable: boolean;
  followSupported?: boolean;
  takeLeadSupported?: boolean;
  canTakeLead?: boolean;
  cooldownUntil?: number;
  shell?: ShellView;
  previews?: Previews;
  sharingPreview?: boolean;
  cards?: PaneCards;
  cameras?: CameraFrames;
  detached?: boolean;
  leaderId?: string;
  self?: string;
  leader?: string | null;
  blocked?: boolean;
  error?: string;
  checkingAccess?: boolean;
  accessRevision?: number;
  journalReadable?: boolean;
};
// The first snapshot must keep the frame that opened while the tab was connecting.
export const initialPresence: Presence = { people: [], unavailable: false, accessRevision: 0 };

type Callbacks = {
  notify?: (event: FollowNotice) => void;
  pointers?: (batch: PointerBatch) => void;
  context: (binding: string, revision: number, readOnly: boolean) => void;
  canRecover?: (page: string) => boolean;
  preserveDrafts?: (binding: string) => void;
  go: (page: string, query: string) => void;
  lost: () => void;
  recheck?: (page: string) => void | Promise<void>;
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
  private localShell: ShellView = {};
  private leaderShell: ShellView = {};
  private localCards: PaneCards = {};
  private leaderCards: PaneCards = {};
  private localCameras: CameraFrames = {};
  private leaderCameras: CameraFrames = {};
  private leaderId?: string;
  private shareCamera = false;
  private supportsPreview = false;
  private supportsWindows = false;
  private supportsFocusScroll = false;
  private supportsAttention = false;
  private lastClick = -Infinity;
  private localPreviews: Previews = {};
  private leaderPreviews: Previews = {};
  private previewTimer?: ReturnType<typeof setTimeout>;
  private previewPending = false;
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
  private readonly owner?: string;
  private checkedReload = false;
  private resumingFollower = false;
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
  private accessRevision = 0;

  private journalPage() {
    return this.page === "/event_log" || this.page.startsWith("/event_log/");
  }

  private checkAgain() {
    this.accessRevision++;
    this.checkingAccess = true;
    this.localCards = {};
    this.localShell = {};
    this.localPreviews = {};
    this.leaderPreviews = {};
    this.leaderShell = {};
    this.leaderCards = {};
  }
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

  constructor(code: string, render: (state: Presence) => void, callbacks?: Callbacks, account?: string) {
    this.code = code;
    this.callbacks = callbacks;
    this.render = render;
    if (account) this.owner = JSON.stringify([code, account]);
  }

  private show() {
    this.render({
      people: this.supportsFollow && !this.self ? [] : [...this.people.values()]
        .filter(person => person.id !== this.self || person.followers > 0)
        .sort((a, b) => Number(b.id === this.self) - Number(a.id === this.self)
          || a.name.localeCompare(b.name) || a.id.localeCompare(b.id)),
      unavailable: this.unavailable,
      accessRevision: this.accessRevision,
      journalReadable: this.journalPage() && !this.checkingAccess && this.attached,
      pointerEpoch:this.pointerEpoch,
      followSupported: this.attached ? this.supportsFollow : undefined,
      takeLeadSupported: this.attached && this.supportsTakeLead,
      canTakeLead: this.canTakeLead,
      cooldownUntil: this.cooldownUntil,
      previews: this.leaderPreviews,
      sharingPreview: this.shareCamera && this.supportsPreview,
      shell:this.leaderShell, cards: this.leaderCards, cameras: this.leaderCameras, detached: this.detached, leaderId: this.leaderId,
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

  motion(pane: CameraPane, point: AnchorPoint | null, click = false) {
    if (!this.pointerEpoch || this.socket?.readyState !== WebSocket.OPEN || this.socket.bufferedAmount > 4096) return;
    if (click) {
      // A press is a short-lived cue. It must not overwrite the coalesced motion.
      if (!point || !this.supportsAttention || performance.now() - this.lastClick < 50) return;
      this.lastClick = performance.now();
      this.socket.send(JSON.stringify({type:"pointer", epoch:this.pointerEpoch, view:this.view,
        seq:++this.pointerSequence, point:{...point, pane}, click:true}));
      return;
    }
    // A delayed leave from the previous comparison pane must not clear the new one.
    if (!point && this.pendingMotion && this.pendingMotion.pane !== pane) return;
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

  panelSource() {
    return this.binding && this.socket?.readyState === WebSocket.OPEN
      ? {tab: this.binding, tab_revision: this.modeRevision, view: this.view, source: this.page}
      : null;
  }

  navigate(page: string, query = "") {
    if (page === this.page && query === this.query) return;
    const previous = this.page;
    this.page = page;
    if (previous !== page && this.journalPage()) this.checkAgain();
    this.query = query;
    this.resetPointers();
    this.view++;
    this.stopPreview();
    this.localPreviews = {};
    this.localCards = {};
    this.localShell = {...this.localShell, panels:undefined};
    this.leaderShell = {};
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

  observePreview(surface: Surface, value: FormPreview | null) {
    if (!value && !this.localPreviews[surface]) return;
    if (value) this.localPreviews[surface] = value;
    else {
      delete this.localPreviews[surface];
      clearTimeout(this.previewTimer);
      this.previewTimer = undefined;
      this.previewPending = false;
    }
    this.sendPreview();
  }

  private stopPreview() {
    clearTimeout(this.previewTimer);
    this.previewTimer = undefined;
    this.previewPending = false;
    this.leaderPreviews = {};
  }

  private sendPreview() {
    if (!this.shareCamera || !this.supportsPreview) return;
    if (this.previewTimer !== undefined) {
      this.previewPending = true;
      return;
    }
    // A 2,400-byte block becomes 3,200 ASCII characters. Keep the adapter's 4 KiB limit.
    const encoder = new TextEncoder();
    const encode = (layout: boolean) => encoder.encode(JSON.stringify(this.localPreviews, (key, value) => {
      if (key === "layout" && !layout || key === "focusScroll" && !this.supportsFocusScroll) return undefined;
      return value;
    }));
    let bytes = encode(this.supportsWindows);
    if (this.supportsWindows && bytes.length > 76800) bytes = encode(false);
    const data = bytes.length <= 76800 ? bytes : encoder.encode("{}");
    let part = 0;
    const send = () => {
      this.previewTimer = undefined;
      if (!this.shareCamera || this.socket?.readyState !== WebSocket.OPEN) return;
      if (part * 2400 >= data.length) {
        if (this.previewPending) {
          this.previewPending = false;
          this.sendPreview();
        }
        return;
      }
      const block = data.subarray(part * 2400, (part + 1) * 2400);
      const complete = (part + 1) * 2400 >= data.length;
      this.socket.send(JSON.stringify({type:"preview", view:this.view, part, complete, data:btoa(String.fromCharCode(...block))}));
      part++;
      this.previewTimer = setTimeout(send, 40);
    };
    send();
  }

  observeFocus(side: CameraPane, focus: PanelFocus | null) {
    const panels = {...this.localShell.panels};
    if (JSON.stringify(panels[side] ?? null) === JSON.stringify(focus)) return;
    if (focus) panels[side] = focus;
    else delete panels[side];
    this.observeShell({panels});
  }

  observeShell(update: ShellView) {
    const next = {...this.localShell, ...update};
    if (JSON.stringify(next) === JSON.stringify(this.localShell)) return;
    this.localShell = next;
    if (this.shareCamera) this.read();
  }

  observeCard(side: CameraPane, card: SharedCard | null) {
    const previous = this.localCards[side];
    if (JSON.stringify(previous ?? null) === JSON.stringify(card)) return;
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
    const {tree, panels, ...base} = this.localShell;
    const shell: ShellView = this.supportsAttention ? {...base, panels, tree} : base;
    const frame = {
      type:"view", page:this.page, view:this.view, active:this.pendingActivity,
      ...(this.supportsPointers ? {pointers:true} : {}),
      ...(this.supportsFollow ? {query:this.query, collaboration:true} : {}),
      ...(this.supportsTakeLead ? {draft_recovery:this.callbacks?.canRecover?.(this.page) ?? false} : {}),
      ...(this.shareCamera ? {cameras:this.localCameras, cards:this.localCards, shell} : {}),
    };
    let wire = JSON.stringify(frame);
    // Preserve the adapter's 4 KiB frame budget even on a long comparison URL.
    if (frame.shell && (tree || panels)) {
      const encoder = new TextEncoder();
      const excess = encoder.encode(wire).length - 4096;
      if (excess > 0 && tree) {
        // Each additional quoted tag and separator costs 27 bytes. Keep the
        // latest openings and leave the full local tree intact for shorter URLs.
        const skip = Math.ceil((excess + 1) / 27);
        frame.shell.tree = {...tree, branches:tree.branches.slice(skip)};
        wire = JSON.stringify(frame);
        if (encoder.encode(wire).length > 4096) {
          delete frame.shell.tree;
          wire = JSON.stringify(frame);
        }
      }
      if (excess > 0 && encoder.encode(wire).length > 4096) {
        delete frame.shell.panels;
        wire = JSON.stringify(frame);
      }
    }
    this.socket.send(wire);
    this.pendingActivity = false;
  }

  prepareReload() {
    if (this.stopped || !this.owner || !this.binding) return;
    const following = !!this.leader || !!this.pendingFollow || this.resumingFollower;
    if (!following && !this.shareCamera) return;
    try {
      sessionStorage.setItem(reloadKey, JSON.stringify({
        owner:this.owner, at:Date.now(), binding:this.binding, following, handover:this.lastHandover,
      }));
    } catch {
      // Storage failure must not interfere with the browser's navigation.
    }
  }

  async connect() {
    if (this.stopped) return;
    try {
      if (!this.checkedReload && this.owner) {
        // A development mount may be disposed immediately. Only the surviving
        // frame may consume the handoff, before its panels are mounted.
        await Promise.resolve();
        if (this.stopped) return;
        this.checkedReload = true;
        const saved = takeReload(this.owner);
        if (saved) {
          this.binding = saved.binding;
          this.lastHandover = saved.handover;
          this.resumingFollower = saved.following;
          // A stored value cannot grant writes or identify the current leader.
          this.callbacks?.context(saved.binding, 0, true);
        }
      }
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
        if (!this.stopped && this.binding) this.callbacks?.context(this.binding, 0, !!this.leader || this.resumingFollower);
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
            this.supportsPreview = message.preview === 1;
            this.supportsWindows = message.windows === 1;
            this.supportsFocusScroll = message.focus_scroll === 1;
            this.supportsAttention = message.attention === 1;
            this.attached = true;
            this.read();
            break;
          case "follower_joined":
            this.callbacks?.notify?.({kind: "follow", name: message.name, person: message.person});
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
              const rows: WirePeer[] = [];
              for (const row of message.rows as WirePeer[]) {
                const ttl = (row.ttl ?? 0) - age;
                if (row.point && ttl > 0) rows.push({...row, ttl});
                // An expired press is not a pointer leave.
                else if (!row.click) rows.push({id:row.id, seq:row.seq, point:null});
              }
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
            if (message.leader && this.binding && message.handover_revision > this.lastHandover) {
              this.lastHandover = message.handover_revision;
              this.callbacks?.preserveDrafts?.(this.binding);
              this.callbacks?.notify?.({kind: "handover", name: message.handover_leader ?? message.leader, person: message.leader_id});
            }
            this.resumingFollower = false;
            if (!message.leader || (message.leader_id && this.leaderId && this.leaderId !== message.leader_id)) this.detached = false;
            this.leaderId = message.leader ? message.leader_id ?? this.leaderId : undefined;
            if (this.shareCamera && !message.share_camera) this.stopPreview();
            this.leaderPreviews = message.previews ?? {};
            this.leaderShell = message.shell ?? {};
            this.leaderCards = message.cards ?? {};
            this.leaderCameras = message.cameras ?? {};
            const startSharing = !this.shareCamera && message.share_camera === true;
            this.shareCamera = message.share_camera === true;
            if (startSharing) this.read();
            this.leader = message.leader;
            this.blocked = message.blocked;
            this.modeRevision = message.mode_revision;
            if (this.binding) this.callbacks?.context(this.binding, this.modeRevision, !!this.leader || !!this.pendingFollow);
            // A reconnect after a lifecycle change must keep the member's own plugin URL.
            // The frame distinguishes a missing attachment from a temporarily offline provider.
            const ownPage = !this.leader && !this.pendingFollow && !message.destination && !this.journalPage()
              && this.page !== "/" && !this.page.startsWith("/core/");
            if (message.readable === false && ownPage && this.callbacks?.recheck) {
              const revision = this.accessRevision;
              const check = this.callbacks.recheck(this.page);
              if (this.checkingAccess) {
                void Promise.resolve(check).then(() => {
                  if (this.socket !== socket || this.view !== message.view || revision !== this.accessRevision || !this.checkingAccess) return;
                  this.checkingAccess = false;
                  this.callbacks?.lost();
                  this.show();
                });
                break;
              }
            }
            if (this.journalPage() && message.readable === false && !this.checkingAccess) this.checkAgain();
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
        // Copy private inputs synchronously before the access check unmounts the current panel.
        if (code === 4411 && this.attached && this.binding && !this.checkingAccess &&
            !this.leader && !this.pendingFollow && !this.resumingFollower) {
          try {
            if (this.callbacks?.canRecover?.(this.page)) this.callbacks.preserveDrafts?.(this.binding);
          } catch {
            // A stale frame or an uncloneable value must never prevent an access check.
          }
        }
        this.resetPointers();
        this.socket = null;
        this.stopPreview();
        this.shareCamera = false;
        this.leaderShell = {};
        this.leaderCards = {};
        this.leaderCameras = {};
        this.attached = false;
        // A live cookie may have been renewed while this socket kept its original expiry.
        if (code === 4411 || code === 4403 || this.journalPage()) this.checkAgain();
        if (code === 4409 || code === 4401) {
          this.binding = null;
          this.lastHandover = 0;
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
    this.stopPreview();
    this.resetPointers();
    clearTimeout(this.refreshTimer);
    clearTimeout(this.cameraTimer);
    clearTimeout(this.retry);
    this.socket?.close();
  }
}
