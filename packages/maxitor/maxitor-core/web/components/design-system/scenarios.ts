// A public example has a fixed fixture and a closed set of starting states.
// Review decisions, source addresses supplied by visitors and live tenants are never inputs.
import type { Entry } from "./catalog";
import drawings from "./catalog/diagrams.json" with { type: "json" };

export type ExampleProps = { entry: string; state: string };
export type Renderer = "foundation" | "frame" | "page" | "diagram";
type Binding = { exampleId: string; renderer: Renderer; variants: string[] };
export function bindingFor(entry: Entry): Binding {
  const renderer = entry.group === "foundations" ? "foundation"
    : entry.id.startsWith("core.") ? "frame"
    : entry.id.startsWith("diagram.") ? "diagram" : "page";
  return { exampleId: entry.exampleId, renderer, variants: entry.variants };
}

const labels = {
  filters: "Filters", empty: "Empty", compare: "Comparison", dialog: "Open", long: "Long content",
  readonly: "Read only", loading: "Loading", error: "Error", denied: "Access denied",
  scale: "Timeline", side: "Side by side", member: "Member", admin: "Administrator",
  many: "Many organizations", choose: "Chooser", new: "No organization", drawer: "Drawer",
  map: "Map", erd: "ERD", "use-cases": "Use cases", lifecycles: "Lifecycles", events: "Events",
  "viewer-map": "Standalone viewer", default: "Default",
};
type State = keyof typeof labels;
const panelStates = {
  filters: "filters choice-filter text-filter number-filter date-filter paint person domain status page overlays",
  empty: "filters choice-filter text-filter number-filter date-filter paint person domain status page overlays list card table stepper note-heading versions empty",
  dialog: "date date-range calendar dialog form-preview note-tools note-warning actions overlays",
  compare: "actions page overlays list card",
  long: "list card table stepper note-heading versions note-marking dialog choice-filter person layers filters",
  readonly: "empty note-tools note-heading actions card page",
  loading: "empty", error: "empty", denied: "empty",
};

export function statesFor(entry: Entry): string[] {
  if (entry.id === "core.avatar") return ["member", "admin", "many", "choose", "new"];
  if (entry.id === "core.tree-list") return ["default", "loading", "empty", "error", "scale", "side"];
  if (["core.chooser", "core.invitation-choice", "core.registration"].includes(entry.id)) return ["default"];
  if (entry.id === "core.drawer") return ["default", "drawer"];
  if (entry.id.startsWith("core.")) return ["default", "scale", "side"];
  if (entry.id.startsWith("diagram.")) {
    if (entry.id === "diagram.hidden-mark") return ["viewer-map", "map"];
    const choices = drawings.families.filter(f => f.entry === entry.id || f.controls.includes(entry.id)).map(f => f.id);
    if (!choices.length && entry.hosts?.includes("panel")) choices.push(...drawings.families.map(f => f.id));
    if (entry.hosts?.includes("viewer")) choices.push("viewer-map");
    return [...choices, "compare"];
  }
  return ["default", ...Object.entries(panelStates).filter(([, ids]) =>
    ids.split(" ").some(id => entry.id === "panel." + id)).map(([id]) => id)];
}

export function validState(entry: Entry, state: string): boolean {
  return statesFor(entry).includes(state);
}

const interactions: Partial<Record<State, [string, string]>> = {
  filters: ["Change a filter.", "Only matching items remain."],
  empty: ["Clear the filters.", "The sample items return."],
  compare: ["Choose a change.", "The comparison locates the change."],
  dialog: ["Dismiss the open surface.", "The underlying page remains available."],
  long: ["Scroll through the items.", "The end of the content remains reachable."],
  readonly: ["Inspect the available actions.", "Edits stay unavailable."],
  loading: ["Observe the pending request.", "The loading indicator stays visible."],
  error: ["Retry the sample request.", "The page recovers without a network request."],
  denied: ["Inspect the message.", "Protected content stays absent."],
  scale: ["Choose a bar or a milestone.", "The displayed moment follows the selection."],
  side: ["Compare both moments.", "Both sides are available, one at a time on a phone."],
  drawer: ["Choose a page.", "The drawer closes on the selected page."],
};
export function scenariosFor(entry: Entry) {
  return statesFor(entry).map(id => {
    const state = id as State;
    const [action, result] = interactions[state] ??
      (entry.id === "core.avatar" ? ["Open Design system.", "The catalog opens without an organization."]
        : [entry.purpose, entry.states.join(" · ")]);
    return {
      id, name: labels[state], start: labels[state] + " · " + entry.name, action, result,
      viewports: state === "drawer" ? ["phone"] : ["phone", "desktop"],
    };
  });
}
