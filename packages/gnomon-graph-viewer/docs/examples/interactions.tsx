"use client";

import { useMemo, useState } from "react";
import { useMoment } from "@maxitor/panel";
import type { DiagramInput, DiagramReader, Notice, Target } from "gnomon-graph-viewer";
import { createPanelWorkspace, DiagramPanel, revisionsFor, type PanelWorkspace } from "gnomon-graph-viewer/panel";
import { inputFor } from "./families";

export function selectionAfter(current: Target | null, notice: Notice) {
  if (notice.kind === "selected") return notice.target;
  if (notice.kind === "cleared" || (notice.kind === "failure" && notice.category === "denied")) return null;
  return current;
}

type RegionProps = {
  input: DiagramInput;
  workspace: PanelWorkspace;
  read: DiagramReader;
  active: boolean;
  activate: () => void;
};

function Pane({ input, workspace, read, active, activate }: RegionProps) {
  const [selected, select] = useState<Target | null>(null);
  return <section aria-label={input.region} onPointerDownCapture={activate} onFocusCapture={activate}
    style={{ position: "relative", minWidth: 0, overflow: "hidden" }}>
    <DiagramPanel input={input} workspace={workspace} read={read} active={active}
      onNotice={notice => select(current => selectionAfter(current, notice))} />
    <output style={{ position: "absolute", right: 8, bottom: 8, pointerEvents: "none" }}>{selected?.id}</output>
  </section>;
}

/** Mount inside an existing Maxitor panel. Only the active region supplies the shared camera. */
export function TwoRegions({ source, reader }: {
  source: string;
  reader: (source: string, workspace: PanelWorkspace) => DiagramReader;
}) {
  const { at, against, side } = useMoment();
  const [active, activate] = useState("invitation");
  const panes = useMemo(() => {
    const revisions = revisionsFor({ at, against, side, milestone: null });
    return (["invitation", "erd"] as const).map(name => {
      const input = inputFor(name, source, revisions, name);
      const workspace = createPanelWorkspace(name);
      return { input, workspace, read: reader(source, workspace) };
    });
  }, [source, reader, at, against, side]);
  return <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", height: "100%" }}>
    {panes.map(pane => <Pane key={JSON.stringify(pane.input)} {...pane}
      active={pane.input.region === active} activate={() => activate(pane.input.region)} />)}
  </div>;
}
