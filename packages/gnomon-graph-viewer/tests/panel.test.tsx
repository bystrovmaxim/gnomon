import { expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { DiagramSurface } from "../src/shared/diagramSurface";
import { anchorKey, createAnchors, originFor } from "../src/panel/anchors";
import { diagramLayers } from "../src/panel/tools";
import { revisionsFor, useDiagramPage } from "../src/panel/DiagramPanel";
import { createRegion, type DiagramReader, type DiagramInput, type ResultFor, type Notice } from "../src/contract";
import { selectionGesture } from "../src/shared/lifetime";
import type { Workspace } from "../src/shared/workspace";

const counts = vi.hoisted(() => vi.fn());
vi.mock("@maxitor/panel", () => ({ useCounts: counts, ChangeStepper: () => <button>Next change</button> }));
vi.mock("../src/shared/Diagram", () => ({ Diagram: () => null }));

const input: DiagramInput = {
  version: 1, instance: "frame", region: "main", generation: 0, source: "org",
  scope: { kind: "interchange_graph" }, revisions: { mode: "diff", before: "A", after: "B" },
};

it("keeps native order across reversal, Now and equal moments", () => {
  const a = { at:"B", against:"A", side:"a", milestone:null } as const;
  expect(revisionsFor(a)).toEqual({mode:"split", side:"a", before:"B", after:"A"});
  expect(revisionsFor({...a, at:"A", against:"B",side:"b"})).toEqual({mode:"split",side:"b",before:"B",after:"A"});
  expect(revisionsFor({...a,at:null,side:null})).toEqual({mode:"diff",before:"A",after:"now"});
  expect(revisionsFor({...a,at:"A",side:null})).toEqual({mode:"diff",before:"A",after:"A"});
  expect(revisionsFor({...a,at:null,against:null,side:null})).toEqual({mode:"one",revision:"now"});
});

it("registers one layer selector, one counter and at most one step handler", () => {
  const { layers, choice } = diagramLayers([{value:"map",label:"Map",scope:input.scope}], "private");
  expect(choice.value).toBe(layers.default);
  expect(layers.options).toHaveLength(1);
  const values = {added:2, removed:1, changed:0};
  const workspace = { useDiffCounts: () => values, useChangeStepping: () => ({entries:[{}]}) } as unknown as Workspace;
  const A = useDiagramPage(workspace, {mode:"split",before:"A",after:"B",side:"a"});
  const B = useDiagramPage(workspace, {mode:"split",before:"A",after:"B",side:"b"});
  expect(renderToStaticMarkup(<>{A}{B}</>)).toBe("<button>Next change</button>");
  expect(counts.mock.calls).toEqual([[null],[values]]);
});

it("keeps a selection on a failed detail and clears it only on an empty click", async () => {
  const notices: Notice[] = [];
  const reader = vi.fn().mockRejectedValue({status:502}) as DiagramReader;
  const region = createRegion(input, reader, notice => notices.push(notice));
  const gesture = selectionGesture(x => x ? {kind:"node", id:"n"} : null);
  function click(clientX: number) {
    const point = { pointerId:1, clientX, clientY:2 };
    gesture.press(point);
    const target = gesture.lift(point);
    if (target !== undefined) region.notify(target ? {kind:"selected",target} : {kind:"cleared"});
  }
  click(3);
  await expect(region.read("card", {id:"n"})).rejects.toThrow();
  click(0);
  expect(notices.map(item => item.kind)).toEqual(["selected","failure","cleared"]);
});

it("uses opaque, region-specific anchors for ordered origins, independent of geometry", async () => {
  const key = (region: string, pair: string, status: "added"|"removed"|"changed") =>
    anchorKey("erd", region, pair, "node", "n", originFor(input, status));
  const values = await Promise.all([key("main","AB","added"),key("main","AB","removed"),key("main","AB","changed"),
    key("main","BA","removed"),key("second","AB","removed")]);
  expect(new Set(values).size).toBe(5);
  expect(values[0]).toMatch(/^d:[0-9a-f]{16}:[0-9a-f]{48}$/);
  expect(await key("main","AB","added")).toBe(values[0]);
});

const geometry: Omit<DiagramSurface, "element"> = {
  toDiagram: point => point, toClient: point => point, subscribe: () => () => {},
  centreOn: vi.fn(), view: () => null, restore: vi.fn(),
};

it("distinguishes three relations between the same tables and drops a removed occurrence", async () => {
  const anchors = createAnchors();
  const fields = ["accepted_user", "decided_by", "invited_by"];
  const relations = fields.map(source_field => ({source:"Invitation", target:"User", source_field}));
  anchors.remember("B", "entities", {domain_slices:[], relations} as unknown as ResultFor<"entities">);
  const element = document.createElement("div");
  const paths = fields.map(field => {
    const path = document.createElement("g");
    path.className = "edge";
    path.setAttribute("data-erd-edge", "Invitation|entity_relation|" + field);
    path.innerHTML = "<title>Invitation-&gt;User</title>";
    element.append(path);
    return path;
  });
  const cleanup = anchors.bind({...input, scope:{kind:"erd",qualifier:"Organization"}, revisions:{mode:"one",revision:"B"}},
    { ...geometry, element });
  try {
    const expected = await Promise.all(fields.map(field =>
      anchorKey("erd","main","B","edge","Invitation|entity_relation|" + field,"own")));
    await vi.waitFor(() => expect(paths.map(path => path.getAttribute("data-room-anchor"))).toEqual(expected));
    paths[0].remove();
    expect(anchors.readCard(expected[0])).toBeNull();
  } finally { cleanup(); }
  expect(element.querySelector("[data-room-anchor]")).toBeNull();
});

it("only exposes the current WebGL viewport and moves an existing occurrence without a second copy", async () => {
  const anchors = createAnchors();
  const element = document.createElement("div");
  const records = {nodes:[{id:"id",label:"display"}],edges:[],across:[]};
  anchors.remember("B","area",records as unknown as ResultFor<"area">);
  let project!: Parameters<NonNullable<DiagramSurface["projectVisible"]>>[0];
  const stop = vi.fn();
  const cleanup = anchors.bind({...input, revisions:{mode:"one",revision:"B"}}, {
    ...geometry, element, projectVisible(update) { project = update; return stop; },
  });
  const target = {kind:"node",id:"id"} as const;
  project([{target,bounds:new DOMRect(10,30,12,12)}]);
  const circle = element.querySelector("circle")!;
  await vi.waitFor(() => expect(circle.hasAttribute("data-room-anchor")).toBe(true));
  project([{target,bounds:new DOMRect(20,40,12,12)}]);
  expect(element.querySelectorAll("circle")).toHaveLength(1);
  expect(circle.getAttribute("cx")).toBe("26");
  project([]);
  expect(element.querySelector("circle")).toBeNull();
  cleanup();
  expect(stop).toHaveBeenCalledOnce();
  expect(element.childElementCount).toBe(0);
});
