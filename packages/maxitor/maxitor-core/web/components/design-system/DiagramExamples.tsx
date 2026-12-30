"use client";

import { useId, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import { PanelPage, useMoment, usePanelQuery, type Layers } from "@maxitor/panel";
import { Diagram, type DiagramInput, type DiagramSelection } from "gnomon-graph-viewer";
import {
  createPanelWorkspace, createWorkspace, DiagramPanel, diagramLayers, revisionsFor, useDiagramControls, useDiagramPage,
} from "gnomon-graph-viewer/panel";
import { families, findEntry } from "./catalog";
import { createDiagramReader, diagramScopes, lifecycleChoices } from "./diagramFixtures";
import type { ExampleProps } from "./scenarios";

// The host dynamically imports this module only when a diagram example is selected.
const ViewerExamples = dynamic(() => import("./ViewerExamples"), { ssr: false });

type Drawing = {
  scope: DiagramSelection;
  open: (selection: DiagramSelection) => void;
  entry: string;
  state: string;
  layers?: Layers;
};

function PanelDrawing({ entry, state, scope, layers, open }: Drawing) {
  const [workspace] = useState(() => {
    const owner = createPanelWorkspace(scope.kind.replaceAll("_", "-"));
    owner.cardFields = { open: false };
    return owner;
  });
  const [read] = useState(() => createDiagramReader({ remember: workspace.anchors.remember }));
  const instance = useId();
  const { at, against, side } = useMoment();
  const input = useMemo<DiagramInput>(() => ({
    version: 1, instance, region: "main", source: "sample", generation: 0, scope,
    revisions: revisionsFor({ at, against: against ?? (state === "compare" ? "A" : null), side, milestone: null }),
  }), [instance, scope, state, at, against, side]);
  const controls = useDiagramControls(workspace, scope, input.revisions);
  const stepper = useDiagramPage(workspace, input.revisions);
  return (
    <PanelPage title={findEntry(entry)!.name} {...controls} layers={layers} stepper={stepper} readCard={workspace.anchors.readCard}>
      <div style={{ position: "relative", height: "100dvh" }}>
        <DiagramPanel input={input} read={read} workspace={workspace} onOpen={open}
          onOpenErd={() => open({ kind: "erd", qualifier: null })} />
      </div>
    </PanelPage>
  );
}

function ViewerDrawing({ entry, scope, open }: Drawing) {
  const instance = useId();
  const [read] = useState(() => createDiagramReader());
  const [workspace] = useState(() => {
    const owner = createWorkspace();
    owner.cardFields = { open: false };
    if (entry === "diagram.hidden-mark") owner.applySettings({ paint: "kinds", disabled_node_types: ["Action"] });
    return owner;
  });
  const input: DiagramInput = {
    version: 1, instance, region: "main", source: "sample", generation: 0, scope,
    revisions: { mode: "one", revision: "now" },
  };
  return <Diagram input={input} read={read} workspace={workspace} onOpen={open}
    onOpenErd={() => open({ kind: "erd", qualifier: null })} />;
}

export function DiagramExamples({ entry, state }: ExampleProps) {
  const query = usePanelQuery();
  const [opened, open] = useState<DiagramSelection | null>(null);
  const preferred = families.find(item => item.entry === entry || item.controls.includes(entry))?.id;
  const family = Object.hasOwn(diagramScopes, state) ? state : preferred ?? "map";
  const picker = !opened && family === "lifecycles" ? diagramLayers(lifecycleChoices, query.diagram) : null;
  const scope = opened ?? picker?.choice.scope ?? diagramScopes[family as keyof typeof diagramScopes];
  const Drawing = state === "viewer-map" ? ViewerDrawing : PanelDrawing;
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100dvh" }}>
      {findEntry(entry)?.owner === "maxitor-client"
        ? <ViewerExamples entry={entry} state={state} />
        : <Drawing key={JSON.stringify([scope, state])} {...{ entry, state, scope, open }} layers={picker?.layers} />}
    </div>
  );
}
