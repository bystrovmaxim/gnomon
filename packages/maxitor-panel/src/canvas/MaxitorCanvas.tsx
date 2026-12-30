// @maxitor/panel — one canvas for every plugin (the plugin concept, 7.7): moving and zooming by drag, the wheel, a
// two-finger swipe, a pinch, Ctrl/⌘ with the wheel and keys. The dots follow the camera. Its zoom stands first
// in the shell's bottom bar (spec 078, FR-006), and a fit keeps the scene
// clear of the shell's controls. A page puts only its content in canvas coordinates; it cannot change the
// gestures. The viewport is never written into the address: everyone has their own screen.
"use client";

import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";

import "./canvas.css";
import { useTabReadOnly } from "../collaboration";
import { cameraScope, type CameraFrame } from "../protocol";
import { usePanelOrNull } from "../PanelProvider";
import { useShell } from "../shell/ShellContext";
import { useAnchors } from "./useAnchors";
import { cameraFromFrame, centreOn, fitInside, frameFromCamera, key, pinch, toCanvas, toScreen, wheel, zoomAround, ZOOM_STEP, type Bounds, type Camera, type Point, type ZoomRange } from "./camera";
import { DRAG_DISTANCE } from "./anchors";

/** Finds where an anchor lies on the canvas, or null when it is not one of its own. */
export type Locator = (anchor: string) => Bounds | null;

type CanvasApi = {
  camera: Camera;
  /** The canvas's size on the screen, in screen pixels. */
  viewport: { width: number; height: number };
  /** Let the content say where its anchors lie, every one of them, drawn or not (spec 081, FR-002); answers a remover. */
  register: (locator: Locator) => () => void;
  /** Where an anchor lies on the canvas, or null when no content knows it. */
  locate: (anchor: string) => Bounds | null;
  /** Show ``bounds`` whole, or the whole scene. */
  fit: (bounds?: Bounds) => void;
  /** Bring a canvas point to the middle. */
  show: (point: Point) => void;
  /** Bring an anchor into the middle, keeping the zoom, with the glide of 450 ms; false when the canvas does not hold it. */
  bring: (anchor: string) => boolean;
  toCanvas: (screen: Point) => Point;
  toScreen: (point: Point) => Point;
};

const CanvasContext = createContext<CanvasApi | null>(null);

/** The canvas the page's content lies on: its camera and what a page may ask of it. */
export function useCanvas(): CanvasApi {
  const canvas = useContext(CanvasContext);
  if (!canvas) throw new Error("@maxitor/panel: useCanvas is called inside MaxitorCanvas");
  return canvas;
}

/** The canvas around, or null when the content is not laid on one. */
export function useCanvasOrNull(): CanvasApi | null {
  return useContext(CanvasContext);
}

/** A renderer that owns its projection (for example WebGL) receives absolute cameras instead of a CSS matrix. */
export type CanvasProjection = {
  range: ZoomRange;
  /** Keep a drawing's zoom steps and label independent from its room coordinates. */
  displayZoom?(): number;
  zoomIn?(): void;
  zoomOut?(): void;
  encode(zoom: number): number;
  decode(zoom: number): number;
  apply(camera: Camera): void;
  fit(): void;
  subscribe(change: (camera: Camera) => void): () => void;
  active: boolean;
};

export function MaxitorCanvas({ bounds, children, label = "Canvas", initialCamera, projection }: {
  bounds: Bounds; children: ReactNode; label?: string; initialCamera?: Camera; projection?: CanvasProjection;
}) {
  const range = projection?.range;
  const active = projection?.active ?? true;
  const field = useRef<HTMLDivElement>(null);
  const [camera, setCamera] = useState<Camera>(initialCamera ?? { x: 0, y: 0, zoom: 1 });
  /** The person moved or zoomed the camera: the scene is no longer fitted by itself. */
  const touched = useRef(Boolean(initialCamera));
  const [fitZoom, setFitZoom] = useState(initialCamera?.zoom ?? 1);
  const personal = useRef(false);
  const pointers = useRef(new Map<number, Point>());
  const gesture = useRef<{ camera: Camera; from: Point[] } | null>(null);
  const [viewport, setViewport] = useState({ width: 0, height: 0 });
  const locators = useRef(new Set<Locator>());

  useEffect(() => {
    const element = field.current;
    if (!element) return;
    const measure = () => setViewport({ width: element.clientWidth, height: element.clientHeight });
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const size = useCallback(() => {
    const box = field.current?.getBoundingClientRect();
    return { width: box?.width ?? 0, height: box?.height ?? 0, left: box?.left ?? 0, top: box?.top ?? 0 };
  }, []);

  const shell = useShell();
  const fitTo = useCallback(
    (target?: Bounds) => {
      if (projection && !target) return projection.fit();
      const { width, height, left, top } = size();
      const reserve = shell?.reserve() ?? { left: 0, top: 0, bottom: 0 };
      // The shell measures in the window; the canvas fits in its own box.
      const insets = { left: Math.max(0, reserve.left - left), top: Math.max(0, reserve.top - top), bottom: reserve.bottom };
      if (width && height) {
        const fitted = fitInside(target ?? bounds, width, height, insets);
        if (!target) setFitZoom(fitted.zoom);
        setCamera(fitted);
      }
    },
    [bounds, shell, size, projection],
  );

  // The scene stays fitted while the field or the scene changes — a panel still hidden, then shown; a phone turned; a
  // note added — until the person moves the camera: from then on the camera is theirs. The shell draws its bottom bar
  // only once the canvas gave it the zoom, so a fit waits for the commit and keeps the scene clear of the bar.
  const latestFit = useRef(fitTo);
  latestFit.current = fitTo;
  useEffect(() => {
    if (projection || touched.current || !viewport.width || !viewport.height) return;
    // After this commit, once the shell has drawn its controls; a timer runs in a panel still hidden, a frame does not.
    const timer = window.setTimeout(() => {
      if (!touched.current) latestFit.current();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [fitTo, projection, viewport.width, viewport.height]);

  // The wheel is listened to directly: React's listener is passive and could not keep the page from scrolling.
  useEffect(() => {
    const element = field.current;
    if (!element) return;
    const onWheel = (event: WheelEvent) => {
      if (projection) {
        const target = event.target as Element;
        if (target.closest("[role=toolbar], aside")) return;
        if (target.closest("button") && !target.closest("[data-room-anchor]")) return;
      }
      if (event.defaultPrevented || (event.target as Element).closest("input, textarea, select, [role=listbox], [role=dialog]")) return;
      event.preventDefault();
      personal.current = true;
      touched.current = true;
      const { left, top, height } = size();
      setCamera((was) => wheel(was, event, { x: event.clientX - left, y: event.clientY - top }, height, range));
    };
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, [size, projection, range]);

  const local = (event: { clientX: number; clientY: number }): Point => {
    const { left, top } = size();
    return { x: event.clientX - left, y: event.clientY - top };
  };

  const begin = () => {
    gesture.current = { camera, from: [...pointers.current.values()] };
  };

  const api = useMemo<CanvasApi>(
    () => ({
      camera,
      viewport,
      register: (locator) => {
        locators.current.add(locator);
        return () => locators.current.delete(locator);
      },
      locate: (anchor) => {
        for (const locator of locators.current) {
          const found = locator(anchor);
          if (found) return found;
        }
        return null;
      },
      fit: fitTo,
      show: (point) => {
        const { width, height } = size();
        setCamera((was) => centreOn(was, point, width, height));
      },
      toCanvas: (screen) => toCanvas(camera, screen),
      toScreen: (point) => toScreen(camera, point),
      bring: (anchor) => bringRef.current(anchor),
    }),
    [camera, fitTo, size, viewport],
  );
  const bringRef = useRef<(anchor: string) => boolean>(() => false);

  // A glide of the camera to a target, 450 ms eased, as the graph viewer brings an element into view.
  const glideFrame = useRef(0);
  const glideTo = useCallback((target: Camera) => {
    cancelAnimationFrame(glideFrame.current);
    const start = performance.now();
    let from: Camera | null = null;
    const step = (time: number) => {
      const t = Math.min(1, (time - start) / 450);
      const eased = 1 - (1 - t) ** 3;
      setCamera((was) => {
        from ??= was;
        return { x: from.x + (target.x - from.x) * eased, y: from.y + (target.y - from.y) * eased, zoom: from.zoom + (target.zoom - from.zoom) * eased };
      });
      if (t < 1) glideFrame.current = requestAnimationFrame(step);
    };
    glideFrame.current = requestAnimationFrame(step);
  }, []);
  useEffect(() => () => cancelAnimationFrame(glideFrame.current), []);

  const panel = usePanelOrNull();
  const scope = panel ? cameraScope(panel.path, panel.query, panel.at, panel.context.side) : "";
  const applied = useRef<Camera | null>(null);
  const previous = useRef("");
  const remote = useRef<{ scope: string; frame: CameraFrame } | null>(null);
  const following = useTabReadOnly();
  const layoutRoot = useCallback(() => field.current?.closest<HTMLElement>(".mx-shell") ?? field.current, []);
  useEffect(() => {
    const root = layoutRoot();
    if (!following) {
      remote.current = null;
      root?.style.removeProperty("--mx-leader-viewport-width");
      return;
    }
    return () => { root?.style.removeProperty("--mx-leader-viewport-width"); };
  }, [following, scope, layoutRoot]);
  const onCore = active ? panel?.onCore : undefined;
  const projected = useRef<Camera | null>(null);
  // Bind the drawing's fitted view first. A newly mounted renderer must never receive
  // the previous renderer's camera (or the empty canvas's initial translation).
  const bound = useRef<CanvasProjection | undefined>(undefined);
  useLayoutEffect(() => {
    projected.current = null;
    bound.current = undefined;
    return projection?.subscribe((value) => {
      projected.current = value;
      setCamera(value);
    });
  }, [projection]);
  useLayoutEffect(() => {
    if (!projection || !projected.current) return;
    if (projected.current === camera) bound.current = projection;
    else if (bound.current === projection) projection.apply(camera);
  }, [camera, projection]);
  useEffect(() => onCore?.(message => {
    if (message.type !== "panel.applyCamera" || message.scope !== scope) return;
    remote.current = message;
    if (message.frame.viewport) layoutRoot()?.style.setProperty("--mx-leader-viewport-width", message.frame.viewport.width + "px");
    else layoutRoot()?.style.removeProperty("--mx-leader-viewport-width");
    const { width, height } = size();
    if (!width || !height) return;
    cancelAnimationFrame(glideFrame.current);
    touched.current = true;
    personal.current = false;
    applied.current = cameraFromFrame(projection ? { ...message.frame, zoom: projection.decode(message.frame.zoom) } : message.frame, { width, height });
    setCamera(applied.current);
  }), [onCore, scope, size, layoutRoot, projection, viewport.width, viewport.height]);

  useEffect(() => {
    const saved = remote.current;
    if (!saved || saved.scope !== scope || !viewport.width || !viewport.height) return;
    applied.current = cameraFromFrame(projection ? { ...saved.frame, zoom: projection.decode(saved.frame.zoom) } : saved.frame, viewport);
    setCamera(applied.current);
  }, [scope, projection, viewport.width, viewport.height]);

  const send = active ? panel?.send : undefined;
  useEffect(() => {
    if (!send || !viewport.width || !viewport.height) return;
    if (projection && (bound.current !== projection || (remote.current?.scope === scope && !personal.current))) return;
    const frame = frameFromCamera(camera, viewport);
    if (projection) frame.zoom = projection.encode(camera.zoom);
    const sample = JSON.stringify([scope, frame]);
    const moved = personal.current && sample !== previous.current;
    personal.current = false;
    if (sample === previous.current) return;
    previous.current = sample;
    // Suppress an echo only in the scope that received the frame. A filter or
    // moment change needs its own first report, including in the untouched pane.
    if (camera === applied.current && remote.current?.scope === scope) return;
    if (moved) remote.current = null;
    send({ type: "panel.camera", scope, frame, personal: moved });
  }, [camera, send, scope, projection, viewport.width, viewport.height]);

  const pointer = useAnchors({ field, panel: active ? panel : null, api, size, glideTo, touch: () => void (touched.current = true) });
  bringRef.current = pointer.bring;
  const pressedAt = useRef<Point | null>(null);
  const dragged = useRef(false);
  const cancelPointer = (id: number) => {
    if (pointers.current.delete(id)) {
      pressedAt.current = null;
      begin();
    }
  };

  const middle = useCallback(() => {
    const { width, height } = size();
    return { x: width / 2, y: height / 2 };
  }, [size]);

  // The shell draws the zoom first in its bottom bar; the canvas only tells it the zoom and what its buttons do.
  useEffect(() => {
    if (!active) return;
    shell?.setZoom({
      zoom: projection?.displayZoom?.() ?? camera.zoom,
      zoomIn: () => {
        personal.current = true;
        touched.current = true;
        if (projection?.zoomIn) return projection.zoomIn();
        setCamera((was) => zoomAround(was, middle(), ZOOM_STEP, range));
      },
      zoomOut: () => {
        personal.current = true;
        touched.current = true;
        if (projection?.zoomOut) return projection.zoomOut();
        setCamera((was) => zoomAround(was, middle(), 1 / ZOOM_STEP, range));
      },
      fit: () => { personal.current = true; fitTo(); },
    });
  }, [camera.zoom, fitTo, middle, shell, active, range, projection]);
  useEffect(() => { if (active) return () => shell?.setZoom(null); }, [shell, active]);

  // Projected diagrams already paint a field with their own camera.
  // At Fit the step is the design token. Halve or double the dot count at extreme zooms.
  const pitch = useMemo(() => {
    const factor = camera.zoom / fitZoom;
    return `calc(var(--mx-dot-step) * ${factor / 2 ** Math.trunc(Math.log2(factor))})`;
  }, [camera.zoom, fitZoom]);
  const dots = projection
    ? { position: "absolute" as const, backgroundImage: "none" }
    : {
        backgroundSize: `${pitch} ${pitch}`,
        backgroundPosition: `calc(${camera.x}px - ${pitch} / 2) calc(${camera.y}px - ${pitch} / 2)`,
      };

  return (
    <CanvasContext.Provider value={api}>
      <div
        ref={field}
        className="mx-canvas"
        style={dots}
        role="application"
        aria-label={label}
        tabIndex={0}
        data-active-projection={projection ? String(active) : undefined}
        data-zoom={camera.zoom.toFixed(3)}
        onKeyDown={(event) => {
          const { width, height } = size();
          if (event.defaultPrevented || event.target !== field.current) return;
          if (projection && event.shiftKey && (event.key === "ArrowDown" || event.key === "ArrowUp")) return;
          if (projection && event.key === "0") { event.preventDefault(); fitTo(); return; }
          const next = key(camera, event.key, middle(), bounds, width, height, range);
          if (next) {
            personal.current = true;
            event.preventDefault();
            touched.current = true;
            setCamera(next);
          }
        }}
        onPointerDown={(event) => {
          if (!pointers.current.size) dragged.current = false;
          pressedAt.current = local(event);
          if ((event.target as HTMLElement).closest("button, a, input, textarea, select")) return;
          touched.current = true;
          if (!projection) field.current?.setPointerCapture(event.pointerId);
          pointers.current.set(event.pointerId, local(event));
          begin();
        }}
        onPointerMove={(event) => {
          if (!pointers.current.size) pointer.over(event.target as Element);
          if (!pointers.current.has(event.pointerId) || !gesture.current) return;
          pointers.current.set(event.pointerId, local(event));
          const now = [...pointers.current.values()];
          const { camera: was, from } = gesture.current;
          if (now.length === 1 && from.length === 1 && !dragged.current &&
              Math.hypot(now[0].x - from[0].x, now[0].y - from[0].y) < DRAG_DISTANCE) return;
          if (projection && !field.current?.hasPointerCapture(event.pointerId)) field.current?.setPointerCapture(event.pointerId);
          dragged.current = true;
          personal.current = true;
          if (now.length >= 2 && from.length >= 2) setCamera(pinch(was, [from[0], from[1]], [now[0], now[1]], range));
          else if (now.length === 1 && from.length === 1) setCamera({ ...was, x: was.x + now[0].x - from[0].x, y: was.y + now[0].y - from[0].y });
        }}
        onPointerUp={(event) => {
          pointers.current.delete(event.pointerId);
          begin();
          // A press that did not move the camera chooses what it was on.
          const was = pressedAt.current;
          const now = local(event);
          if (!dragged.current && was && Math.hypot(now.x - was.x, now.y - was.y) < DRAG_DISTANCE) pointer.chose(event.target as Element);
          pressedAt.current = null;
        }}
        onPointerLeave={() => pointer.over(null)}
        onPointerCancel={(event) => cancelPointer(event.pointerId)}
        onLostPointerCapture={(event) => {
          // Touch starts with implicit capture on the SVG child. Its loss bubbles
          // as the canvas takes over a drag or pinch. The gesture is still live.
          if (!projection || event.target === event.currentTarget) cancelPointer(event.pointerId);
        }}
      >
        <div className="mx-canvas-scene" style={projection ? { inset: 0, display: "flex", flexDirection: "column" } : { transform: `translate(${camera.x}px, ${camera.y}px) scale(${camera.zoom})` }}>
          {children}
        </div>
      </div>
    </CanvasContext.Provider>
  );
}
