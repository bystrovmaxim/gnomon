import type { DiagramInput } from "./vendor/gnomon-graph-viewer/src";
import views from "./views.json";

type Scope = DiagramInput["scope"];

// These pages and the installer's tree come from the same two checked revisions.
const pages = new Map<string, Scope>(Object.entries(views) as [string, Scope][]);
export const scopeAt = (path: string) => pages.get(path);

export function destination(scope: Scope) {
  for (const [path, page] of pages) {
    if (scope.kind === "erd" && page.kind === scope.kind && page.qualifier === scope.qualifier) return path;
    if (scope.kind === "lifecycle_fsm" && page.kind === scope.kind && page.lifecycle_graph_node_id === scope.lifecycle_graph_node_id) return path;
    if ((scope.kind === "use_case" || scope.kind === "events") && page.kind === scope.kind && page.domain_qualifier === scope.domain_qualifier) return path;
  }
}
