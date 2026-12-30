// The catalog owns its entire address space. A page may change its filters, never the source of its data.
import type { MomentContext, PageMessage, Query } from "@maxitor/panel/protocol";
import type { PanelAddress } from "../../lib/address";
import { findEntry } from "./catalog.ts";
import { statesFor, validState } from "./scenarios.ts";

export const SAMPLE_BASE = "/design-system/examples";
export const SAMPLE_OWNER = "sample";

const before = "2026-04-01T10:00:00Z";
const after = "2026-05-01T10:00:00Z";
const diagramBefore = "2026-12-15T12:33:38.000000Z";
const fields = new Set([
  "sample", "mode", "from", "author", "written", "changed", "text", "minutes", "domain", "change", "layer", "view", "paint", "diagram",
  "interchange-graph-kinds", "interchange-graph-domains", "interchange-graph-changes",
  "erd-kinds", "erd-domains", "erd-changes", "erd-resources",
  "use-case-kinds", "use-case-domains", "use-case-changes",
  "events-all-domains", "events-all-coverage", "events-all-methods", "events-all-changes", "events-all-layout",
  "events-all-start", "events-all-actions", "events-all-events",
  "lifecycle-fsm-kinds", "lifecycle-fsm-changes", "lifecycle-fsm-layout",
]);

/** The host supplies the comparison. A filter may only carry it forward unmodified. */
export function sampleQuery(query: unknown): query is Query {
  if (!query || typeof query !== "object" || Array.isArray(query)) return false;
  if (!Object.entries(query).every(([key, value]) => fields.has(key) && typeof value === "string")) return false;
  const {mode, from} = query as Query;
  return mode === undefined && from === undefined || mode === "diff" && (from === before || from === diagramBefore);
}

export function sampleAddress(id: string, state: string): PanelAddress | null {
  const entry = findEntry(id);
  if (!entry || !validState(entry, state)) return null;
  const compare = state === "compare" || ["panel.stepper", "panel.diff", "panel.marks", "panel.status"].includes(id);
  const diagram = id.startsWith("diagram.");
  const query: Query = {sample:state};
  if (compare) {
    query.mode = "diff";
    query.from = diagram ? diagramBefore : before;
  }
  return {code:SAMPLE_OWNER, owner:SAMPLE_OWNER, path:"/" + id, query, at:compare && !diagram ? after : null};
}

export function sampleContext(address: PanelAddress): MomentContext {
  return {at:address.at, against:address.query.from ?? null, side:null, milestone:null};
}

/** Apply a message decoded by the real panel protocol to this region only. */
export function sampleNavigation(current: PanelAddress, message: PageMessage): PanelAddress | null {
  if (current.code !== SAMPLE_OWNER || current.owner !== SAMPLE_OWNER || !sampleQuery(current.query)) return null;
  const entry = findEntry(current.path.slice(1));
  if (!entry || current.path !== "/" + entry.id || !validState(entry, current.query.sample)) return null;
  switch (message.type) {
    case "panel.navigate": {
      const {query} = message;
      if (message.path !== current.path || !sampleQuery(query) || query.sample !== current.query.sample ||
        query.mode !== current.query.mode || query.from !== current.query.from) return null;
      return {...current, query:{...query}};
    }
    case "panel.open": {
      if (message.owner !== SAMPLE_OWNER || !sampleQuery(message.query) || "mode" in message.query) return null;
      const target = findEntry(message.path.slice(1));
      if (!target || message.path !== "/" + target.id) return null;
      const opened = sampleAddress(target.id, message.query.sample ?? statesFor(target)[0]);
      return opened && {...opened, query:{...opened.query, ...message.query}};
    }
    case "panel.now": {
      const {mode, from, ...query} = current.query;
      return {...current, at:null, query};
    }
    default:
      return null;
  }
}
