import { describe, expect, it, vi } from "vitest";
import { createRegion, type DiagramInput, type DiagramReader, type Notice } from "../src/contract";

const input: DiagramInput = Object.freeze({
  version: 1, instance: "one", region: "main", source: "maxitor", generation: 7,
  scope: Object.freeze({ kind: "lifecycle_fsm", lifecycle_graph_node_id: "inv:status", host_entity_interchange_id: "inv" }),
  revisions: Object.freeze({ mode: "diff", before: "B", after: "A" }),
});

describe("one drawing region", () => {
  it("sends the ordered pair and scope unchanged and silently applies host commands", async () => {
    const read = vi.fn(async () => ({ level3_diagrams: [] }));
    const onNotice = vi.fn();
    const region = createRegion(input, read as unknown as DiagramReader, onNotice);
    await region.read("sidebar", { side: "a" });
    expect(read).toHaveBeenCalledWith({ input, kind: "sidebar", query: { side: "a" } }, expect.any(AbortSignal));
    region.apply({ kind: "selection", target: { kind: "node", id: "sent" } });
    expect(onNotice).not.toHaveBeenCalled();
    region.notify({ kind: "cleared" });
    expect(onNotice).toHaveBeenCalledWith({ kind: "cleared", input });
  });

  it("rejects missing identity, incompatible scope and unavailable revisions before reading", async () => {
    const read = vi.fn();
    expect(() => createRegion({ ...input, source: "" }, read)).toThrow("source");
    const region = createRegion({ ...input, revisions: { mode: "one", revision: "A" } }, read);
    await expect(region.read("overview", { side: "b" })).rejects.toThrow();
    await expect(region.read("sidebar", { side: "a" })).rejects.toThrow();
    await expect(region.read("compare", {})).rejects.toThrow();
    expect(read).not.toHaveBeenCalled();
  });

  it("drops late cache hits even across a remount with identical input", async () => {
    const notify = vi.fn();
    const read = vi.fn().mockResolvedValue({ level3_diagrams: [] });
    const a = createRegion(input, read, notify);
    const b = createRegion(input, read, notify);
    const late = a.read("sidebar", { side: "b" });
    a.release();
    a.release();
    expect(read.mock.calls[0][1].aborted).toBe(true);
    await expect(late).rejects.toMatchObject({ name: "AbortError" });
    await expect(b.read("sidebar", { side: "b" })).resolves.toEqual({ level3_diagrams: [] });
    a.notify({ kind: "cleared" });
    expect(notify).not.toHaveBeenCalled();
  });

  it("keeps failures local, removes sensitive values and rejects reads after denial", async () => {
    const notices: Notice[] = [];
    const read = vi.fn().mockRejectedValue({ status: 403, message: "private data" });
    const a = createRegion(input, read, (notice) => notices.push(notice));
    await expect(a.read("sidebar", { side: "b" })).rejects.toThrow("denied");
    await expect(a.read("sidebar", { side: "b" })).rejects.toThrow();
    expect(read).toHaveBeenCalledTimes(1);
    expect(notices).toEqual([expect.objectContaining({ kind: "failure", category: "denied", retry: false })]);
    expect(JSON.stringify(notices)).not.toContain("private data");
  });
});
