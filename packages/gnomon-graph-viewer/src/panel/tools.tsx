import { createAnchors } from "./anchors";
import { useLayoutEffect, useRef, useSyncExternalStore, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { changeFilterRows, usePanelQuery, usePanelRouter, type BarSection, type ChoiceFilter, type Layers } from "@maxitor/panel";
import type { DrawingFilters, Workspace } from "../shared/workspace";
import type { DiffStatus } from "../model/compare";
import type { Revisions, Settings } from "../contract";
import type { DiagramSelection } from "../model/diagramSelection";

export type DiagramChoice = { value: string; label: string; scope: DiagramSelection };

/** Only names supplied by the page may choose a scope. Never use a query value as a resource id. */
export function diagramLayers(choices: readonly DiagramChoice[], selected?: string) {
  if (!choices.length) throw new Error("No diagram choices");
  const layers: Layers = {
    param: "diagram", default: choices[0].value, label: "Diagram",
    options: choices.map(({ value, label }) => ({ value, label })),
  };
  const choice = choices.find(item => item.value === selected) ?? choices[0];
  return { layers, choice };
}

// The drawing never writes object IDs to the shared page address. A choice is an
// ordinal in this known list, except for the four public change statuses.
export function panelControls(workspace: Workspace, prefix: string) {
  const listeners = new Set<() => void>();
  let current: ChoiceFilter[] = [];
  const publish = (next: ChoiceFilter[]) => {
    if (JSON.stringify(next) === JSON.stringify(current)) return;
    current = next;
    for (const update of listeners) update();
  };
  function FilterSlot({ list, toggle, paint }: DrawingFilters) {
    const query = usePanelQuery();
    const initialPaint = useRef(paint?.source);
    const painting = list.filter(section => section.paints && paint);
    const fallback = painting.find(section => section.id === initialPaint.current) ?? painting[0];
    const chosen = painting.find(section => prefix + "-" + section.id === query.paint) ?? fallback;
    const filters: ChoiceFilter[] = list.map(({ id, title, rows, paints }) => ({
      title, param: prefix + "-" + id, showAll: true, paints: paints && !!paint, defaultPaint: fallback?.id === id,
      rows: id === "changes" ? changeFilterRows(rows.filter(r => !r.absent).map(r => r.key as DiffStatus))
        : rows.map(({ label, absent, iconSrc }, index) => ({ key: index.toString(36), label, absent, iconSrc })),
    }));
    useLayoutEffect(() => {
      publish(filters);
      // Apply one differing row at a time. Drawing callbacks close over their
      // current selection, so replaying multiple toggles in one render loses changes.
      for (const [index, filter] of filters.entries()) {
        const selection = query[filter.param]?.split(",");
        const section = list[index];
        if (paint && chosen === section && paint.source !== section.id) paint.onPaint(section.id);
        for (const [i, row] of section.rows.entries()) {
          const id = section.id === "changes" ? row.key : i.toString(36);
          if ((selection === undefined || selection.includes(id)) !== row.on) {
            toggle(section.id)(row.key);
            return;
          }
        }
      }
    });
    useLayoutEffect(() => () => publish([]), []);
    return null;
  }
  // Mount only the active region's live controls. A portal keeps their workspace,
  // event handlers and state together even when the phone menu is folded.
  let host: HTMLDivElement | null = null;
  const mounts = new Set<() => void>();
  const mount = (next: HTMLDivElement | null) => {
    if (next === host) return;
    host = next;
    for (const update of mounts) update();
  };
  const listen = (update: () => void) => { mounts.add(update); return () => { mounts.delete(update); }; };
  workspace.ToolbarSlot = function ToolbarSlot({ children }: { children?: ReactNode }) {
    const target = useSyncExternalStore(listen, () => host, () => null);
    return target ? createPortal(children, target) : null;
  };
  workspace.FilterSlot = FilterSlot;
  const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
  return Object.assign(workspace, {
    useFilters: () => useSyncExternalStore(subscribe, () => current, () => current),
    prefix, mount, anchors: createAnchors(), writeSettings: null as null | ((values: Settings) => void),
  });
}

export type PanelWorkspace = ReturnType<typeof panelControls>;

export function useDiagramControls(workspace: PanelWorkspace, scope: DiagramSelection, revisions: Revisions) {
  const query = usePanelQuery();
  const router = usePanelRouter();
  const filters = workspace.useFilters();
  const bar: BarSection[] = [];
  const layout = workspace.prefix + "-layout";
  const root = workspace.prefix + "-start";
  const side = revisions.mode === "split" ? "_" + revisions.side : "";
  const vertical = query[layout] === "tb";
  const mode = query[root] === "actions" || query[root] === "events" ? query[root] : "domains";
  const explorer = scope.kind === "events" || scope.kind === "events_all";
  const lifecycle = scope.kind === "lifecycle_fsm";
  const map = scope.kind === "interchange_graph";
  bar.push({
    kind: "drawing", mount: workspace.mount, items: map ? 1 : lifecycle ? 2 : explorer ? 4 : 5,
    cardSwitch: map || explorer || scope.kind === "erd",
  });
  useLayoutEffect(() => {
    workspace.writeSettings = values => {
      const { at: _at, ...own } = query;
      const direction = values[(lifecycle ? "rankdir" : "layout") + side];
      if (explorer && typeof values.mode === "string") {
        if (values.mode === "domains") delete own[root];
        else own[root] = values.mode;
      } else if ((lifecycle || explorer) && direction !== undefined) {
        if (direction === "TB" || direction === "dot_tb") own[layout] = "tb";
        else delete own[layout];
      } else return;
      router.push({ query: own });
    };
    return () => { workspace.writeSettings = null; };
  }, [workspace, query, router, lifecycle, explorer, layout, root, side]);
  useLayoutEffect(() => {
    if (lifecycle) workspace.applySettings({ ["rankdir" + side]: vertical ? "TB" : "LR" });
    if (explorer) workspace.applySettings({ ["layout" + side]: vertical ? "dot_tb" : "dot_lr", mode });
  }, [workspace, lifecycle, explorer, vertical, mode, side]);
  return { filters, bar };
}
