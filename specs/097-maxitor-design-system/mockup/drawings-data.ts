import type { DiagramInput, DiagramReader, Operation, RequestFor, ResultFor } from "gnomon-graph-viewer";
import type { PanelWorkspace } from "gnomon-graph-viewer/panel";
import type { HistoryVersion } from "../../../packages/maxitor/maxitor-web/client/src/api/history";

type Point = "A" | "B";
type Reads = { [K in Operation]: Record<string, K extends "events" ? { events_explorer: ResultFor<K> } : ResultFor<K>> };
type Samples = { points: Record<Point, string>; reads: Record<string, Reads> };

// Only this fixed asset is read. The two revisions are the pins in tests/shared_diagrams/reference_source.py.
const commits = ["ed08652af9b75876c76ade18638f2253a3070126", "a438beaa427d452da370222c35a4da4901ad451b"];
let samples: Samples;

export async function loadSamples(signal: AbortSignal) {
  const url = new URL("../../../tests/shared_diagrams/resources/diagrams.json.gz", import.meta.url);
  const response = await fetch(url, { credentials: "omit", redirect: "error", signal });
  if (!response.ok || !response.body) throw new Error("Missing diagram samples");
  // Vite serves the archive with Content-Encoding. A plain static server may return the raw bytes.
  const decoded = response.headers.get("Content-Encoding")?.includes("gzip")
    ? response : new Response(response.body.pipeThrough(new DecompressionStream("gzip"), { signal }));
  const result: Samples = await decoded.json();
  signal.throwIfAborted();
  samples = result;
  return result;
}

export function versionsFor({ points }: Samples): HistoryVersion[] {
  return [
    { sha: commits[0], date: points.A, tags: [], nodes: 1504, edges: 2087, source: "A", message: "Record active extensions and enforce plugin requirements." },
    { sha: commits[1], date: points.B, tags: [], nodes: 1843, edges: 2514, source: "B", message: "Align event schemas, release checks and browser fixtures with the shipped plugins." },
  ];
}

function keyOf(query: RequestFor<Operation>["query"]) {
  if ("domains" in query) return Number(query.oneHop) + ":" + (query.domains.length === 1 ? query.domains[0] : "");
  if ("area" in query) return query.level + ":" + query.area;
  if ("kind" in query) return query.kind + ":" + query.id;
  if ("domain" in query) return query.domain ?? "";
  return "id" in query ? query.id : "";
}

// The standalone host and its sidebar use these same in-memory bindings in the preview iframe.
export { viewerWorkspace } from "../../../packages/maxitor/maxitor-web/client/src/api/viewerWorkspace";

export function viewerReader({ revisions }: DiagramInput, panel?: PanelWorkspace, failure?: string): DiagramReader {
  const point = (id: string): Point => id === samples.points.A || id === commits[0].slice(0, 12) ? "A" : "B";
  const pair = revisions.mode === "one" ? point(revisions.revision) : point(revisions.before) + point(revisions.after);
  let retry = failure === "retry";
  return async function read<K extends Operation>({ kind, query }: RequestFor<K>, signal: AbortSignal): Promise<ResultFor<K>> {
    signal.throwIfAborted();
    if (failure === "denied") throw Object.assign(new Error("Unavailable"), { status: 403 });
    if (retry) {
      retry = false;
      throw new Error("Sample unavailable");
    }
    const side = "side" in query ? query.side : kind === "card" && revisions.mode === "split" ? revisions.side : "b";
    const union = side === "union" || ["compare", "changes", "inside", "differences"].includes(kind);
    const rows = samples.reads[union ? pair : side === "a" ? pair[0] : pair.at(-1)!];
    const value = kind === "events" ? rows.events[""].events_explorer : rows[kind]?.[keyOf(query)];
    if (value === undefined) throw new Error("Missing sample for " + kind);
    panel?.anchors.remember(pair, kind, value as ResultFor<K>);
    return value as ResultFor<K>;
  };
}

// The sidebar's service field accepts the demo address only. It never submits a service URL or a key.
export const getAppInfo = async () => ({ version: "demo", build: "preview" });
export async function loadGraph(address: string) {
  if (address !== "https://demo.invalid") throw new Error("Use https://demo.invalid to open the sample graph.");
}
export async function openHistory(): Promise<never> {
  throw new Error("Use https://demo.invalid to open the sample graph.");
}
