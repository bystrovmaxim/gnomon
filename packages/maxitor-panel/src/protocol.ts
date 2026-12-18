// @maxitor/panel — the panel protocol (the plugin concept, 7.6; specs/077-core-frame/contracts/panel-protocol.md).
// The core and a plugin's page in the right panel talk only by these messages. Each side accepts a message from its
// own origin and the expected window only, and drops one whose shape it does not know.

export type Query = Record<string, string>;

/** A scene centre for older panels and the exact screen translation for current ones. */
export type CameraFrame = { x: number; y: number; zoom: number; origin?: { x: number; y: number }; viewport?: { width: number; height: number } };
export type CameraPane = "one" | Side;
export type DialogFields = { email?: string; jobTitle?: string; administrator?: boolean; policy?: "any_user" | "administrators" };
// The core may supply text for a locally rendered dialog. This travels only towards the viewer.
export type DialogInput = { label: string; value: string; focusScroll?: [number, number] };

function dialogInputs(value: unknown): DialogInput[] | null {
  if (!Array.isArray(value) || value.length > 32) return null;
  const inputs: DialogInput[] = [];
  let focused = false;
  for (const item of value) {
    if (!item || typeof item.label !== "string" || item.label.length > 160 ||
        typeof item.value !== "string" || Array.from(item.value).length > 10000) return null;
    const {label, value: text, focusScroll} = item;
    if (focusScroll !== undefined) {
      if (focused || !Array.isArray(focusScroll) || focusScroll.length !== 2 ||
          !focusScroll.every(n => Number.isFinite(n) && Math.abs(n) <= 1_000_000)) return null;
      focused = true;
      inputs.push({label, value:text, focusScroll:[focusScroll[0], focusScroll[1]]});
    } else inputs.push({label, value:text});
  }
  return inputs;
}

export type SharedCard = { anchor: string; kind: "card" | "tooltip" | "dialog"; fields?: DialogFields };
export type PaneCards = Partial<Record<CameraPane, SharedCard>>;
export type CameraFrames = Partial<Record<CameraPane, CameraFrame>>;

export function cameraFrame(value: unknown): value is CameraFrame {
  if (!value || typeof value !== "object") return false;
  const { x, y, zoom, origin, viewport } = value as CameraFrame;
  if (origin !== undefined && (!origin || ![origin.x, origin.y].every(n => Number.isFinite(n) && Math.abs(n) <= 1e8))) return false;
  if (viewport !== undefined && (!viewport || ![viewport.width, viewport.height].every(n => Number.isFinite(n) && n > 0 && n <= 100_000))) return false;
  return Number.isFinite(x) && Math.abs(x) <= 1e8 && Number.isFinite(y) && Math.abs(y) <= 1e8
    && Number.isFinite(zoom) && zoom >= 0.1 && zoom <= 4;
}

export function cameraScope(path: string, query: Query, at: string | null, side: Side | null) {
  return JSON.stringify([path, Object.entries(query).sort(([a], [b]) => a.localeCompare(b)), at, side]);
}

export const CANVAS_BACKGROUND = "canvas:background";
export const PANEL_VIEWPORT = "panel:viewport";
export type AnchorPoint = { anchor: string; x: number; y: number };
export type PanelFocus = {selection?:string; legend?:boolean};
export type PeerPoint = { click?: boolean; id: string; name?: string; seq: number; ttl?: number; point: AnchorPoint | null };

function anchorPoint(value: unknown): value is AnchorPoint {
  if (!value || typeof value !== "object") return false;
  const {anchor, x, y} = value as AnchorPoint;
  if (typeof anchor !== "string" || !/^[a-zA-Z0-9_.:-]{1,200}$/.test(anchor)) return false;
  const min = anchor === CANVAS_BACKGROUND ? -100_000_000 : 0;
  const max = anchor === CANVAS_BACKGROUND ? 100_000_000 : anchor === PANEL_VIEWPORT ? 100_000 : 1;
  return [x, y].every(n => Number.isFinite(n) && n >= min && n <= max);
}

function peerPoint(value: unknown): value is PeerPoint {
  if (!value || typeof value !== "object") return false;
  const {id, name, seq, ttl, point, click} = value as PeerPoint;
  if (click !== undefined && (click !== true || !point || !ttl || ttl > 700)) return false;
  return typeof id === "string" && id.length <= 128 && Number.isSafeInteger(seq) && seq >= 0
    && (point === null || (anchorPoint(point) && typeof name === "string" && Number.isFinite(ttl) && ttl! > 0 && ttl! <= 10000));
}

function cardOf(value: unknown): SharedCard | null | undefined {
  if (value === null) return null;
  if (!value || typeof value !== "object") return undefined;
  const {anchor, kind} = value as SharedCard;
  if (typeof anchor !== "string" || !/^[a-zA-Z0-9_.:-]{1,200}$/.test(anchor) || (kind !== "card" && kind !== "tooltip" && kind !== "dialog")) return undefined;
  if (kind === "dialog") {
    const fields = (value as SharedCard).fields;
    const safe: DialogFields = {};
    if (fields && typeof fields === "object") {
      if (anchor === "dialog:invite") {
        if (typeof fields.email === "string" && fields.email.length <= 254) safe.email = fields.email;
        if (typeof fields.administrator === "boolean") safe.administrator = fields.administrator;
      }
      if (anchor === "dialog:invite" || anchor.startsWith("users:")) {
        if (typeof fields.jobTitle === "string" && fields.jobTitle.length <= 160) safe.jobTitle = fields.jobTitle;
      }
      if (anchor === "dialog:invitation-policy" && (fields.policy === "any_user" || fields.policy === "administrators")) safe.policy = fields.policy;
    }
    if (Object.keys(safe).length) return {anchor, kind, fields:safe};
  }
  return {anchor, kind};
}

/** The arrows a page passes to the core with panel.keys, Shift held. */
export const STEP_KEYS = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"] as const;
export type StepKeyName = (typeof STEP_KEYS)[number];

/** From the page to the core. */
export type PageMessage =
  | { type: "panel.motion"; scope: string; point: AnchorPoint | null }
  | { type: "panel.card"; scope: string; card: SharedCard | null }
  | { type: "panel.camera"; scope: string; frame: CameraFrame; personal: boolean }
  /** `shell`: the page renders the shell of @maxitor/panel, `shellVersion` its version (spec 078, FR-020). */
  | { type: "panel.ready"; build: string; shell: boolean; shellVersion: string; draftRecovery?: boolean }
  /** How the page answers the core's time scale, given when it opens and whenever it gives a new one (spec 082). */
  | { type: "panel.history"; history: PageHistory }
  | { type: "panel.navigate"; path: string; query: Query; mode: "push" | "replace" }
  | { type: "panel.pageUnavailable"; path: string; scope: Query }
  | { type: "panel.title"; text: string }
  | { type: "panel.notify"; text: string }
  | { type: "panel.open"; owner: string; path: string; query: Query }
  /** The anchors of what the page holds but its filters leave out now (spec 081, FR-013). */
  | { type: "panel.hidden"; anchors: string[] }
  /** Shift and an arrow pressed in the page: the core steps the moment (← →) or a comparison's changes (↑ ↓) (spec 079, FR-005). */
  | { type: "panel.keys"; key: StepKeyName }
  /** The anchor chain under the pointer, the deepest first; null when the pointer left (spec 079, FR-021). */
  | { type: "panel.pointer"; chain: string[] | null }
  /** An element chosen — a click, a selection, a step. */
  | { type: "panel.choose"; chain: string[] }
  /** What the page did with panel.mark or panel.bring: the anchor it showed, whether it was the deepest, whether its
      filters hid it, whether it moved the camera. */
  | { type: "panel.shown"; chain: string[]; anchor: string | null; held: boolean; hidden: boolean; brought: boolean }
  /** What a comparison counts, for the pill. */
  | { type: "panel.counts"; added: number; removed: number; changed: number }
  /** Back to now, one moment: after a page's own writing in the past — a rollback — the screen shows its result. */
  | { type: "panel.now" };

/** Which panel of Side by side a page is drawn in. */
export type Side = "a" | "b";

/** The page's moment and what it is compared with (spec 079, FR-019): One `at`; Diff `at` = B, `against` = A; Side by
    side `at` its own moment, `against` the other's, `side` which panel it is. `milestone`: the id `at` stands on exactly. */
export type MomentContext = { at: string | null; against: string | null; side: Side | null; milestone: string | null };

/** From the core to the page. */
export type CoreMessage =
  | { type: "panel.peers"; scope: string; enabled: boolean; reset: boolean; rows: PeerPoint[] }
  | { type: "panel.leaderCard"; scope: string; card: SharedCard | null; inputs?: DialogInput[] }
  | { type: "panel.applyCamera"; scope: string; frame: CameraFrame }
  | { type: "panel.location"; path: string; query: Query; at: string | null; against: string | null; side: Side | null; milestone: string | null }
  | { type: "panel.watermark"; at: string }
  /** Light the deepest anchor of the chain the page holds, if it is in view; null clears. */
  | { type: "panel.mark"; chain: string[] | null }
  /** Bring the deepest anchor of the chain the page holds into view, keeping the zoom, and light it. */
  | { type: "panel.bring"; chain: string[] }
  /** Shift + ↑ ↓ pressed in the core's frame: step the comparison's changes. */
  | { type: "panel.step"; delta: -1 | 1 };

const text = (value: unknown): value is string => typeof value === "string";
const path = (value: unknown): value is string => text(value) && value.startsWith("/") && !value.startsWith("//");
/** The most anchors one message may carry: a list of 10,000 rows and its other marks. */
export const MAX_HIDDEN = 20_000;
const anchors = (value: unknown): value is string[] => Array.isArray(value) && value.length <= MAX_HIDDEN && value.every(text);
/** The most anchors a chain holds, and the longest anchor. */
export const MAX_CHAIN = 8;
export const MAX_ANCHOR = 200;
const chain = (value: unknown): value is string[] =>
  Array.isArray(value) && value.length > 0 && value.length <= MAX_CHAIN && value.every((anchor) => text(anchor) && anchor.length > 0 && anchor.length <= MAX_ANCHOR);
const count = (value: unknown): value is number => Number.isInteger(value) && (value as number) >= 0;
const moment = (value: unknown): value is string | null => value === null || text(value);
const side = (value: unknown): value is Side | null => value === null || value === "a" || value === "b";
const query = (value: unknown): value is Query =>
  typeof value === "object" && value !== null && !Array.isArray(value) && Object.values(value).every(text);

/** The message, when it is a page's message of a known shape; null otherwise. */
export function pageMessage(data: unknown): PageMessage | null {
  if (typeof data !== "object" || data === null) return null;
  const m = data as Record<string, unknown>;
  switch (m.type) {
    case "panel.motion":
      return text(m.scope) && (m.point === null || anchorPoint(m.point)) ? {type:m.type, scope:m.scope, point:m.point} : null;
    case "panel.card": {
      const card = cardOf(m.card);
      return text(m.scope) && card !== undefined ? { type: m.type, scope: m.scope, card } : null;
    }
    case "panel.camera":
      return text(m.scope) && cameraFrame(m.frame) && typeof m.personal === "boolean" ? {type: m.type, scope: m.scope, frame: m.frame, personal: m.personal} : null;
    case "panel.ready":
      // A page built before the shell sends neither field: it is a page without the shell.
      if (!text(m.build)) return null;
      if ((m.shell !== undefined && typeof m.shell !== "boolean") || (m.shellVersion !== undefined && !text(m.shellVersion))) return null;
      return { type: m.type, build: m.build, shell: m.shell === true, shellVersion: text(m.shellVersion) ? m.shellVersion : "", ...(m.draftRecovery === true ? {draftRecovery:true} : {}) };
    case "panel.history": {
      const history = historyOf(m.history);
      return history ? { type: m.type, history } : null;
    }
    case "panel.navigate":
      return path(m.path) && query(m.query) && (m.mode === "push" || m.mode === "replace") ? { type: m.type, path: m.path, query: m.query, mode: m.mode } : null;
    case "panel.notify": {
      if (Object.keys(m).length !== 2 || !text(m.text) || m.text.length > 480 ||
          /[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/u.test(m.text)) return null;
      const body = m.text.trim().replace(/\s+/gu, " ").replace(/(?<!\.)\.$/u, "").trimEnd();
      return body && Array.from(body).length <= 240 ? { type: m.type, text: body } : null;
    }
    case "panel.pageUnavailable": {
      if (Object.keys(m).length !== 3 || !path(m.path) || !query(m.scope) || /[?#\\\\]/.test(m.path)) return null;
      try {
        for (const part of m.path.split("/")) {
          const decoded = decodeURIComponent(part);
          if (decoded === "." || decoded === ".." || /[\/\\\\]/.test(decoded)) return null;
        }
      } catch { return null; }
      return {type: m.type, path: m.path, scope: m.scope};
    }
    case "panel.title":
      return text(m.text) ? { type: m.type, text: m.text.slice(0, 200) } : null;
    case "panel.open":
      return text(m.owner) && path(m.path) && query(m.query) ? { type: m.type, owner: m.owner, path: m.path, query: m.query } : null;
    case "panel.hidden":
      return anchors(m.anchors) ? { type: m.type, anchors: m.anchors } : null;
    case "panel.keys":
      return (STEP_KEYS as readonly unknown[]).includes(m.key) ? { type: m.type, key: m.key as StepKeyName } : null;
    case "panel.pointer":
      return m.chain === null || chain(m.chain) ? { type: m.type, chain: m.chain } : null;
    case "panel.choose":
      return chain(m.chain) ? { type: m.type, chain: m.chain } : null;
    case "panel.shown":
      return chain(m.chain) && (m.anchor === null || (text(m.anchor) && m.chain.includes(m.anchor))) && typeof m.held === "boolean" && typeof m.hidden === "boolean" && typeof m.brought === "boolean"
        ? { type: m.type, chain: m.chain, anchor: m.anchor, held: m.held, hidden: m.hidden, brought: m.brought }
        : null;
    case "panel.now":
      return { type: m.type };
    case "panel.counts":
      return count(m.added) && count(m.removed) && count(m.changed) ? { type: m.type, added: m.added, removed: m.removed, changed: m.changed } : null;
    default:
      return null;
  }
}

/** The message, when it is the core's message of a known shape; null otherwise. */
export function coreMessage(data: unknown): CoreMessage | null {
  if (typeof data !== "object" || data === null) return null;
  const m = data as Record<string, unknown>;
  switch (m.type) {
    case "panel.peers":
      return text(m.scope) && typeof m.enabled === "boolean" && typeof m.reset === "boolean" && Array.isArray(m.rows)
        && m.rows.length <= 128 && m.rows.every(peerPoint) ? {type:m.type, scope:m.scope, enabled:m.enabled, reset:m.reset, rows:m.rows} : null;
    case "panel.leaderCard": {
      const card = cardOf(m.card);
      if (!text(m.scope) || card === undefined) return null;
      if (m.inputs === undefined) return {type:m.type, scope:m.scope, card};
      const inputs = dialogInputs(m.inputs);
      return inputs && card?.kind === "dialog" ? {type:m.type, scope:m.scope, card, inputs} : null;
    }
    case "panel.applyCamera":
      return text(m.scope) && cameraFrame(m.frame) ? {type: m.type, scope: m.scope, frame: m.frame} : null;
    case "panel.location": {
      // A core before the scale's context sends none of its fields: they are null, one moment.
      const against = m.against ?? null;
      const where = m.side ?? null;
      const milestone = m.milestone ?? null;
      return path(m.path) && query(m.query) && moment(m.at) && moment(against) && side(where) && moment(milestone)
        ? { type: m.type, path: m.path, query: m.query, at: m.at, against, side: where, milestone }
        : null;
    }
    case "panel.watermark":
      return text(m.at) ? { type: m.type, at: m.at } : null;
    case "panel.mark":
      return m.chain === null || chain(m.chain) ? { type: m.type, chain: m.chain } : null;
    case "panel.bring":
      return chain(m.chain) ? { type: m.type, chain: m.chain } : null;
    case "panel.step":
      return m.delta === -1 || m.delta === 1 ? { type: m.type, delta: m.delta } : null;
    default:
      return null;
  }
}

/** Whether a message event comes from this origin and from the expected window. */
export function trusted(event: MessageEvent, expected: Window | null | undefined): boolean {
  return expected !== null && expected !== undefined && event.origin === window.location.origin && event.source === expected;
}

// ── a page's history (spec 082, FR-001 – FR-005; spec 079, history format 2): how a page sets up the core's time
// scale, given by the page in its code, never declared in navigation.yaml; the shape a message may carry, and the
// core's check of every name and every promise.

/** The comparisons a page may offer beside one moment. */
export const COMPARISONS = ["diff", "side_by_side"] as const;
export type Comparison = (typeof COMPARISONS)[number];

/** The core's palette of points, the looks of a point and the lines leading to it. */
export const TONES = ["neutral", "purple", "blue", "green", "amber", "red"] as const;
export const LOOKS = ["filled", "hollow", "dashed"] as const;
export const LEADS = ["solid", "dashed"] as const;
export type Tone = (typeof TONES)[number];
export type Look = (typeof LOOKS)[number];
export type Lead = (typeof LEADS)[number];

/** One kind of the page's points: how its point is drawn and what the legend says of it. */
export type Kind = { tone: Tone; look: Look; lead: Lead; term: string; def: string };

/** An action a page offers on a milestone of its kinds, called exactly on it: Roll back to {ref}. */
export type MilestoneAction = { on: "milestone"; kinds: string[]; title: string; action: string; ask: boolean };

/**
 * A page's history, format 2: its reading action (the bars over a stretch are counted from it), its own bars, its
 * milestones and a milestone's card — actions of the plugin —; its vocabulary of points, `kinds`, in the legend's
 * order; `small` and `flag`, the sentences that promise small points and flags; its comparisons, narrowing the
 * passport's; and the actions it offers on a milestone. A page that gives none is offered one moment only.
 */
export type PageHistory = {
  read?: string;
  bars?: string;
  milestones?: string;
  card?: string;
  compare?: Comparison[];
  kinds?: Record<string, Kind>;
  small?: string;
  flag?: string;
  actions?: MilestoneAction[];
};

/** What a plugin version allows: its actions' names and its passport's `history.compare`. */
export type HistoryAllowed = { actions: readonly string[]; compare: readonly string[] };

const NAME = /^[a-z][a-z0-9_]{0,62}$/;
const KIND = /^[a-z][a-z0-9_]{0,31}$/;
const ROLES = ["read", "bars", "milestones", "card"] as const;
/** The most kinds a page may declare, and the longest words it may give. */
export const MAX_KINDS = 12;
const TERM = 40;
const DEF = 200;
const PROMISE = 160;

const record = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);
const strings = (value: unknown): value is string[] => Array.isArray(value) && value.every(text);

/** The history, when a message carries one of a known shape; null otherwise. Words are checked by checkHistory. */
export function historyOf(value: unknown): PageHistory | null {
  if (!record(value)) return null;
  const history: PageHistory = {};
  for (const role of ROLES) {
    const name = value[role];
    if (name === undefined) continue;
    if (typeof name !== "string" || !NAME.test(name)) return null;
    history[role] = name;
  }
  if (value.compare !== undefined) {
    if (!Array.isArray(value.compare) || !value.compare.every((each) => (COMPARISONS as readonly unknown[]).includes(each))) return null;
    history.compare = [...new Set(value.compare as Comparison[])];
  }
  if (value.kinds !== undefined) {
    if (!record(value.kinds)) return null;
    const kinds: Record<string, Kind> = {};
    for (const [key, kind] of Object.entries(value.kinds)) {
      if (!record(kind) || !["tone", "look", "lead", "term", "def"].every((field) => text(kind[field]))) return null;
      kinds[key] = { tone: kind.tone, look: kind.look, lead: kind.lead, term: kind.term, def: kind.def } as Kind;
    }
    history.kinds = kinds;
  }
  for (const promise of ["small", "flag"] as const) {
    if (value[promise] === undefined) continue;
    if (!text(value[promise])) return null;
    history[promise] = value[promise] as string;
  }
  if (value.actions !== undefined) {
    if (!Array.isArray(value.actions)) return null;
    const actions: MilestoneAction[] = [];
    for (const action of value.actions) {
      if (!record(action) || !text(action.on) || !strings(action.kinds) || !text(action.title) || !text(action.action) || typeof action.ask !== "boolean") return null;
      actions.push({ on: action.on as "milestone", kinds: action.kinds, title: action.title, action: action.action, ask: action.ask });
    }
    history.actions = actions;
  }
  return history;
}

/**
 * The core's check of a page's history: every action it names must be one of the version's, its comparisons must
 * narrow the passport's, its kinds must hold the core's words, its promises must be short, and an action on a
 * milestone must name declared kinds. What does not hold is refused by name and left out; the rest is kept.
 */
export function checkHistory(history: PageHistory, allowed: HistoryAllowed): { kept: PageHistory; refused: string[] } {
  const actions = new Set(allowed.actions);
  const refused: string[] = [];
  const kept: PageHistory = { ...history };
  for (const role of ROLES) {
    const name = history[role];
    if (name !== undefined && !actions.has(name)) {
      refused.push(`${role} names ${JSON.stringify(name)}, which is no action of the plugin`);
      delete kept[role];
    }
  }
  if (history.compare) {
    const wider = history.compare.filter((each) => !allowed.compare.includes(each));
    for (const each of wider) refused.push(`compare offers ${JSON.stringify(each)}, which the passport's history does not`);
    kept.compare = history.compare.filter((each) => allowed.compare.includes(each));
  } else {
    kept.compare = allowed.compare.filter((each): each is Comparison => (COMPARISONS as readonly string[]).includes(each));
  }
  if (history.kinds) {
    const kinds: Record<string, Kind> = {};
    for (const [key, kind] of Object.entries(history.kinds)) {
      if (!KIND.test(key)) refused.push(`the kind ${JSON.stringify(key)} is no name of a kind`);
      else if (Object.keys(kinds).length >= MAX_KINDS) refused.push(`the kind ${JSON.stringify(key)} is past the ${MAX_KINDS} a page may declare`);
      else if (!(TONES as readonly string[]).includes(kind.tone)) refused.push(`the kind ${JSON.stringify(key)} has the tone ${JSON.stringify(kind.tone)}, which is not of the core's palette`);
      else if (!(LOOKS as readonly string[]).includes(kind.look)) refused.push(`the kind ${JSON.stringify(key)} has the look ${JSON.stringify(kind.look)}, which the core does not draw`);
      else if (!(LEADS as readonly string[]).includes(kind.lead)) refused.push(`the kind ${JSON.stringify(key)} has the lead ${JSON.stringify(kind.lead)}, which the core does not draw`);
      else kinds[key] = { ...kind, term: kind.term.slice(0, TERM), def: kind.def.slice(0, DEF) };
    }
    kept.kinds = kinds;
  }
  for (const promise of ["small", "flag"] as const) {
    const sentence = history[promise];
    if (sentence !== undefined && sentence.length > PROMISE) {
      refused.push(`${promise} is longer than ${PROMISE} characters`);
      delete kept[promise];
    }
  }
  if (history.actions) {
    const declared = new Set(Object.keys(kept.kinds ?? {}));
    kept.actions = history.actions.filter((each) => {
      if (each.on !== "milestone") refused.push(`an action is offered on ${JSON.stringify(each.on)}; only on a milestone`);
      else if (!actions.has(each.action)) refused.push(`an action names ${JSON.stringify(each.action)}, which is no action of the plugin`);
      else if (!each.kinds.length || each.kinds.some((kind) => !declared.has(kind))) refused.push(`the action ${JSON.stringify(each.action)} names a kind the page did not declare`);
      else return true;
      return false;
    });
  }
  return { kept, refused };
}

/** What a page that gives no history is offered: one moment, no bars, no milestones, no comparison. */
export const NO_HISTORY: PageHistory = { compare: [] };
