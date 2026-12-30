import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { useSvgPanZoom } from "../src/erd/hooks/useSvgPanZoom";

afterEach(cleanup);

function drawing() {
  const { result } = renderHook(() => useSvgPanZoom({ fitToViewBox: true }));
  const field = document.createElement("div");
  const viewport = field.appendChild(document.createElement("div"));
  const scene = viewport.appendChild(document.createElement("div"));
  const svg = scene.appendChild(document.createElementNS("http://www.w3.org/2000/svg", "svg"));
  svg.style.width = "1472px";
  svg.style.height = "736px";
  Object.defineProperties(viewport, { clientWidth: { value: 1000 }, clientHeight: { value: 500 } });
  result.current.viewportRef.current = viewport;
  result.current.pannerRef.current = scene;
  act(() => result.current.fitToContainer());
  return { camera: result.current, field, scene };
}

// A tile's centre is a dot. The scene's origin must coincide with one of those
// centres even for fractional or negative translations and a change of density.
function pitchOf({ field, scene }: ReturnType<typeof drawing>) {
  const [width, height] = field.style.backgroundSize.split(" ").map(Number.parseFloat);
  expect(width).toBeGreaterThan(0);
  expect(height).toBe(width);
  const position = field.style.backgroundPosition.split(" ").map(Number.parseFloat);
  const translation = scene.style.transform.slice(7, -1).split(",").map(Number).slice(4);
  expect(translation).toHaveLength(2);
  for (const [axis, origin] of translation.entries()) {
    const repeats = (origin - position[axis]) / width - 0.5;
    expect(repeats).toBeCloseTo(Math.round(repeats));
  }
  return width;
}

it("keeps the dots attached to one moving diagram without moving its neighbour", () => {
  const left = drawing(), right = drawing();
  const other = right.field.style.cssText;
  const before = left.field.style.backgroundPosition;
  act(() => left.camera.placeAt(-83.25, 111.5, 0, 0));
  expect(left.field.style.backgroundPosition).not.toBe(before);
  expect(pitchOf(left)).toBeCloseTo(pitchOf(right));
  expect(right.field.style.cssText).toBe(other);
});

it("uses the fitted spacing at a non-unit scale and follows zoom all the way back to Fit", () => {
  const diagram = drawing();
  expect(diagram.camera.getScale()).toBeCloseTo(0.625);
  expect(pitchOf(diagram)).toBe(20);
  act(() => diagram.camera.zoomOut());
  expect(pitchOf(diagram)).toBeCloseTo(16);
  act(() => diagram.camera.fitToContainer());
  expect(pitchOf(diagram)).toBe(20);
});

it("changes density at extreme zooms without losing the diagram origin", () => {
  const diagram = drawing();
  for (const scale of [0.005, 2.5]) {
    act(() => diagram.camera.setScale(scale));
    const pitch = pitchOf(diagram);
    expect(pitch).toBeGreaterThanOrEqual(10);
    expect(pitch).toBeLessThanOrEqual(40);
  }
});
