// Shared by the public catalog, the example route and the proxy. This module has no browser dependencies.
import core from "./catalog/core.json" with { type: "json" };
import panel from "./catalog/panel.json" with { type: "json" };
import drawings from "./catalog/diagrams.json" with { type: "json" };

export const groups = {
  foundations: "Foundations", frame: "Frame", time: "Time",
  "page-controls": "Page controls", content: "Content", placement: "Placement",
};
export type Group = keyof typeof groups;
type Source = { path: string; symbols: string[] };
type Definition = {
  id: string; group: string; name: string; owner: string; sources: Source[];
  purpose: string; placement: string; states: string[]; consumers: string[];
  variants: string[]; usage?: string; hosts?: string[]; replaces?: string[];
};
export type Entry = Definition & {
  group: Group; anchor: string; exampleId: string; related: string[];
  usage: string; replaces: string[];
};
export const families = drawings.families;

const references = [...core.references, ...panel.references, ...drawings.references];
const definitions: Definition[] = [...core.entries, ...panel.entries, ...drawings.entries];

export const catalog: Entry[] = definitions.map(definition => {
  const { id, group } = definition;
  const slug = id.replace(/^(tokens|core|panel)\./, "");
  return {
    ...definition,
    group: group as Group,
    anchor: "#" + group + "/" + slug,
    exampleId: id,
    related: references.filter(r => r.from === id).map(r => r.to),
    usage: definition.usage ?? definition.placement,
    replaces: definition.replaces ?? [],
  };
});

const index = new Map(catalog.map(entry => [entry.id, entry]));
export function findEntry(id: string) { return index.get(id); }
export function isExampleId(raw: string) { return index.has(raw); }
export function lookup(fragment: string) {
  return catalog.find(entry => entry.anchor === fragment || "#" + entry.group === fragment);
}

const titles: Record<string, string> = {
  "tokens.palette": "Color palette", "tokens.phone": "Phone breakpoint", "core.avatar": "Account menu",
  "core.workspace": "Workspace", "core.chooser": "Organization chooser", "core.scale": "Time scale",
  "core.registration": "Register an organization", "panel.choice-filter": "Choice filter",
  "panel.number-filter": "Number filter", "panel.date-filter": "Date filter", "panel.text-filter": "Text filter",
  "diagram.map": "Map", "diagram.erd": "Entity relationships", "diagram.lifecycles": "Lifecycles",
  "diagram.events": "Events", "diagram.use-cases": "Use cases", "diagram.hidden-mark": "Hidden items",
};
export const label = (entry: Entry) => titles[entry.id] ?? entry.name;

export function matches(entry: Entry, query: string) {
  const needle = query.trim().toLowerCase();
  return [entry.id, entry.name, label(entry), ...entry.sources.flatMap(s => s.symbols)]
    .some(term => term.toLowerCase().includes(needle));
}

// Run in the inventory checks. No file reads or validation walk on visitor requests.
export function validateCatalog(entries: Entry[]) {
  const seen = new Map<string, Entry>(), owners = new Map<string, string>(), anchors = new Set<string>();
  for (const entry of entries) {
    const { id, group, anchor, sources, variants } = entry;
    if (seen.has(id) || anchors.has(anchor)) throw Error("Duplicate catalog ID or link " + id);
    if (!/^[a-z]+\.[a-z-]+$/.test(id) || !Object.hasOwn(groups, group) || !anchor.startsWith("#" + group + "/") ||
        entry.exampleId !== id || !entry.name || !entry.owner || !entry.purpose || !entry.placement ||
        !entry.usage || !entry.consumers.length || !entry.states.length) throw Error("Incomplete catalog entry " + id);
    if (!sources.length || sources.some(source => !source.path || !source.symbols.length)) throw Error("Missing source for " + id);
    if (!variants.length || variants.some(v => !v.trim()) || new Set(variants).size !== variants.length) throw Error("Invalid variant for " + id);
    // A module may host several controls. Their precise source and symbol sets distinguish them.
    const key = JSON.stringify(sources.map(s => [s.path, [...s.symbols].sort()]).sort());
    if (owners.has(key)) throw Error("Multiple primary owners for " + owners.get(key) + " and " + id);
    owners.set(key, id);
    seen.set(id, entry);
    anchors.add(anchor);
  }
  const done = new Set<string>(), active = new Set<string>();
  function visit(id: string) {
    if (done.has(id)) return;
    if (active.has(id)) throw Error("Catalog reference cycle at " + id);
    const entry = seen.get(id);
    if (!entry) throw Error("Unknown catalog reference " + id);
    active.add(id);
    [...entry.related, ...entry.replaces].forEach(visit);
    active.delete(id);
    done.add(id);
  }
  for (const id of seen.keys()) visit(id);
  for (const {from, to} of references) { visit(from); visit(to); }
  for (const family of families) {
    [family.entry, ...family.controls, ...family.viewer ?? []].forEach(visit);
    for (const id of family.viewer ?? []) {
      if (!seen.get(id)?.hosts?.includes("viewer")) throw Error("Missing viewer variant " + id);
    }
  }
  for (const [host, ids] of Object.entries(drawings.shared)) {
    for (const id of ids) {
      visit(id);
      for (const key of host === "both" ? ["viewer", "panel"] : [host]) {
        if (!seen.get(id)?.hosts?.includes(key)) throw Error("Missing " + key + " variant " + id);
      }
    }
  }
}
