import { checkEndpoints, lifetime } from "./shared/lifetime";
import type { DiagramSelection } from "./model/diagramSelection";
import type { LifecycleFiniteAutomatonPayload } from "./model/lifecycleFiniteAutomaton";
import type { DomainUseCaseDiagramPayload } from "./model/domainUseCaseDiagram";
import type { DomainQualnamesPayload, EntityKindsPayload, ErdDomainsBatchPayload } from "./model/erd";
import type { EventsExplorerPayload } from "./model/eventsExplorer";
import type { SidebarPayload } from "./model/sidebar";
import type { ChangedInside, CompareElementResult, CompareResult, ElementCardRead } from "./model/compare";
import type { MapChange, MapDetail, MapOverview } from "./model/map";
import type { ElementRef } from "./shared/focusStore";
import type { SavedView } from "./shared/diagramSurface";
import type { DiagramCounts } from "./lib/erdDiff";
import type { Side } from "./lib/half";

export type Revisions =
  | { mode: "one"; revision: string }
  | { mode: "diff"; before: string; after: string }
  | { mode: "split"; before: string; after: string; side: Side };

export type DiagramInput = Readonly<{
  version: 1;
  instance: string;
  region: string;
  source: string;
  scope: Readonly<DiagramSelection>;
  revisions: Readonly<Revisions>;
  generation: number;
}>;

type Single = { side: Side };
type Pair = Record<string, never>;
type MapSide = { side: Side | "union" };
type Reads = {
  sidebar: [Single, SidebarPayload];
  lifecycle: [Single & { id: string }, LifecycleFiniteAutomatonPayload];
  domains: [Single, DomainQualnamesPayload];
  entities: [Single & { domains: string[]; oneHop: boolean }, ErdDomainsBatchPayload];
  kinds: [Single, EntityKindsPayload];
  useCases: [Single & { domain: string | null }, DomainUseCaseDiagramPayload];
  events: [Single, EventsExplorerPayload];
  overview: [MapSide, MapOverview];
  area: [MapSide & { area: string; level: 2 | 3 }, MapDetail];
  changes: [Pair, MapChange[]];
  compare: [Pair, CompareResult];
  inside: [Pair, ChangedInside];
  differences: [{ kind: "node" | "edge"; id: string }, CompareElementResult];
  card: [{ id: string; side?: Side }, ElementCardRead | null];
};
export type Operation = keyof Reads;
export type RequestFor<K extends Operation> = Readonly<{ input: DiagramInput; kind: K; query: Readonly<Reads[K][0]> }>;
export type ResultFor<K extends Operation> = Reads[K][1];
export type DiagramReader = <K extends Operation>(request: RequestFor<K>, signal: AbortSignal, waiting?: () => void) => Promise<ResultFor<K>>;
export type Readers = { [K in Operation]: (query: Readonly<Reads[K][0]>, signal: AbortSignal, waiting?: () => void) => Promise<ResultFor<K>> };

export type Target = ElementRef & { occurrence?: string; port?: string; source?: string; target?: string };
export type Settings = Readonly<Record<string, unknown>>;
export type Command =
  | { kind: "frame"; view: SavedView }
  | { kind: "focus" | "selection"; target: Target | null }
  | { kind: "settings"; values: Settings };
export type Failure = {
  kind: "failure";
  category: "invalid" | "unsupported" | "denied" | "read" | "resource" | "drawing";
  operation: Operation | "render";
  retry: boolean;
};
export type Gesture =
  | { kind: "state"; state: "loading" | "ready" | "empty" }
  | { kind: "selected" | "detail"; target: Target }
  | { kind: "cleared" }
  | { kind: "navigate"; scope: DiagramSelection }
  | { kind: "view"; view: SavedView }
  | { kind: "settings"; values: Settings }
  | { kind: "counts"; counts: DiagramCounts | null }
  | { kind: "bounds"; width: number; height: number }
  | Failure;
export type Notice = Gesture & { input: DiagramInput };
export type DiagramHandle = {
  apply(command: Command): void;
  locate(target: Target): DOMRect | null;
  hitTest(x: number, y: number): Target | null;
  fit(): void;
  retry(): void;
  release(): void;
};

const allowed: Record<DiagramSelection["kind"], readonly Operation[]> = {
  interchange_graph: ["overview", "area", "changes"],
  erd: ["domains", "entities", "kinds"],
  lifecycle_fsm: [],
  use_case: ["domains", "useCases", "inside"],
  use_case_all: ["domains", "useCases", "inside"],
  events: ["events"],
  events_all: ["events"],
};
const shared: readonly Operation[] = ["compare", "differences", "sidebar", "lifecycle", "card"];
const paired: readonly Operation[] = ["compare", "inside", "differences", "changes"];

export function validate(input: DiagramInput): void {
  if (input.version !== 1) throw new Error("version");
  for (const key of ["instance", "region", "source"] as const) if (!input[key]?.trim()) throw new Error(key);
  if (!Number.isSafeInteger(input.generation) || input.generation < 0) throw new Error("generation");
  const { scope, revisions } = input;
  if (!scope || !Object.hasOwn(allowed, scope.kind) ||
      (scope.kind === "lifecycle_fsm" && (!scope.lifecycle_graph_node_id || !scope.host_entity_interchange_id)) ||
      ((scope.kind === "events" || scope.kind === "use_case") && !scope.domain_qualifier) ||
      (scope.kind === "erd" && scope.qualifier !== null && !scope.qualifier)) throw new Error("scope");
  if (!revisions || !["one", "diff", "split"].includes(revisions.mode) ||
      (revisions.mode === "one" ? !revisions.revision : !revisions.before || !revisions.after) ||
      (revisions.mode === "split" && !["a", "b"].includes(revisions.side))) throw new Error("revisions");
}

/** Every mount owns an abort signal, including a synchronous read of an already cached value. */
export function createRegion(
  input: DiagramInput, reader: DiagramReader, onNotice?: (notice: Notice) => void, onCommand?: (command: Command) => void,
) {
  validate(input);
  const controller = lifetime();
  const { signal } = controller;
  const diffing = input.revisions.mode !== "one";
  const notify = (notice: Gesture) => {
    if (!signal.aborted) onNotice?.({ ...notice, input });
  };
  async function read<K extends Operation>(kind: K, query: Reads[K][0], waiting?: () => void): Promise<ResultFor<K>> {
    signal.throwIfAborted();
    if ((!shared.includes(kind) && !allowed[input.scope.kind].includes(kind)) ||
        (!diffing && (paired.includes(kind) || ("side" in query && query.side !== "b")))) {
      notify({ kind: "failure", category: "unsupported", operation: kind, retry: false });
      throw new Error("unsupported");
    }
    try {
      const request = { input, kind, query };
      const value = await controller.finish(waiting
        ? reader(request, signal, () => { if (!signal.aborted) waiting(); })
        : reader(request, signal));
      checkEndpoints(kind, value);
      return value;
    } catch (error) {
      signal.throwIfAborted();
      if (error instanceof Error && error.name === "AbortError") throw error;
      if (error instanceof Error && error.name === "NoSourceYetError") throw new DOMException("Waiting", "AbortError");
      const { status, category } = (error ?? {}) as { status?: number; category?: string };
      const denied = status === 401 || status === 403 || category === "denied";
      const failure: Failure = { kind: "failure", category: denied ? "denied" : category === "invalid" || category === "resource" ? category : "read", operation: kind, retry: !denied };
      notify(failure);
      if (denied) controller.release();
      throw new Error(failure.category);
    }
  }
  return {
    input, read, notify, signal, diffing,
    apply(command: Command) { if (!signal.aborted) onCommand?.(command); },
    release() { controller.release(); },
  };
}
export type Region = ReturnType<typeof createRegion>;
