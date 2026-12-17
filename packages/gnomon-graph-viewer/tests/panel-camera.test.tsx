import { expect, it, vi } from "vitest";
import { drawingZoom, frameZoom, fromCentre, projectionFor, SVG_LIMITS, toCentre } from "../src/panel/camera";
import { createWorkspace } from "../src/shared/workspace";
import { cameraFromFrame, fitInside, frameFromCamera, pinch, toCanvas, wheel } from "../../maxitor-panel/src/canvas/camera";

const size = { width: 1200, height: 800 };
const phone = { width: 375, height: 812 };

it("encodes zoom only at the frame boundary and preserves the native origin and leader viewport on resize", () => {
  for (const range of [SVG_LIMITS, { min: 0.002, max: 256 }]) {
    const samples = [range.min, 0.05, 0.454, 1, range.max];
    const encoded = samples.map(z => frameZoom(z, range));
    expect(encoded[0]).toBe(0.1);
    expect(encoded.at(-1)).toBe(4);
    expect([...encoded].sort((a,b) => a-b)).toEqual(encoded);
    for (const zoom of samples) {
      const camera = fromCentre(1.5, 0.125, zoom, size);
      const frame = frameFromCamera(camera, size);
      const restored = drawingZoom(frameZoom(zoom, range), range);
      expect(restored).toBeCloseTo(zoom, 9);
      const follower = cameraFromFrame({...frame, zoom:restored}, phone);
      expect([follower.x, follower.y]).toEqual([camera.x, camera.y]);
      const centre = toCentre(follower, frame.viewport!);
      expect(centre.x).toBeCloseTo(1.5);
      expect(centre.y).toBeCloseTo(0.125);
    }
  }
});

it("keeps the focal point for wheel and pinch, and allows a wide fitted view", () => {
  const view = { x: 0, y: 2, zoom: 0.01 }, point = {x:10,y:20};
  const delta = { deltaX: 3, deltaY: -8, deltaMode: 0, ctrlKey: false, shiftKey: false, metaKey: false };
  expect(wheel(view, delta, point, 800, SVG_LIMITS)).toEqual({ x:-3, y:10, zoom:0.01 });
  const scaled = wheel(view, {...delta,ctrlKey:true}, point, 800, SVG_LIMITS);
  expect(toCanvas(scaled, point).x).toBeCloseTo(toCanvas(view, point).x);
  const moved = pinch(view, [{x:5,y:20},{x:15,y:20}], [{x:0,y:20},{x:20,y:20}], SVG_LIMITS);
  expect(moved.zoom).toBeCloseTo(0.02);
  expect(toCanvas(moved, point)).toEqual(toCanvas(view, point));
  const fitted = fitInside({x:0,y:0,width:200,height:300}, 1200, 800, {left:160,top:60,bottom:40});
  expect(fitted.x).toBeGreaterThanOrEqual(160);
  expect(fitted.y).toBeGreaterThanOrEqual(60);
});

it("projects exactly one movement and never feeds its own update back", () => {
  const element = document.createElement("div");
  element.getBoundingClientRect = () => new DOMRect(25, 30, size.width, size.height);
  const workspace = createWorkspace();
  workspace.fit = vi.fn();
  const report = vi.fn();
  let emit = () => {};
  const restore = vi.fn(() => emit());
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  const binding = projectionFor(workspace, {
    element, view: () => ({ x: 5, y: 10, zoom: 1 }), restore, yUp:true,
    subscribe: fn => { emit = fn; return () => {}; }, centreOn: vi.fn(),
    toClient: ({x,y}) => ({ x:x*2, y:-y*2 }), toDiagram: () => null,
  }, true);
  const stop = binding.subscribe(report);
  const first = report.mock.calls[0][0];
  binding.apply({ ...first, x:first.x+20 });
  expect(restore).toHaveBeenCalledTimes(1);
  expect(restore).toHaveBeenCalledWith({ x:-5, y:10, zoom:1 });
  expect(report).toHaveBeenCalledTimes(1);
  binding.fit();
  expect(workspace.fit).toHaveBeenCalledTimes(1);
  stop();
  vi.unstubAllGlobals();
});
