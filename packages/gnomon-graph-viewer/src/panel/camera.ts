import type { Camera, CanvasProjection } from "@maxitor/panel";
import type { DiagramSurface } from "../shared/diagramSurface";
import type { Workspace } from "../shared/workspace";

type Size = { width: number; height: number };
type Limits = { min: number; max: number };
export const SVG_LIMITS = { min: 0.005, max: 2.5 };

/** Only the cross-frame representation has the panel's 0.1 to 4 range. */
export function frameZoom(scale: number, { min, max }: Limits): number {
  if (scale <= min) return 0.1;
  if (scale >= max) return 4;
  return 0.1 * 40 ** (Math.log(scale / min) / Math.log(max / min));
}
export function drawingZoom(scale: number, { min, max }: Limits): number {
  if (scale <= 0.1) return min;
  if (scale >= 4) return max;
  return min * (max / min) ** (Math.log(scale / 0.1) / Math.log(40));
}

export function fromCentre(x: number, y: number, zoom: number, size: Size): Camera {
  return { x: size.width / 2 - x * zoom, y: size.height / 2 - y * zoom, zoom };
}
export function toCentre(camera: Camera, size: Size) {
  return { x: (size.width / 2 - camera.x) / camera.zoom, y: (size.height / 2 - camera.y) / camera.zoom };
}

/** The surface may report Graphviz points or Sigma graph units. Resolve pixels per unit on each refit. */
export function projectionFor(workspace: Workspace, surface: DiagramSurface | null, active: boolean): CanvasProjection {
  const range = surface?.limits ?? SVG_LIMITS;
  let unit = 1;
  const direction = surface?.yUp ? -1 : 1;
  let applying = false;
  return {
    range, active, encode: z => frameZoom(z, range), decode: z => drawingZoom(z, range),
    fit: () => workspace.fit?.(),
    displayZoom: surface?.displayZoom,
    zoomIn: () => workspace.zoomControls?.zoomIn(),
    zoomOut: () => workspace.zoomControls?.zoomOut(),
    apply(camera) {
      if (!surface || applying) return;
      const size = surface.element.getBoundingClientRect();
      if (!size.width || !size.height) return;
      const point = toCentre(camera, size);
      applying = true;
      try { surface.restore({ x: point.x / unit, y: direction * point.y / unit, zoom: camera.zoom }); }
      finally { applying = false; }
    },
    subscribe(change) {
      if (!surface) return () => {};
      const update = () => {
        if (applying) return;
        const value = surface.view();
        const size = surface.element.getBoundingClientRect();
        if (!value || !size.width || !size.height) return;
        const start = surface.toClient(value);
        const end = surface.toClient({ x: value.x + 1, y: value.y });
        if (start && end && end.x > start.x) unit = (end.x - start.x) / value.zoom;
        change(fromCentre(value.x * unit, value.y * direction * unit, value.zoom, size));
      };
      const observer = new ResizeObserver(update);
      observer.observe(surface.element);
      update();
      const stop = surface.subscribe(update);
      return () => { stop(); observer.disconnect(); };
    },
  };
}
