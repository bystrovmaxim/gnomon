import { createAnchors } from "./anchors";
import { useLayoutEffect, useSyncExternalStore } from "react";
import { changeFilterRows, usePanelQuery, type BarSection, type ChoiceFilter, type Layers } from "@maxitor/panel";
import type { DrawingFilters, Workspace } from "../shared/workspace";
import type { DiffStatus } from "../model/compare";
import type { Revisions } from "../contract";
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
    const filters: ChoiceFilter[] = list.map(({ id, title, rows, paints }) => ({
      title, param: prefix + "-" + id, paints: paints && !!paint,
      rows: id === "changes" ? changeFilterRows(rows.filter(r => !r.absent).map(r => r.key as DiffStatus))
        : rows.map(({ label, absent }, index) => ({ key: index.toString(36), label, absent })),
    }));
    useLayoutEffect(() => {
      publish(filters);
      // Apply one differing row at a time. Drawing callbacks close over their
      // current selection, so replaying multiple toggles in one render loses changes.
      for (const [index, filter] of filters.entries()) {
        const selection = query[filter.param]?.split(",");
        const section = list[index];
        if (paint && query.paint === filter.param && paint.source !== section.id) paint.onPaint(section.id);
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
  workspace.FilterSlot = FilterSlot;
  const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
  return Object.assign(workspace, {
    useFilters: () => useSyncExternalStore(subscribe, () => current, () => current),
    prefix, anchors: createAnchors(),
  });
}

export type PanelWorkspace = ReturnType<typeof panelControls>;

export function useDiagramControls(workspace: PanelWorkspace, scope: DiagramSelection, revisions: Revisions) {
  const query = usePanelQuery();
  const filters = workspace.useFilters();
  const bar: BarSection[] = [];
  const layout = workspace.prefix + "-layout";
  const root = workspace.prefix + "-start";
  const side = revisions.mode === "split" ? "_" + revisions.side : "";
  const vertical = query[layout] === "tb";
  const mode = query[root] === "actions" || query[root] === "events" ? query[root] : "domains";
  const explorer = scope.kind === "events" || scope.kind === "events_all";
  const lifecycle = scope.kind === "lifecycle_fsm";
  if (explorer) bar.push({ kind: "choice", param: root, default: "domains", options: [
    { value: "domains", title: "Domains", icon: "domain" }, { value: "events", title: "Events", icon: "event" },
    { value: "actions", title: "Actions", icon: "action" },
  ] });
  if (lifecycle || explorer) bar.push({ kind: "choice", param: layout, default: "lr", options: [
    { value: "lr", title: "Left to right", icon: "layout-lr" }, { value: "tb", title: "Top to bottom", icon: "layout-tb" },
  ] });
  useLayoutEffect(() => {
    if (lifecycle) workspace.applySettings({ ["rankdir" + side]: vertical ? "TB" : "LR" });
    if (explorer) workspace.applySettings({ ["layout" + side]: vertical ? "dot_tb" : "dot_lr", mode });
  }, [workspace, lifecycle, explorer, vertical, mode, side]);
  return { filters, bar };
}
