import { expect, it, vi } from "vitest";
import { createRegion, type DiagramInput } from "../src/contract";
import { areasInView, evictions } from "../src/map/areas";
import { levelAt } from "../src/lib/mapLevels";
import { drawingReads } from "../src/shared/reads";
import { createWorkspace } from "../src/shared/workspace";

const org = { id: "org", name: "Organization", x: 20, y: 30, radius: 8, colour: "#222", counts: {} };
const areas = [org, { ...org, id: "other", x: 150 }];
const input: DiagramInput = {
  version: 1, source: "history", instance: "map", region: "main", generation: 1,
  scope: { kind: "interchange_graph" }, revisions: { mode: "diff", before: "A", after: "B" },
};

it("asks for an overview first and only reads a visible area when zoomed in", async () => {
  const reader = vi.fn().mockResolvedValueOnce({ areas })
    .mockResolvedValue({ nodes: [{ id: "inv", x: 21, y: 29 }], edges: [], across: [] });
  const workspace = createWorkspace();
  const reads = drawingReads(createRegion(input, reader), workspace);
  const overview = await reads.mapOverview(vi.fn());
  expect(reader.mock.calls.map(([request]) => request.kind)).toEqual(["overview"]);
  expect(reader.mock.calls[0][0].query).toEqual({ side: "union" });
  const visible = areasInView(overview.areas, { x: 60, y: 60 }, { x: 0, y: 0 });
  expect(visible).toEqual([org]);
  expect([9000, 4000, 1200, 9000].map(levelAt)).toEqual([1, 2, 3, 1]);
  for (const level of [2, 3] as const) {
    const detail = await reads.mapArea(visible[0].id, level);
    expect(detail.nodes[0]).toMatchObject({ x: 21, y: 29 });
  }
  expect(reader.mock.calls.slice(1).map(([request]) => request.query)).toEqual([
    { area: "org", level: 2, side: "union" }, { area: "org", level: 3, side: "union" },
  ]);
});

it("keeps visible areas and evicts the least recently used hidden detail first", () => {
  const detail = { nodes: [{ id: "inv", x: 1, y: 2, type: "Entity", label: "Invitation", level: 2 }], edges: [], across: [] };
  const held = new Map([[0, { detail, usedAt: 1 }], [1, { detail, usedAt: 3 }], [2, { detail, usedAt: 2 }]]);
  expect(evictions(held, new Set([0]), 2)).toEqual([2]);
  expect(evictions(held, new Set([0]), 1)).toEqual([2, 1]);
  expect(evictions(held, new Set([0, 1, 2]), 1)).toEqual([]);
});
