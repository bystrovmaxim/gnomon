import { afterEach, expect, it, vi } from "vitest";
import { createRegion, type DiagramInput } from "gnomon-graph-viewer";
import { setActiveBase, setActiveSource } from "./client";
import { viewerReader } from "./diagramReader";
import { paramsToView, viewToParams } from "@/lib/viewUrl";

afterEach(() => {
  setActiveBase(null);
  setActiveSource(null);
  vi.unstubAllGlobals();
});

it.each([["B", "A"], ["A", "A"]])("keeps the selected order %s → %s and reserves history keys for HTTP", async (a, b) => {
  const before = "https://test.invalid/" + a;
  const after = "https://test.invalid/" + b;
  const input: DiagramInput = {
    version: 1, instance: "viewer", source: "history", region: "main", generation: 1,
    scope: { kind: "erd", qualifier: null }, revisions: { mode: "diff", before: a, after: b },
  };
  const rename = { status: "changed", differences: [{ path: ["label"], change: "changed", before: "Old", after: "New" }] };
  const fetch = vi.fn().mockResolvedValueOnce(Response.json(rename));
  vi.stubGlobal("fetch", fetch);
  setActiveBase({ source: before, key: "private" });
  setActiveSource(after);
  const region = createRegion(input, viewerReader(input));
  await expect(region.read("differences", { kind: "node", id: "retained" })).resolves.toEqual(rename);
  const [address, options] = fetch.mock.calls[0];
  const url = new URL(address, window.location.href);
  expect(url.pathname).toBe("/api/v1/compare-element");
  expect(Object.fromEntries(url.searchParams)).toMatchObject({ a: before, source: after, id: "retained" });
  expect(options.headers["X-Maxitor-History-Key"]).toBe("private");
  expect(JSON.stringify(input)).not.toContain("private");
  setActiveSource("https://test.invalid/other");
  await expect(region.read("compare", {})).rejects.toThrow();
  expect(fetch).toHaveBeenCalledTimes(1);
});

it("preserves settings on a saved link, including a filter whose change kind is absent", () => {
  const values = { rankdir: "TB", disabled_changes: ["removed"], one_hop: false };
  expect(paramsToView(new URLSearchParams(viewToParams(values))).settings).toEqual(values);
});
