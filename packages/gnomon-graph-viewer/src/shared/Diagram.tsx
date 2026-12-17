import { Component, useEffect, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState, type ReactNode, type Ref } from "react";
import { createRegion, validate, type DiagramHandle, type DiagramInput, type DiagramReader, type Failure, type Notice, type Region, type Settings, type Target } from "../contract";
import { UseCaseDiagramViewer } from "../use-cases/UseCaseDiagramViewer";
import { EventsExplorer } from "../events/EventsExplorer";
import { ErdViewer } from "../erd/ErdViewer";
import { MapViewer } from "../map/MapViewer";
import { LifecycleFsmViewer } from "../lifecycle/LifecycleFsmViewer";
import { HalfProvider } from "../lib/half";
import { OpenDiagramContext } from "../lib/openDiagram";
import type { DiagramSelection } from "../model/diagramSelection";
import { elementRefOf, elementsOf } from "./graphvizFocus";
import { drawingReads, ReadContext } from "./reads";
import { createWorkspace, WorkspaceContext, type Workspace } from "./workspace";
import type { DiagramSurface, SavedView } from "./diagramSurface";

export type DiagramProps = {
  input: DiagramInput;
  read: DiagramReader;
  onNotice?: (notice: Notice) => void;
  camera?: (surface: DiagramSurface | null) => void;
  workspace?: Workspace;
  settings?: Settings;
  selection?: Target;
  onOpen?: (diagram: DiagramSelection) => void;
  onOpenErd?: () => void;
  ref?: Ref<DiagramHandle>;
};

/** Keep labels, active states, commands and glyphs attached to the actual production controls. */
export function tools(region: HTMLElement) {
  return Array.from(region.querySelectorAll<HTMLButtonElement>("button[aria-label]"), button => ({
    label: button.getAttribute("aria-label")!,
    available: !button.disabled && button.getClientRects().length > 0,
    active: button.getAttribute("aria-pressed") === "true",
    glyph: button.querySelector("svg, img"),
    run: () => { if (region.contains(button) && !button.disabled) button.click(); },
  }));
}

function Drawing({ input: { scope }, onOpen, onOpenErd }: DiagramProps) {
  switch (scope.kind) {
    case "lifecycle_fsm": return <LifecycleFsmViewer lifecycleGraphNodeId={scope.lifecycle_graph_node_id} />;
    case "use_case": return <UseCaseDiagramViewer domainId={scope.domain_qualifier} />;
    case "use_case_all": return <UseCaseDiagramViewer domainId={null} />;
    case "events": return <EventsExplorer domainId={scope.domain_qualifier} onOpen={onOpen} />;
    case "events_all": return <EventsExplorer domainId={null} onOpen={onOpen} />;
    case "erd": return <ErdViewer selection={scope} />;
    case "interchange_graph": return <MapViewer onOpenErd={onOpenErd} />;
  }
}

class Boundary extends Component<{ children: ReactNode; fail: () => void }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch() { this.props.fail(); }
  render() { return this.state.failed ? null : this.props.children; }
}

function CountNotices({ workspace, region }: { workspace: Workspace; region: Region }) {
  const counts = workspace.useDiffCounts();
  useEffect(() => { region.notify({ kind: "counts", counts }); }, [region, counts]);
  return null;
}

function Mount(props: DiagramProps & { retry: () => void }) {
  const { input, read, retry } = props;
  const latest = useRef(props);
  latest.current = props;
  const mounted = useRef(true);
  const [workspace] = useState<Workspace>(() => {
    if (props.workspace) return props.workspace;
    const local = createWorkspace(undefined, values => region.notify({ kind: "settings", values }));
    local.applySettings({ ...props.settings, selected: props.selection ?? null });
    return local;
  });
  const [failure, setFailure] = useState<Failure | null>(null);
  const [closed, setClosed] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const side = input.revisions.mode === "split" ? input.revisions.side : null;
  const surface = side === null ? workspace.useDiagramSurface() : workspace.useHalfSurface(side);
  const liveSurface = useRef<DiagramSurface | null>(null);
  const silent = useRef(false);
  const [region] = useState<Region>(() => createRegion(input, read, notice => {
    if (!mounted.current) return;
    if (notice.kind === "failure" && (notice.category === "denied" || notice.operation === "render" ||
        (notice.retry && ["overview", "entities", "domains", "events", "useCases", "sidebar", "compare"].includes(notice.operation)) ||
        (notice.operation === "lifecycle" && input.scope.kind === "lifecycle_fsm"))) setFailure(notice);
    latest.current.onNotice?.(notice);
  }, command => {
    silent.current = true;
    try {
      switch (command.kind) {
        case "frame": liveSurface.current?.restore(command.view); break;
        case "settings": workspace.applySettings(command.values); break;
        case "selection": workspace.applySettings({ selected: command.target }); break;
        case "focus": workspace.reportHover(command.target); break;
      }
    } finally { silent.current = false; }
  }));
  const reads = useMemo(() => drawingReads(region, workspace), [region, workspace]);
  const nodeKind = input.scope.kind === "erd" ? "table" : "node";
  const hit = (x: number, y: number) => {
    const element = root.current?.ownerDocument.elementFromPoint(x, y);
    if (!element || !liveSurface.current?.element.contains(element)) return null;
    return liveSurface.current.hitTest?.(x, y) ?? elementRefOf(element, nodeKind);
  };
  useImperativeHandle(props.ref, () => ({
    apply: region.apply, retry,
    locate(target) {
      const current = liveSurface.current;
      if (!current || !current.element.getClientRects().length) return null;
      if (current.locate) return current.locate(target);
      const element = elementsOf(current.element, target).at(-1);
      const rect = element?.getBoundingClientRect();
      if (!rect || !rect.width || !rect.height) return null;
      const stage = current.element.getBoundingClientRect();
      return rect.right < stage.left || rect.left > stage.right || rect.top > stage.bottom || rect.bottom < stage.top ? null : rect;
    },
    hitTest: hit,
    fit: () => root.current?.querySelector<HTMLButtonElement>('button[aria-label="Fit to window"]')?.click(),
    release() { region.release(); liveSurface.current = null; setClosed(true); },
  }));
  useLayoutEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      // React replays effects synchronously in development. Cancel only a real unmount.
      queueMicrotask(() => { if (!mounted.current) region.release(); });
    };
  }, [region]);
  useLayoutEffect(() => {
    if (!surface || failure || closed || !root.current?.contains(surface.element)) return;
    liveSurface.current = surface;
    latest.current.camera?.(surface);
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (width && height) region.notify({ kind: "bounds", width, height });
    });
    observer.observe(surface.element);
    const unsubscribe = surface.subscribe(() => {
      if (!silent.current && latest.current.onNotice) {
        const view: SavedView | null = surface.view();
        if (view) region.notify({ kind: "view", view });
      }
    });
    let down: { x: number; y: number; id: number } | null = null;
    const press = (e: PointerEvent) => {
      down = null;
      if (e.target instanceof Element && e.target.closest("button, input, a, [role=button], [role=menu]")) return;
      if (e.isTrusted && e.button === 0) down = { x: e.clientX, y: e.clientY, id: e.pointerId };
    };
    const cancel = () => { down = null; };
    const lift = (e: PointerEvent) => {
      const start = down;
      down = null;
      if (!latest.current.onNotice || !start || !e.isTrusted || workspace.isFollowing() || start.id !== e.pointerId ||
        Math.hypot(start.x - e.clientX, start.y - e.clientY) > 4) return;
      const target = hit(e.clientX, e.clientY);
      region.notify(target ? { kind: "selected", target } : { kind: "cleared" });
    };
    const element = surface.element;
    element.addEventListener("pointerdown", press, true);
    element.addEventListener("pointerup", lift, true);
    element.addEventListener("pointercancel", cancel, true);
    return () => {
      liveSurface.current = null;
      latest.current.camera?.(null);
      observer.disconnect();
      unsubscribe();
      element.removeEventListener("pointerdown", press, true);
      element.removeEventListener("pointerup", lift, true);
      element.removeEventListener("pointercancel", cancel, true);
    };
  }, [surface, failure, closed, workspace, region]);
  if (closed) return null;
  if (failure) return <div role="alert">{failure.category}{failure.retry && <button onClick={retry}>Retry</button>}</div>;
  const open = (scope: DiagramSelection) => { region.notify({ kind: "navigate", scope }); props.onOpen?.(scope); };
  const content = <Drawing {...props} onOpen={open} />;
  return (
    <div ref={root} style={{ display: "contents" }} data-diagram-region={input.region}>
      <Boundary fail={() => region.notify({ kind: "failure", category: "drawing", operation: "render", retry: true })}>
        {props.onNotice && <CountNotices workspace={workspace} region={region} />}
        <WorkspaceContext.Provider value={workspace}>
          <ReadContext.Provider value={reads}>
            <OpenDiagramContext.Provider value={open}>
              {side && !props.workspace ? <HalfProvider half={{ side, name: side.toUpperCase() }}>{content}</HalfProvider> : content}
            </OpenDiagramContext.Provider>
          </ReadContext.Provider>
        </WorkspaceContext.Provider>
      </Boundary>
    </div>
  );
}

export function Diagram(props: DiagramProps) {
  const [attempt, setAttempt] = useState(0);
  try { validate(props.input); } catch { return <div role="alert">Invalid diagram input</div>; }
  return <Mount {...props} key={JSON.stringify([props.input, attempt])} retry={() => setAttempt(value => value + 1)} />;
}
