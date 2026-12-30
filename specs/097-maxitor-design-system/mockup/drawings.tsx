import { lazy, memo, Suspense, useEffect, useId, useMemo, useState } from "react";
import { PanelPage, useMoment, usePanelQuery, type Layers } from "@maxitor/panel";
import { Diagram, type DiagramInput, type DiagramSelection } from "gnomon-graph-viewer";
import {
  createPanelWorkspace, DiagramPanel, diagramLayers, revisionsFor, useDiagramControls, useDiagramPage,
} from "gnomon-graph-viewer/panel";
import { DiagramShell } from "gnomon-graph-viewer/source/shared/DiagramShell/index.ts";
import { AppProviders } from "../../../packages/maxitor/maxitor-web/client/src/app/providers/AppProviders";
import { loadSamples, viewerReader } from "./drawings-data";
import { entries, families } from "../../../packages/maxitor/maxitor-core/web/components/design-system/catalog/diagrams.json";

const Viewer = lazy(() => import("./drawings-viewer"));
const organization = "maxitor.core.domains.OrganizationDomain";
const scopes: Record<string, DiagramSelection> = {
  map: { kind: "interchange_graph" },
  erd: { kind: "erd", qualifier: organization },
  "use-cases": { kind: "use_case", domain_qualifier: organization },
  events: { kind: "events_all" },
};
const entities = ["Invitation", "User"].map(label => {
  const host = "maxitor.core.entities." + label + "CoreEntity";
  return {
    value: label.toLowerCase(), label,
    scope: { kind: "lifecycle_fsm" as const, host_entity_interchange_id: host, lifecycle_graph_node_id: host + ":lifecycle:status" },
  };
});

type Entry = { id: string; name: string; group: string };
type Preview = { entry: Entry; state: string };

function PanelDrawing({ entry, state, scope, layers, open }: Preview & {
  scope: DiagramSelection; layers?: Layers; open: (next: DiagramSelection) => void;
}) {
  const [workspace] = useState(() => {
    const owner = createPanelWorkspace(scope.kind.replaceAll("_", "-"));
    // Map legend updates are deferred. Keep the current slot while its rows still describe the previous selection.
    if (scope.kind === "interchange_graph" && owner.FilterSlot) {
      owner.FilterSlot = memo(owner.FilterSlot, (before, after) =>
        before.paint?.source === after.paint?.source && before.list.length === after.list.length &&
        before.list.every(({ id, rows }, index) => {
          const next = after.list[index];
          return id === next.id && rows.length === next.rows.length && rows.every(({ key, on, absent }, i) =>
            key === next.rows[i].key && on === next.rows[i].on && absent === next.rows[i].absent);
        }));
    }
    return owner;
  });
  const instance = useId();
  const { at, against, side } = useMoment();
  const input = useMemo<DiagramInput>(() => ({
    version: 1, instance, region: "main", source: "sample", generation: 0, scope,
    revisions: revisionsFor({ at, against, side, milestone: null }),
  }), [instance, scope, at, against, side]);
  const read = useMemo(() => viewerReader(input, workspace, state), [input, workspace, state]);
  const controls = useDiagramControls(workspace, scope, input.revisions);
  const stepper = useDiagramPage(workspace, input.revisions);
  return (
    <PanelPage title={entry.name} {...controls} layers={layers} stepper={stepper} readCard={workspace.anchors.readCard}>
      <div style={{ position: "relative", height: "100dvh" }}>
        <DiagramPanel input={input} read={read} workspace={workspace} onOpen={open} onOpenErd={() => open({ kind: "erd", qualifier: null })} />
      </div>
    </PanelPage>
  );
}

function Drawing({ entry, state }: Preview) {
  const query = usePanelQuery();
  const [opened, open] = useState<DiagramSelection | null>(null);
  const preferred = families.find(family => family.entry === entry.id || family.controls.includes(entry.id))?.id;
  const family = state === "compare" || state === "viewer-map" ? preferred ?? "map" : state;
  const picker = !opened && family === "lifecycles" ? diagramLayers(entities, query.diagram) : null;
  const scope = opened ?? picker?.choice.scope ?? scopes[family] ?? scopes.map;
  const instance = useId();
  if (state.startsWith("viewer-")) {
    const input: DiagramInput = {
      version: 1, instance, region: "main", source: "sample", generation: 0, scope,
      revisions: { mode: "one", revision: "now" },
    };
    return (
      <AppProviders>
        <Diagram input={input} read={viewerReader(input)} onOpen={open} onOpenErd={() => open({ kind: "erd", qualifier: null })}
          settings={entry.id === "diagram.hidden-mark" && scope.kind === "interchange_graph" ? { paint: "kinds", disabled_node_types: ["Action"] } : {}} />
      </AppProviders>
    );
  }
  return <PanelDrawing key={JSON.stringify(scope)} entry={entry} state={state} scope={scope} layers={picker?.layers} open={open} />;
}

export function DrawingPreview({ entry, state }: Preview) {
  const [samples, setSamples] = useState<Awaited<ReturnType<typeof loadSamples>> | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    loadSamples(controller.signal).then(setSamples, () => {
      if (!controller.signal.aborted) setError("Could not load the sample diagrams.");
    });
    return () => controller.abort();
  }, []);
  const loading = <DiagramShell loading={!error} error={error}>{null}</DiagramShell>;
  const viewer = entries.some(item => item.id === entry.id && item.owner === "maxitor-client");
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100dvh" }}>
      {!samples ? loading : viewer ? (
        <Suspense fallback={loading}>
          <AppProviders><Viewer entry={entry.id} samples={samples} state={state} /></AppProviders>
        </Suspense>
      ) : <Drawing key={entry.id + "/" + state} entry={entry} state={state} />}
    </div>
  );
}
