// @maxitor/panel — anchors (spec 079, FR-021 – FR-024): the chain under the pointer, the deepest first; the deepest
// anchor a panel holds; whether it is in view.
import assert from "node:assert/strict";
import { test } from "node:test";

import { chainOf as chainWithin, deepestHeld, fractionAt, inView, pointerPlacement, sameChain } from "../src/canvas/anchors.ts";
import { MAX_ANCHOR, MAX_CHAIN } from "../src/protocol.ts";

const chainOf = (element: Parameters<typeof chainWithin>[0]) => chainWithin(element, { chain: MAX_CHAIN, anchor: MAX_ANCHOR });

type El = { getAttribute(name: string): string | null; parentElement: El | null };
const element = (anchor: string | null, parent: El | null): El => ({ getAttribute: (name) => (name === "data-room-anchor" ? anchor : null), parentElement: parent });

test("the chain runs from the deepest anchored element out, skipping elements without one", () => {
  const table = element("table:Account", element(null, null));
  const field = element("field:Account.email", element(null, table));
  assert.deepEqual(chainOf(element(null, field)), ["field:Account.email", "table:Account"]);
  assert.deepEqual(chainOf(element(null, null)), []);
});

test("a chain holds at most 8 anchors", () => {
  let node: El | null = null;
  for (let index = 0; index < 12; index += 1) node = element(`n:${index}`, node);
  assert.equal(chainOf(node).length, 8);
});

test("the deepest anchor held is the panel's answer: the field itself, or its table when the field is not there", () => {
  const chain = ["field:Account.email", "table:Account"];
  assert.deepEqual(deepestHeld(chain, () => true), { anchor: "field:Account.email", deepest: true });
  assert.deepEqual(deepestHeld(chain, (anchor) => anchor === "table:Account"), { anchor: "table:Account", deepest: false });
  assert.deepEqual(deepestHeld(chain, () => false), { anchor: null, deepest: false });
});

test("an element is in view only when it lies wholly inside it", () => {
  const view = { x: 0, y: 0, width: 100, height: 100 };
  assert.equal(inView({ x: 10, y: 10, width: 20, height: 20 }, view), true);
  assert.equal(inView({ x: 90, y: 10, width: 20, height: 20 }, view), false);
});

test("two chains are the same when they name the same anchors in order", () => {
  assert.equal(sameChain(["a", "b"], ["a", "b"]), true);
  assert.equal(sameChain(["a"], null), false);
  assert.equal(sameChain(null, null), true);
});

test("within-anchor coordinates survive a change of zoom and translation", () => {
  assert.deepEqual(fractionAt({left:10,top:20,width:80,height:40},30,50),{x:.25,y:.75});
  assert.deepEqual(fractionAt({left:-50,top:-20,width:240,height:120},10,70),{x:.25,y:.75});
  assert.equal(fractionAt({left:0,top:0,width:0,height:10},0,5),null);
  assert.equal(fractionAt({left:0,top:0,width:10,height:10},11,5),null);
});

test("a visible tip stays at its exact pixel and an outside tip points towards the person", () => {
  assert.deepEqual(pointerPlacement(2.125, 599.5, 1000, 600), {x:2.125, y:599.5, angle:null});
  assert.deepEqual(pointerPlacement(1400, 300, 1000, 600), {x:980, y:300, angle:0});
  assert.deepEqual(pointerPlacement(-2, 300, 1000, 600), {x:20, y:300, angle:180});
  assert.deepEqual(pointerPlacement(500, 600, 1000, 600), {x:500, y:580, angle:90});
  assert.deepEqual(pointerPlacement(0, 0, 0, 0), {x:0, y:0, angle:0});
});
