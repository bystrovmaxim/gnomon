import { Diagram, type DiagramInput, type DiagramReader, type DiagramSelection, type Revisions } from "gnomon-graph-viewer";

const invitation = "maxitor.core.entities.InvitationCoreEntity";

export const scopes = {
  map: { kind: "interchange_graph" },
  erd: { kind: "erd", qualifier: null },
  actions: { kind: "use_case_all" },
  events: { kind: "events_all" },
  invitation: {
    kind: "lifecycle_fsm",
    host_entity_interchange_id: invitation,
    lifecycle_graph_node_id: invitation + ":lifecycle:status",
  },
} as const satisfies Record<string, DiagramSelection>;

export function inputFor(
  family: keyof typeof scopes, source: string, revisions: Revisions, region = "main",
): DiagramInput {
  return { version: 1, instance: "guide", source, region, scope: scopes[family], revisions, generation: 0 };
}

/** A viewer region. The host has already chosen a permitted source and revision. */
export function Family({ input, read }: { input: DiagramInput; read: DiagramReader }) {
  return <div style={{ position: "relative", height: 480 }}>
    <Diagram input={input} read={read} />
  </div>;
}
