"use client";

import { useEffect, useId, useMemo, useState } from "react";
import { PanelPage, useMoment, usePanelQuery, type PageHistory } from "@maxitor/panel";
import { release, type DiagramInput } from "../../vendor/gnomon-graph-viewer/src";
import { createPanelWorkspace, diagramLayers, type DiagramChoice, useDiagramControls, revisionsFor, useDiagramPage } from "../../vendor/gnomon-graph-viewer/src/panel/index";
import { Drawing, TwoRegions } from "../../TwoRegions";
import { api } from "./reader";

const entity = "maxitor.core.entities.InvitationCoreEntity";
const scope = { kind: "lifecycle_fsm", lifecycle_graph_node_id: entity + ":lifecycle:status", host_entity_interchange_id: entity } as const;

const domain = "maxitor.core.domains.OrganizationDomain";
const choices: DiagramChoice[] = [
  { value: "status", label: "Lifecycle", scope },
  { value: "roles", label: "Use cases", scope: { kind: "use_case", domain_qualifier: domain } },
  { value: "events", label: "Events", scope: { kind: "events", domain_qualifier: domain } },
  { value: "domain", label: "ERD", scope: { kind: "erd", qualifier: domain } },
  { value: "map", label: "Map", scope: { kind: "interchange_graph" } },
];

// Report the native shell on the first commit, before loading any browser drawing.
export function DiagramPage({ organization }: { organization: string }) {
  const instance = useId();
  const { at, against, side } = useMoment();
  const revisions = useMemo(() => revisionsFor({ at, against, side, milestone: null }), [at, against, side]);
  const query = usePanelQuery();
  const two = query.regions === "two";
  const [focused, activate] = useState("main");
  const region = two ? focused : "main";
  const { choice, layers } = diagramLayers(choices, query.diagram);
  const main = useMemo(() => ({
    input: { version: 1, instance, region: "main", source: organization, scope: choice.scope, revisions, generation: 0 } satisfies DiagramInput,
    workspace: createPanelWorkspace(choice.value),
  }), [choice, instance, organization, revisions]);
  const second = useMemo(() => ({
    input: { ...main.input, region: "second" },
    workspace: createPanelWorkspace(choice.value + "-second"),
  }), [main, choice]);
  const { workspace } = region === "second" ? second : main;
  const controls = useDiagramControls(workspace, choice.scope, revisions);
  const stepper = useDiagramPage(workspace, revisions);
  const [pair, setPair] = useState<boolean | null>(null);
  useEffect(() => {
    const request = new AbortController();
    const range = new URLSearchParams({ from_at: "2000-01-01T00:00:00.000000Z", to_at: "2100-01-01T00:00:00.000000Z" });
    void fetch(api(organization) + "/history/list_diagram_milestones?" + range, {
      signal: request.signal, cache: "no-store", credentials: "same-origin", redirect: "error",
    }).then(async response => {
      const allowed = response.ok && (await response.json()).milestones.length === 2;
      if (!request.signal.aborted) setPair(allowed);
    }).catch(() => { if (!request.signal.aborted) setPair(false); });
    return () => request.abort();
  }, [organization]);
  const history = useMemo<PageHistory>(() => ({
    milestones: "list_diagram_milestones",
    compare: pair ? ["diff", "side_by_side"] : [],
    kinds: { snapshot: { tone: "blue", look: "filled", lead: "solid", term: "Revision", def: "One captured graph revision." } },
  }), [pair]);
  return <PanelPage readCard={workspace.anchors.readCard} {...controls} layers={layers} title="Diagrams __TITLE__" history={pair === null ? null : history} stepper={stepper}>
    <div data-renderer={release.version} data-sha256={release.sha256} style={{ position: "relative", height: "100dvh" }}>
      {two ? <TwoRegions main={main} second={second} region={region} activate={activate} />
        : <Drawing key={choice.value} {...main} active />}
    </div>
  </PanelPage>;
}
