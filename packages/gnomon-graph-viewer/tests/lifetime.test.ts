import { expect, it, vi } from "vitest";
import { createRegion, type DiagramInput, type DiagramReader } from "../src/contract";
import { lifetime, selectionGesture } from "../src/shared/lifetime";

const input: DiagramInput = { version: 1, instance: "frame", region: "left", generation: 1, source: "private",
  scope: { kind: "events_all" }, revisions: { mode: "one", revision: "now" } };

it("discards an obsolete layout and a cached read from a closed generation", async () => {
  const previous = lifetime();
  const layout = previous.finish(Promise.resolve("old layout"));
  previous.release();
  await expect(layout).rejects.toMatchObject({ name: "AbortError" });
  const old = createRegion(input, vi.fn().mockResolvedValue("old") as DiagramReader);
  const read = old.read("sidebar", {side:"b"});
  old.release();
  const next = createRegion({ ...input, generation: 2 }, vi.fn().mockResolvedValue("new") as DiagramReader);
  await expect(read).rejects.toMatchObject({name:"AbortError"});
  expect(await next.read("sidebar", {side:"b"})).toBe("new");
});

it("cancels pending work on revocation, without closing a sibling", async () => {
  let resolve!: (value: string) => void;
  const pending = new Promise<string>(finish => { resolve = finish; });
  const reader = vi.fn().mockReturnValueOnce(pending).mockRejectedValueOnce({status:403});
  const scoped = createRegion(input, reader as DiagramReader);
  const sibling = createRegion({ ...input, region: "right" }, reader as DiagramReader);
  const card = scoped.read("card", { id: "shared" });
  await expect(scoped.read("events", {side:"b"})).rejects.toThrow("denied");
  resolve("secret");
  await expect(card).rejects.toMatchObject({name:"AbortError"});
  expect(sibling.signal.aborted).toBe(false);
  scoped.release();
  sibling.release();
});

it("requires the same semantic hit on press and release, even under capture", () => {
  const sample = { pointerId: 1, clientX: 20, clientY: 9 };
  let id = "one";
  const gesture = selectionGesture(() => ({kind:"node", id}));
  gesture.press(sample);
  id = "two";
  expect(gesture.lift(sample)).toBeUndefined();
  for (const change of [{clientX:24}, {pointerId:2}]) {
    gesture.press(sample);
    gesture.move({...sample, ...change});
    expect(gesture.lift(sample)).toBeUndefined();
  }
  gesture.press(sample);
  gesture.cancel();
  expect(gesture.lift(sample)).toBeUndefined();
});
