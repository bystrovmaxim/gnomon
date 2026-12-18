import type { DiagramInput, Operation, ResultFor, Target } from "../contract";
import { domainUseCaseDotNodeId } from "../lib/buildDomainUseCaseDotSource";
import type { DiagramSurface } from "../shared/diagramSurface";
import type { CompareResult, DiffStatus } from "../model/compare";

type Kind = "node" | "edge";
type Ref = { id: string; kind: Kind; title: string; status?: DiffStatus };
type Origin = "before" | "after" | "both" | "own";
const svgNS = "http://www.w3.org/2000/svg";

async function digest(values: string[]) {
  const raw = new TextEncoder().encode(JSON.stringify(values));
  const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256", raw));
  return Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
}

export async function anchorKey(family: string, region: string, revisions: string, kind: Kind, id: string, origin: Origin) {
  const [scope, target] = await Promise.all([digest([family, region]), digest([revisions, kind, id, origin])]);
  return "d:" + scope.slice(0, 16) + ":" + target.slice(0, 48);
}

export function originFor(input: DiagramInput, status?: DiffStatus): Origin {
  const revisions = input.revisions;
  if (revisions.mode === "one") return "own";
  if (revisions.mode === "split") return revisions.side === "a" ? "before" : "after";
  return status === "removed" ? "before" : status === "added" ? "after" : "both";
}

/** Raw graph IDs stay in the mounted reader. Room messages carry only opaque occurrences. */
export function createAnchors() {
  const aliases = new Map<string, Ref>();
  const cards = new Map<string, { title: string; element: Element; inline: boolean }>();
  let pair = "";
  let comparison: CompareResult | undefined;
  function remember<K extends Operation>(revisions: string, kind: K, result: ResultFor<K>) {
    pair = revisions;
    if (kind === "compare") comparison = result as CompareResult;
    if (kind === "lifecycle") {
      const data = result as ResultFor<"lifecycle">;
      for (const state of data.states) aliases.set(state.key, { id: state.id, kind: "node", title: state.display_name });
      for (const transition of data.transitions) {
        const name = transition.source + "->" + transition.target;
        aliases.set(name, { id: transition.id, kind: "edge", title: name });
      }
    } else if (kind === "useCases") {
      const data = result as ResultFor<"useCases">;
      const names = new Map<string, string>();
      for (const [prefix, group] of [["a", data.actions], ["r", data.roles]] as const) {
        for (const item of group) {
          const name = domainUseCaseDotNodeId(prefix, item.id);
          aliases.set(name, { id: item.id, title: item.label, kind: "node" });
          names.set(item.id, name);
        }
      }
      for (const edge of data.edges) {
        const a = names.get(edge.source_id), b = names.get(edge.target_id);
        const ref = { id: edge.id, kind: "edge" as const, title: edge.edge_kind };
        aliases.set(a + "->" + b, ref);
        aliases.set(b + "->" + a, ref);
      }
    } else if (kind === "entities") {
      const data = result as ResultFor<"entities">;
      for (const domain of data.domain_slices) for (const table of domain.list_entities.entities) {
        aliases.set(String(table.id), { id: String(table.id), kind: "node", title: String(table.label) });
      }
      for (const row of data.relations ?? []) if (row.source_field) {
        const id = row.source + "|entity_relation|" + row.source_field;
        aliases.set(id, { id, kind: "edge", title: String(row.label ?? row.source_field) });
      }
    } else if (kind === "area") {
      const data = result as ResultFor<"area">;
      for (const node of data.nodes) aliases.set(node.id, { id: node.id, kind: "node", title: node.label, status: node.diff });
      for (const edge of [...data.edges, ...data.across]) aliases.set(edge.id, { id: edge.id, kind: "edge", title: edge.type, status: edge.diff });
    } else if (kind === "events") {
      const data = result as ResultFor<"events">;
      for (const group of [data.events, data.actions, data.domains]) for (const item of group) {
        aliases.set(item.id, { id: item.id, kind: "node", title: item.label });
      }
    }
  }
  const readCard = (key: string) => {
    const record = cards.get(key);
    if (!record?.element.isConnected || !record.element.getClientRects().length) return null;
    return record.inline ? { title: record.title, inline: true } : { title: record.title };
  };
  function bind(input: DiagramInput, surface: DiagramSurface) {
    const root = surface.element;
    let live = true;
    const inline = ["interchange_graph", "erd", "events", "events_all"].includes(input.scope.kind);
    const pending = new WeakSet<Element>();
    const add = async (node: Element, ref?: Ref) => {
      if (pending.has(node) || node.hasAttribute("data-room-anchor")) return;
      node.setAttribute("data-follow-private", "");
      if (!ref || !pair) return;
      pending.add(node);
      const status = ref.status ?? comparison?.[ref.kind === "edge" ? "edges" : "nodes"]?.[ref.id];
      const key = await anchorKey(input.scope.kind, input.region, pair, ref.kind, ref.id, originFor(input, status));
      if (!live || !root.contains(node)) return;
      const previous = cards.get(key);
      if (previous?.element.isConnected && previous.element !== node) return;
      cards.set(key, { element: node, title: ref.title, inline });
      node.setAttribute("data-room-anchor", key);
      node.removeAttribute("data-follow-private");
    };
    const hydrate = () => {
      for (const [key, card] of cards) if (!root.contains(card.element)) cards.delete(key);
      for (const element of root.querySelectorAll("g.node, g.edge, [data-erd-field], [data-box], [data-link]")) {
        const field = element.getAttribute("data-erd-field");
        if (field) {
          void add(element, { id: field, kind: "node", title: field.slice(field.lastIndexOf(":") + 1) });
          continue;
        }
        const name = element.getAttribute("data-erd-edge") ?? element.getAttribute("data-box")?.replace(/^(event|domain|action):/, "")
          ?? element.querySelector(":scope > title")?.textContent?.trim() ?? "";
        void add(element, aliases.get(name));
      }
    };
    const observer = new MutationObserver(hydrate);
    if (!surface.projectVisible) {
      hydrate();
      observer.observe(root, { childList: true, subtree: true });
    }
    // A sparse hit layer, not a second graph. Remove occurrences as soon as a
    // progressive area leaves the viewport. Keep node identity across camera moves.
    const overlay = document.createElementNS(svgNS, "svg");
    const visible = new Map<string, SVGElement>();
    if (surface.projectVisible) {
      overlay.style.cssText = "position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:4";
      overlay.setAttribute("role", "presentation");
      root.append(overlay);
    }
    const stop = surface.projectVisible?.(targets => {
      const keep = new Set<string>();
      for (const { target, bounds, start, end, bundle } of targets) {
        keep.add(target.id);
        let node = visible.get(target.id);
        if (!node) {
          node = document.createElementNS(svgNS, start ? "line" : "circle");
          node.setAttribute("data-map-" + target.kind, target.id);
          node.style.cssText = start ? "pointer-events:stroke;stroke:transparent;stroke-width:6" : "pointer-events:fill;fill:transparent";
          if (start) overlay.prepend(node); else overlay.append(node);
          visible.set(target.id, node);
          if (!bundle) void add(node, aliases.get(target.id));
        }
        const values = start && end ? { x1: start.x, x2: end.x, y1: start.y, y2: end.y }
          : { cx: bounds.x + bounds.width / 2, cy: bounds.y + bounds.height / 2, r: bounds.width / 2 };
        for (const [name, value] of Object.entries(values)) node.setAttribute(name, String(value));
      }
      for (const [id, node] of visible) if (!keep.has(id)) {
        cards.delete(node.getAttribute("data-room-anchor") ?? "");
        node.remove(); visible.delete(id);
      }
    });
    return () => {
      live = false;
      stop?.();
      overlay.remove();
      observer.disconnect();
      for (const { element } of cards.values()) element.removeAttribute("data-room-anchor");
      cards.clear();
    };
  }
  function select(root: Element, target: Target | null) {
    for (const element of root.querySelectorAll("[data-selected]")) element.removeAttribute("data-selected");
    if (!target) return;
    for (const element of root.querySelectorAll("g.node, g.edge, [data-erd-field], [data-box], [data-map-node], [data-map-edge]")) {
      if ([element.id, element.id.replace(/^a_/, ""), element.getAttribute("data-box"), element.getAttribute("data-map-node"),
        element.getAttribute("data-map-edge"), element.querySelector(":scope > title")?.textContent].includes(target.id)) {
        element.setAttribute("data-selected", "");
        break;
      }
    }
  }
  return { remember, readCard, bind, select, clear() { cards.clear(); aliases.clear(); comparison = undefined; pair = ""; } };
}
