import type { DiagramInput, DiagramReader, Readers } from "gnomon-graph-viewer";
import { getActiveBase, getActiveSource, type GraphRead } from "./client";
import { compareChangedInside, compareElement, compareVersions } from "./compare";
import { fetchDomainUseCaseDiagram } from "./domainUseCaseDiagram";
import { fetchElementCard } from "./elementCard";
import { listDomains, listEntities, listEntityKinds } from "./erd";
import { fetchEventsExplorer } from "./eventsExplorer";
import { fetchLifecycleFiniteAutomaton } from "./lifecycleFiniteAutomaton";
import { mapArea, mapChanges, mapOverview } from "./map";
import { getSidebar } from "./sidebar";

/** Capture this mount's authority. A stale drawing must never read the next tab selection. */
export function viewerReader(input: DiagramInput): DiagramReader {
  const before = getActiveBase();
  const after = getActiveSource();
  const own = (side: "a" | "b" | "union"): GraphRead | undefined => {
    if (side === "union") return undefined;
    if (side === "a") {
      if (!before) throw new Error("No earlier revision");
      return before;
    }
    return undefined;
  };
  const mapSide = (side: "a" | "b" | "union") =>
    side === "b" && before && after ? { source: after, key: before.key } : own(side);
  const operations: Readers = {
    sidebar: ({ side }) => getSidebar(own(side)),
    lifecycle: ({ id, side }) => fetchLifecycleFiniteAutomaton(id, own(side)),
    domains: ({ side }) => listDomains(own(side)),
    entities: ({ domains, oneHop, side }) => listEntities(domains, oneHop, own(side)),
    kinds: ({ side }) => listEntityKinds(own(side)),
    useCases: ({ domain, side }) => fetchDomainUseCaseDiagram(domain, own(side)),
    events: ({ side }) => fetchEventsExplorer(own(side)),
    overview: ({ side }, signal, waiting) => mapOverview(() => { signal.throwIfAborted(); waiting?.(); }, mapSide(side)),
    area: ({ area, level, side }) => mapArea(area, level, mapSide(side)),
    changes: () => mapChanges(),
    compare: () => compareVersions(),
    inside: () => compareChangedInside(),
    differences: ({ kind, id }) => compareElement(kind, id),
    card: ({ id }) => fetchElementCard(id),
  };
  return (request, signal, waiting) => {
    signal.throwIfAborted();
    if (input !== request.input || getActiveBase() !== before || getActiveSource() !== after)
      throw new DOMException("Superseded", "AbortError");
    return operations[request.kind](request.query, signal, waiting);
  };
}
