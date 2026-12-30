import assert from "node:assert/strict";
import { test } from "node:test";
import { pageMessage, trusted } from "../../../../maxitor-panel/src/protocol.ts";
import { SAMPLE_BASE, SAMPLE_OWNER, sampleAddress, sampleContext, sampleNavigation, sampleQuery } from "../components/design-system/sample.ts";

const choice = "panel.choice-filter";

test("the public fixture address accepts a declared pair, never a path, tenant, file or server", () => {
  const panel = sampleAddress(choice, "empty");
  assert.ok(panel);
  assert.equal(SAMPLE_BASE + panel.path, "/design-system/examples/panel.choice-filter");
  assert.equal(panel.owner, SAMPLE_OWNER);
  assert.equal(panel.code, "sample");
  assert.equal(panel.query.sample, "empty");
  for (const id of ["", "panel.unknown", "../core.tree", "panel.card?source=other", "https://other.invalid", "/w/private", "file:///data"]) {
    assert.equal(sampleAddress(id, "default"), null, id);
  }
  for (const state of ["", "unknown", "https://other.invalid", "../data", "toString"]) {
    assert.equal(sampleAddress(choice, state), null, state);
  }
  assert.ok(sampleQuery({author:"", minutes:"..2", written:"2026-04-25..", text:"handbook", paint:"author"}));
  assert.ok(sampleQuery({"erd-domains":"Orders", "events-all-start":"actions", "lifecycle-fsm-layout":"LR"}));
  for (const name of ["code", "owner", "source", "tenant", "url", "file", "graph", "erd-source", "_installation_x", "_against", "at", "At", "__proto__"]) {
    assert.equal(sampleQuery({[name]: "../data"}), false, name);
  }
  for (const bad of [null, [], "author", {author:["a"]}, {mode:"diff", from:"http://other.invalid"}]) {
    assert.equal(sampleQuery(bad), false);
  }
});

test("filter callbacks stay in one region and reset creates a clean address", () => {
  const first = sampleAddress(choice, "default")!;
  const other = sampleAddress(choice, "default")!;
  assert.notEqual(first.query, other.query);
  const updated = sampleNavigation(first, {
    type:"panel.navigate", mode:"replace", path:first.path, query:{...first.query, author:"ada"},
  })!;
  assert.equal(updated.query.author, "ada");
  assert.equal(other.query.author, undefined);
  assert.deepEqual(first, other);
  assert.deepEqual(sampleAddress(choice, "default"), other);
  const opened = sampleNavigation(updated, {type:"panel.open", owner:SAMPLE_OWNER, path:"/panel.card", query:{sample:"compare"}});
  assert.deepEqual(opened, sampleAddress("panel.card", "compare"));
});

test("a comparison keeps both points through filtering and Now returns to one moment", () => {
  const address = sampleAddress("panel.card", "compare")!;
  const context = sampleContext(address);
  assert.equal(context.at, "2026-05-01T10:00:00Z");
  assert.equal(context.against, "2026-04-01T10:00:00Z");
  const next = sampleNavigation(address, {type:"panel.navigate", path:address.path, mode:"push", query:{...address.query, change:"added"}})!;
  assert.deepEqual(sampleContext(next), context);
  const now = sampleNavigation(next, {type:"panel.now"})!;
  assert.deepEqual(sampleContext(now), {at:null, against:null, side:null, milestone:null});
  assert.equal(now.query.change, "added");
  assert.equal(now.query.mode, undefined);
  assert.equal(now.query.from, undefined);
});

test("the protocol and the sample host both limit which callbacks can change the address", () => {
  const expected = {} as Window;
  const origin = "https://demo.invalid";
  const current = sampleAddress(choice, "default")!;
  const navigate = {type:"panel.navigate", mode:"replace", path:current.path, query:current.query};
  function receive(data: unknown, source = expected, sender = origin) {
    if (!trusted({source, origin:sender} as MessageEvent, expected)) return null;
    const message = pageMessage(data);
    return message && sampleNavigation(current, message);
  }
  Object.defineProperty(globalThis, "window", {configurable:true, value:{location:{origin}}});
  try {
    assert.deepEqual(receive(navigate), current);
    assert.equal(receive(navigate, {} as Window), null);
    assert.equal(receive(navigate, expected, "https://other.invalid"), null);
    for (const bad of [
      null, {type:"panel.other"}, {type:"panel.ready", build:"test"}, {...navigate, mode:"assign"},
      {...navigate, path:"//other.invalid"}, {...navigate, path:"/panel.card"}, {...navigate, path:"/../../w/tenant"},
      {...navigate, query:{author:1}}, {...navigate, query:{...current.query, url:"https://other.invalid"}},
      {...navigate, query:{sample:"empty"}}, {...navigate, query:{...current.query, mode:"diff", from:"2026-04-01T10:00:00Z"}},
      {type:"panel.open", owner:"core", path:"/panel.card", query:{}},
      {type:"panel.open", owner:SAMPLE_OWNER, path:"/file.txt", query:{}},
      {type:"panel.open", owner:SAMPLE_OWNER, path:"/panel.card", query:{tenant:"real"}},
    ]) assert.equal(receive(bad), null, JSON.stringify(bad));
  } finally {
    Reflect.deleteProperty(globalThis, "window");
  }
});

test("the public diagram samples reproduce only the selected reads in the reviewed archive", async () => {
  await import("../scripts/check-diagram-samples.mjs");
});

async function diagram() {
  const {createDiagramReader, diagramScopes} = await import("../components/design-system/diagramFixtures.ts");
  const input = {
    version:1, instance:"r", region:"main", source:"sample", generation:0, scope:diagramScopes.map,
    revisions:{mode:"one", revision:"B"},
  } as const;
  const request = {input, kind:"overview", query:{side:"b"}} as const;
  return {createDiagramReader, input, request, signal:new AbortController().signal};
}

test("the local typed reader supplies map details and preserves comparison order", async () => {
  const {createDiagramReader, input, request, signal} = await diagram();
  const read = createDiagramReader();
  const overview = await read(request, signal);
  assert.ok(overview.areas.length);
  const area = overview.areas[0].id;
  const detail = await read({input, kind:"area", query:{side:"b", area, level:2}}, signal);
  assert.ok(detail.nodes.length);
  const changes = (before: string, after: string) => read({
    input:{...input, revisions:{mode:"diff", before, after}}, kind:"changes", query:{},
  }, signal);
  const added = (await changes("A", "B")).find(row => row.status === "added");
  assert.ok(added);
  assert.ok((await changes("B", "A")).some(row => row.id === added.id && row.status === "removed"));
});

test("diagram requests cannot supply a different source, file, revision, scope or operation", async () => {
  const {createDiagramReader, input, request, signal} = await diagram();
  const read = createDiagramReader();
  for (const bad of [
    {source:"file:///data"}, {source:"https://other.invalid"}, {source:"tenant"}, {scope:{kind:"private"}},
    {revisions:{mode:"one", revision:"../data"}},
  ]) await assert.rejects(read({...request, input:{...input, ...bad}} as typeof request, signal), Error);
  for (const bad of [{kind:"toString"}, {query:{side:"outside"}}, {query:{side:"b", file:"../data"}}]) {
    await assert.rejects(read({...request, ...bad} as typeof request, signal), Error);
  }
});

test("cancellation, retry and denial belong only to the requesting region", async () => {
  const {createDiagramReader, input, request, signal} = await diagram();
  const read = createDiagramReader();
  const second = {...request, input:{...input, region:"second"}};
  const controller = new AbortController();
  const pending = read(request, controller.signal);
  controller.abort();
  await assert.rejects(pending, {name:"AbortError"});
  await assert.rejects(read(request, controller.signal), {name:"AbortError"});
  const retry = createDiagramReader({failure:"retry"});
  await assert.rejects(retry(request, signal), Error);
  const regular = await read(second, signal);
  assert.ok(regular.areas.length);
  assert.deepEqual(await retry(request, signal), regular);
  const denied = createDiagramReader({failure:"denied"});
  await assert.rejects(denied(request, signal), {status:403});
  await assert.rejects(denied(request, signal), {status:403});
});

test("a missing or unknown diagram domain never selects the full drawing", async () => {
  const {createDiagramReader, input, signal} = await diagram();
  const {diagramScopes} = await import("../components/design-system/diagramFixtures.ts");
  const read = createDiagramReader();
  const erd = {...input, scope:diagramScopes.erd};
  const listing = await read({input:erd, kind:"domains", query:{side:"b"}}, signal);
  const names = listing.list_domains.map(domain => domain.qualname);
  const entities = (domains: string[]) => read({input:erd, kind:"entities", query:{side:"b", oneHop:true, domains}}, signal);
  assert.equal((await entities(names)).domain_slices.length, names.length);
  assert.equal((await entities([names[0]])).domain_slices.length, 1);
  for (const domains of [[], ["../file", "other"], [names[0], names[0]]]) {
    await assert.rejects(entities(domains), /Unsupported diagram sample/);
  }
  const cases = {...input, scope:diagramScopes["use-cases"]};
  await assert.rejects(read({input:cases, kind:"useCases", query:{side:"b"} as never}, signal), /Unsupported diagram sample/);
});
