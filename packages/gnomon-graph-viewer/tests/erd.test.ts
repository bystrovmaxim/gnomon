import { afterEach, expect, it, vi } from "vitest";
import { buildDotSource, type ErdGraphPayload, type ErdGraphvizLayout } from "../src/lib/buildDotSource";
import { relationKey } from "../src/lib/erdDiff";
import { physicalDrawing, viewLayout } from "../src/lib/erdViews";
import { rowsToHide } from "../src/lib/erdCollapse";
import { indexPaint, paintDrawing } from "../src/lib/erdRepaint";
import { createLayoutClient } from "../src/lib/erdLayoutClient";
import { loadErdDomainsBundle } from "../src/lib/loadErdDomainsBundle";
import { drawingReads } from "../src/shared/reads";
import { createRegion } from "../src/contract";
import { createWorkspace } from "../src/shared/workspace";

const source = "InvitationCoreEntity";
const target = "UserCoreEntity";
const fields = ["invited_by", "accepted_user", "decided_by"];
const data: ErdGraphPayload = {
  entities: [source, target].map(id => ({
    id, label: id, domain_qualname: "OrganizationDomain", resource_ids: ["core"],
    fields: [{ name: "id", primary_key: true }, { name: "name" }, ...(id === source ? fields.map(name => ({ name })) : [])],
  })),
  relations: fields.map(source_field => ({ source, target, source_field })),
};
const layouts: ErdGraphvizLayout[] = ["gv-dot-lr", "gv-dot-tb", "gv-neato", "gv-fdp", "gv-circo"];

for (const model of ["logical", "physical"] as const) {
  it.each(layouts)(model + " %s preserves all three relationship fields", layout => {
    const shown = model === "physical" ? physicalDrawing(data.entities, data.relations) : data;
    expect(viewLayout(model, layout)).toEqual({ layout, framed: true });
    expect(new Set(shown.relations.map(relationKey)).size).toBe(3);
    const dot = buildDotSource({ ...shown, model, resource_ids: ["core"] }, layout);
    for (const field of fields) expect(dot).toContain('headlabel="' + field + '"');
    expect(rowsToHide(data.entities[0], data.relations)).toEqual(new Set([1]));
  });
}

it("repaints the existing node without starting a layout", () => {
  document.body.innerHTML = '<svg><g class="graph"><g class="node"><polygon fill="#0b0001"/></g></g></svg>';
  const svg = document.querySelector("svg")!;
  const node = svg.querySelector("polygon")!;
  const colours = new Map([["#0b0001", "#102030"]]);
  paintDrawing(svg, indexPaint(svg), colours);
  expect(node.getAttribute("fill")).toBe("#102030");
  expect(svg.querySelector("polygon")).toBe(node);
});

it.each([undefined, true])("distinguishes unknown storage from an empty physical group (%s)", async known => {
  const reader = vi.fn().mockResolvedValueOnce({ list_domains: [{ qualname: "Org", label: "Org" }] })
    .mockResolvedValueOnce({ domain_slices: [{ domain_qualname: "Org", domain_label: "Organization", list_entities: data }], resources: [], storage_known: known })
    .mockResolvedValueOnce({ list_entity_kinds: [] });
  const region = createRegion({ version: 1, region: "main", instance: "one", generation: 1, source: "test",
    revisions: { mode: "one", revision: "A" }, scope: { kind: "erd", qualifier: null } }, reader);
  const bundle = await loadErdDomainsBundle(drawingReads(region, createWorkspace()), { kind: "erd", qualifier: null }, true);
  expect(Boolean(bundle.storage_known)).toBe(Boolean(known));
  expect(reader.mock.calls.map(([request]) => request.kind)).toEqual(["domains", "entities", "kinds"]);
});

afterEach(() => vi.unstubAllGlobals());

it("rejects a worker crash and releases outstanding requests on close", async () => {
  const workers: Worker[] = [];
  vi.stubGlobal("Worker", class {
    constructor() { workers.push(this as unknown as Worker); }
    postMessage() {}
    terminate = vi.fn();
  });
  const client = createLayoutClient();
  const render = () => client.layout({ data, layout: "gv-dot-lr", paint: { source: "domain", colours: {} } });
  const first = render();
  workers[0].onerror!(new ErrorEvent("error", { message: "private" }));
  await expect(first).rejects.toThrow("worker");
  const next = render();
  client.release();
  await expect(next).rejects.toMatchObject({ name: "AbortError" });
  expect(workers[1].terminate).toHaveBeenCalledOnce();
});
