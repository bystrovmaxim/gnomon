import assert from "node:assert/strict";
import { test } from "node:test";
import { readSmallPoints, writeSmallPoints } from "../components/scale/smallPoints.ts";

test("the scale keeps its personal preference in a workspace and ignores it for samples", () => {
  const values = new Map([["maxitor.scale.hide-small", "1"]]);
  const calls: string[] = [];
  const previous = Object.getOwnPropertyDescriptor(globalThis, "window");
  Object.defineProperty(globalThis, "window", {configurable: true, value: {
    get localStorage() {
      calls.push("access");
      return { getItem: (key:string) => values.get(key), setItem: (key:string, value:string) => values.set(key, value) };
    },
  }});
  try {
    assert.equal(readSmallPoints(false), false);
    writeSmallPoints(false, false);
    assert.deepEqual(calls, []);
    assert.equal(readSmallPoints(), true);
    writeSmallPoints(false);
    assert.equal(values.get("maxitor.scale.hide-small"), "0");
    assert.equal(readSmallPoints(), false);
    writeSmallPoints(true);
    assert.equal(readSmallPoints(), true);
  } finally {
    if (previous) Object.defineProperty(globalThis, "window", previous);
    else Reflect.deleteProperty(globalThis, "window");
  }
});
