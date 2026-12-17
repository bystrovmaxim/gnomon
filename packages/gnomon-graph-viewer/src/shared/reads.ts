import { createContext, useContext } from "react";
import type { Region } from "../contract";
import type { Side } from "../lib/half";
import type { Workspace } from "./workspace";

/** Keep the existing operation boundaries. Only the host resolves a revision to a real data source. */
export function drawingReads(region: Region, workspace: Workspace) {
  const { read, input, diffing } = region;
  const overviewSide = (side?: Side) => side ?? (diffing ? "union" : "b");
  return {
    region, diffing,
    base: diffing ? "a" as const : null,
    pairReads: workspace.pairReads,
    miniatures: new Map<string, Promise<string | null>>(),
    cacheKey: JSON.stringify([input.source, input.generation, input.scope, input.revisions.mode === "one"
      ? [input.revisions.revision] : [input.revisions.before, input.revisions.after]]),
    getSidebar: (side: Side = "b") => read("sidebar", { side }),
    fetchLifecycleFiniteAutomaton: (id: string, side: Side = "b") => read("lifecycle", { id, side }),
    fetchDomainUseCaseDiagram: (domain: string | null, side: Side = "b") => read("useCases", { domain, side }),
    fetchEventsExplorer: (side: Side = "b") => read("events", { side }),
    listDomains: (side: Side = "b") => read("domains", { side }),
    listEntities: (domains: string[], oneHop: boolean, side: Side = "b") => read("entities", { domains, oneHop, side }),
    listEntityKinds: () => read("kinds", { side: "b" }),
    compareVersions: () => read("compare", {}),
    compareChangedInside: () => read("inside", {}),
    compareElement: (kind: "node" | "edge", id: string) => read("differences", { kind, id }),
    fetchElementCard: (id: string) => read("card", { id }),
    mapChanges: () => read("changes", {}),
    mapOverview: (waiting: () => void, side?: Side) => read("overview", { side: overviewSide(side) }, waiting),
    mapArea: (area: string, level: 2 | 3, side?: Side) => read("area", { side: overviewSide(side), area, level }),
  };
}

export type DrawingReads = ReturnType<typeof drawingReads>;
export const ReadContext = createContext<DrawingReads | null>(null);
export function useReads() {
  const reads = useContext(ReadContext);
  if (!reads) throw new Error("Missing drawing reader");
  return reads;
}
