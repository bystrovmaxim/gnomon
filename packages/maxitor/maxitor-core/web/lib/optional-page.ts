/** Authority belongs to the shell's current page, including both sides of a comparison. */
export type PageState = "open" | "missing" | "retry";
export type PanelSource = {tab: string; view: number; tab_revision: number; source: string};
export type PageAuthority = {
  state: PageState;
  installations: (owner: string, path: string) => Record<string, string>;
  recheck: () => void;
  source: () => PanelSource | null;
};

export function transition(state: PageState, event: "ready" | "denied" | "removed" | "retry" | "incomplete"): PageState {
  if (event === "denied" || event === "removed" || state === "missing") return "missing";
  if (event === "incomplete") return state;
  return event === "ready" ? "open" : "retry";
}

export function matchesNotice(notice: {path: string; scope: Record<string, string>}, path: string, scope: Record<string, string>) {
  return notice.path === path && Object.keys(notice.scope).length === Object.keys(scope).length &&
    Object.entries(scope).every(([name, value]) => Object.hasOwn(notice.scope, name) && notice.scope[name] === value);
}

export function currentFrame(sender: unknown, mounted: unknown, origin: string, site: string, view: number, live: number) {
  return !!mounted && sender === mounted && origin === site && view === live;
}
