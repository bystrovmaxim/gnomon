"use client";

import { useLayoutEffect, useMemo, useState } from "react";
import { ChangeStepper, MaxitorCanvas, useCounts, usePersonalCards, useTabReadOnly, type MomentContext } from "@maxitor/panel";
import { Diagram, type DiagramProps } from "../shared/Diagram";
import { HalfProvider } from "../lib/half";
import type { DiagramSurface } from "../shared/diagramSurface";
import { createWorkspace, type Workspace } from "../shared/workspace";
import type { Revisions } from "../contract";
import { panelControls, type PanelWorkspace } from "./tools";
import { projectionFor } from "./camera";

const field = { x: 0, y: 0, width: 1, height: 1 };

export function revisionsFor({ at, against, side }: MomentContext): Revisions {
  const here = at ?? "now";
  const other = against ?? "now";
  if (side) return { mode: "split", side, before: side === "a" ? here : other, after: side === "b" ? here : other };
  return against === null ? { mode: "one", revision: here } : { mode: "diff", before: other, after: here };
}

/** Bind the active drawing to the page's existing counts and Shift+arrow handler. */
export function useDiagramPage(workspace: Workspace, revisions: Revisions) {
  const counts = workspace.useDiffCounts();
  const steps = workspace.useChangeStepping();
  const designated = revisions.mode === "diff" || (revisions.mode === "split" && revisions.side === "b");
  useCounts(designated ? counts : null);
  return designated && steps?.entries.length
    ? <ChangeStepper entries={steps.entries} position={steps.position} onGo={steps.go} />
    : undefined;
}

export function createPanelWorkspace(prefix = "diagram") {
  const page = createWorkspace(undefined, values => binding.writeSettings?.(values));
  const binding = panelControls(page, prefix);
  page.panel = true;
  return binding;
}

export function DiagramPanel({ active = true, ...props }: Omit<DiagramProps, "workspace"> & { active?: boolean; workspace?: PanelWorkspace }) {
  const [local] = useState(createPanelWorkspace);
  const workspace = props.workspace ?? local;
  const [surface, bind] = useState<DiagramSurface | null>(null);
  const projection = useMemo(() => projectionFor(workspace, surface, active), [workspace, surface, active]);
  const { revisions } = props.input;
  const side = revisions.mode === "split" ? revisions.side : null;
  const half = useMemo(() => side ? { side, name: side.toUpperCase() } : null, [side]);
  const readOnly = useTabReadOnly();
  const cards = usePersonalCards();
  const enabled = cards?.enabled ?? true;
  useLayoutEffect(() => {
    workspace.changePersonalCards = cards?.setEnabled ?? null;
    return () => { workspace.changePersonalCards = null; };
  }, [workspace, cards]);
  useLayoutEffect(() => {
    workspace.setHoverCardsOn(enabled && !readOnly);
  }, [workspace, enabled, readOnly]);
  useLayoutEffect(() => {
    workspace.setFollowTarget(readOnly ? "panel" : null);
  }, [readOnly, workspace]);
  useLayoutEffect(() => {
    if (!surface) return;
    return workspace.anchors.bind(props.input, surface);
  }, [workspace, props.input, surface]);
  const drawing = <Diagram {...props} workspace={workspace} camera={bind} onNotice={notice => {
    if (notice.kind === "failure" && notice.category === "denied") {
      workspace.clearFocus();
      workspace.anchors.clear();
      workspace.pairReads.clear();
      workspace.layoutClient.release();
    }
    if (surface && (notice.kind === "selected" || notice.kind === "cleared")) {
      const target = notice.kind === "selected" ? notice.target : null;
      workspace.anchors.select(surface.element, target);
      workspace.reportSelection(target);
    }
    props.onNotice?.(notice);
  }} />;
  return <MaxitorCanvas bounds={field} projection={projection} label="Diagram">
    {half ? <HalfProvider half={half}>{drawing}</HalfProvider> : drawing}
  </MaxitorCanvas>;
}
