import { beforeEach, describe, expect, it, vi } from "vitest";

import { createRegion } from "../contract";
import { drawingReads } from "../shared/reads";
import { createWorkspace } from "../shared/workspace";

const reads = drawingReads(createRegion({
  instance: "card", region: "detail", source: "test", generation: 1, version: 1, revisions: { mode: "one", revision: "A" },
  scope: { kind: "erd", qualifier: null },
}, vi.fn()), createWorkspace());
const loadLifecycle = vi.fn();
vi.mock("./lifecycleDiff", () => ({ loadLifecycle, loadLifecycleDiff: vi.fn(), lifecycleCounts: vi.fn(), unmarkedLifecycle: vi.fn() }));
vi.mock("./buildLifecycleFsmDotSource", () => ({ buildLifecycleFsmDotSource: () => "digraph {}" }));
vi.mock("../erd/hooks/useGraphviz", () => ({ loadGraphvizWasm: async () => ({ layout: () => '<svg width="900pt" height="90pt" viewBox="0 0 900 90"><title>x</title></svg>' }) }));

const { fittedSvg, lifecycleMiniature } = await import("./lifecycleMiniature");

describe("lifecycleMiniature", () => {
  beforeEach(() => {
    reads.miniatures.clear();
    loadLifecycle.mockReset();
    loadLifecycle.mockResolvedValue({ states: [], transitions: [] });
  });

  it("reads a lifecycle once", async () => {
    await lifecycleMiniature(reads, "a");
    await lifecycleMiniature(reads, "a");
    expect(loadLifecycle).toHaveBeenCalledTimes(1);
  });

  it("reads each lifecycle on its own", async () => {
    await lifecycleMiniature(reads, "a");
    await lifecycleMiniature(reads, "b");
    expect(loadLifecycle).toHaveBeenCalledTimes(2);
  });

  it("does not keep a failed read", async () => {
    loadLifecycle.mockRejectedValueOnce(new Error("no"));
    await expect(lifecycleMiniature(reads, "a")).rejects.toThrow();
    await expect(lifecycleMiniature(reads, "a")).resolves.toContain("<svg");
  });

  it("leaves the size to the viewBox and no native tooltip", () => {
    expect(fittedSvg('<svg width="900pt" height="90pt" viewBox="0 0 900 90"><title>x</title></svg>')).toBe('<svg viewBox="0 0 900 90"></svg>');
  });
});
