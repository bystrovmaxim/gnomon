import type { DiagramReader, Operation, RequestFor, ResultFor } from "../../vendor/gnomon-graph-viewer/src";

import type { PanelWorkspace } from "../../vendor/gnomon-graph-viewer/src/panel/index";

export const api = (organization: string) => "/p/diagram___EXAMPLE__/api/" + encodeURIComponent(organization);

export function diagramReader(organization: string, workspace: PanelWorkspace): DiagramReader {
  return async function read<K extends Operation>({ kind, input, query }: RequestFor<K>, signal: AbortSignal): Promise<ResultFor<K>> {
    const revisions = input.revisions;
    const params = new URLSearchParams({ op: kind, family: input.scope.kind, mode: revisions.mode });
    const at = revisions.mode === "one" ? revisions.revision : revisions.after;
    if (at !== "now") params.set("at", at);
    if (revisions.mode !== "one" && revisions.before !== "now") params.set("against", revisions.before);
    const values = query as Record<string, unknown>;
    const side = values.side ?? (kind === "card" && revisions.mode === "split" ? revisions.side : "b");
    params.set("side", String(side));
    switch (kind) {
      case "card":
      case "lifecycle": params.set("key", String(values.id)); break;
      case "useCases": if (values.domain) params.set("key", String(values.domain)); break;
      case "area": params.set("key", [values.level, values.area].join(":")); break;
      case "differences": params.set("key", [values.kind, values.id].join(":")); break;
      case "entities": {
        const domains = values.domains as string[];
        params.set("key", (values.oneHop ? "1:" : "0:") + (domains.length === 1 ? domains[0] : ""));
        break;
      }
    }
    const route = kind === "card" || kind === "differences" ? "detail" : "diagram";
    const response = await fetch(api(organization) + "/" + route + "?" + params, {
      signal, cache: "no-store", credentials: "same-origin", redirect: "error",
    });
    if (!response.ok) throw Object.assign(new Error("Diagram read failed"), { status: response.status });
    const body = await response.json();
    signal.throwIfAborted();
    const value = (kind === "events" ? body.value.events_explorer : body.value) as ResultFor<K>;
    workspace.anchors.remember(body.revisions, kind, value);
    return value;
  };
}
