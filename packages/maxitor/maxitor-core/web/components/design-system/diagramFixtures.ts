import type { DiagramInput, DiagramReader, DiagramSelection, Operation, RequestFor, ResultFor } from "gnomon-graph-viewer";
import type { PanelWorkspace } from "gnomon-graph-viewer/panel";

const organization = "maxitor.core.domains.OrganizationDomain";
export const lifecycleChoices = ["Invitation", "User"].map(label => {
  const host = "maxitor.core.entities." + label + "CoreEntity";
  return {
    value: label.toLowerCase(), label,
    scope: { kind: "lifecycle_fsm" as const, host_entity_interchange_id: host, lifecycle_graph_node_id: host + ":lifecycle:status" },
  };
});
export const diagramScopes = {
  map: { kind: "interchange_graph" },
  erd: { kind: "erd", qualifier: organization },
  "use-cases": { kind: "use_case", domain_qualifier: organization },
  lifecycles: lifecycleChoices[0].scope,
  events: { kind: "events_all" },
} satisfies Record<string, DiagramSelection>;

type Point = "A" | "B";
type Pair = "AB" | "BA";
type Reads = { [K in Operation]: Record<string, ResultFor<K>> };
type Samples = { points: Record<Point, string>; reads: Record<Point | Pair, Reads> };

// These are fixed build resources. No part of a URL, query or graph identifier enters a module path.
const parts = {
  diagrams: () => import("./diagramSamples/diagrams.json", { with: { type: "json" } }),
  map: () => import("./diagramSamples/map.json", { with: { type: "json" } }),
  areas: () => import("./diagramSamples/areas.json", { with: { type: "json" } }),
  cards: () => import("./diagramSamples/cards.json", { with: { type: "json" } }),
};
async function unpack(part: keyof typeof parts): Promise<Samples> {
  const { data } = (await parts[part]()).default;
  const bytes = Uint8Array.from(atob(data), c => c.charCodeAt(0));
  return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
}
export const loadDiagramData = () => unpack("diagrams");

function invalid(): never {
  throw new Error("Unsupported diagram sample");
}
function point(value: string): Point {
  if (value === "A" || value === "2026-12-15T12:33:38.000000Z") return "A";
  if (value === "B" || value === "now" || value === "2026-12-17T10:28:04.000000Z") return "B";
  return invalid();
}

const own: Record<DiagramSelection["kind"], Operation[]> = {
  interchange_graph: ["overview", "area", "changes"], erd: ["domains", "entities", "kinds"],
  use_case: ["domains", "useCases", "inside"], use_case_all: ["domains", "useCases", "inside"],
  events: ["events"], events_all: ["events"], lifecycle_fsm: [],
};
const common: Operation[] = ["sidebar", "compare", "card", "differences", "lifecycle"];
function revision(input: DiagramInput, kind: Operation): Point | Pair {
  const { source, scope, revisions } = input;
  if (source !== "sample" || input.version !== 1 || !input.region || !input.instance ||
      !Number.isSafeInteger(input.generation) || input.generation < 0 ||
      !Object.hasOwn(own, scope.kind) || (!common.includes(kind) && !own[scope.kind].includes(kind))) invalid();
  if (revisions.mode === "one") return point(revisions.revision);
  if (revisions.mode !== "diff" && (revisions.mode !== "split" || !["a", "b"].includes(revisions.side))) invalid();
  const pair = point(revisions.before) + point(revisions.after);
  return pair === "AB" || pair === "BA" ? pair : invalid();
}

function lookup<K extends Operation>(kind: K, query: RequestFor<Operation>["query"], samples: Samples, source: Point | Pair, input: DiagramInput): ResultFor<K> {
  const check = (...keys: string[]) => {
    if (keys.length !== Object.keys(query).length || keys.some(k => !Object.hasOwn(query, k))) invalid();
  };
  const pair = ["changes", "compare", "inside", "differences"].includes(kind);
  let side: string = input.revisions.mode === "split" && kind === "card" ? input.revisions.side : "b";
  if ("side" in query) side = query.side ?? invalid();
  if (side !== "a" && side !== "b" && !(side === "union" && (kind === "overview" || kind === "area"))) invalid();
  if ((pair || side !== "b") && source.length === 1) invalid();
  const chosen = pair || side === "union" ? source : side === "a" ? source[0] : source.at(-1)!;
  const reads = samples.reads[chosen as Point | Pair];
  let key = "";
  if (kind === "entities") {
    check("side", "domains", "oneHop");
    if (!("domains" in query) || typeof query.oneHop !== "boolean" || !Array.isArray(query.domains)) invalid();
    const known = reads.domains[""].list_domains.map(domain => domain.qualname);
    if ((query.domains.length !== 1 && query.domains.length !== known.length) ||
        new Set(query.domains).size !== query.domains.length || query.domains.some(domain => !known.includes(domain))) invalid();
    key = Number(query.oneHop) + ":" + (query.domains.length === 1 ? query.domains[0] : "");
  } else if (kind === "area" && "area" in query) {
    check("side", "area", "level");
    if (![2, 3].includes(query.level) || typeof query.area !== "string") invalid();
    key = query.level + ":" + query.area;
  } else if (kind === "differences" && "kind" in query) {
    check("kind", "id");
    if (!["node", "edge"].includes(query.kind) || typeof query.id !== "string") invalid();
    key = query.kind + ":" + query.id;
  } else if (kind === "useCases") {
    check("side", "domain");
    if (!("domain" in query) || (query.domain !== null && (typeof query.domain !== "string" || !query.domain))) invalid();
    key = query.domain ?? "";
  } else if ((kind === "lifecycle" || kind === "card") && "id" in query) {
    if (kind === "card" && !("side" in query)) check("id");
    else check("id", "side");
    if (typeof query.id !== "string" || !query.id) invalid();
    key = query.id;
  } else if (pair) check();
  else check("side");
  const values = reads[kind];
  if (!values || !Object.hasOwn(values, key)) invalid();
  return values[key];
}

/** Each region owns its cache and failure sequence. The renderer cancels its own outstanding reads. */
export function createDiagramReader({ failure, remember }: {
  failure?: "retry" | "denied";
  remember?: PanelWorkspace["anchors"]["remember"];
} = {}): DiagramReader {
  const loaded: Partial<Record<keyof typeof parts, Promise<Samples>>> = {};
  let retry = failure === "retry";
  return async function read<K extends Operation>({ input, kind, query }: RequestFor<K>, signal: AbortSignal): Promise<ResultFor<K>> {
    signal.throwIfAborted();
    const source = revision(input, kind);
    if (failure === "denied") throw Object.assign(new Error("Unavailable"), { status: 403 });
    if (retry) {
      retry = false;
      throw new Error("Try this example again");
    }
    const part = kind === "area" ? "areas" : kind === "overview" || kind === "changes" ? "map" :
      kind === "card" || kind === "differences" ? "cards" : "diagrams";
    const data = await (loaded[part] ??= unpack(part));
    signal.throwIfAborted();
    const value = lookup(kind, query, data, source, input);
    remember?.(source, kind, value);
    return value;
  };
}
