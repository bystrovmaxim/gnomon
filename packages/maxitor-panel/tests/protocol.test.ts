// @maxitor/panel — the panel protocol's shape checks: a known message passes, anything else is dropped.
import assert from "node:assert/strict";
import { test } from "node:test";

import { coreMessage, pageMessage } from "../src/protocol.ts";

test("every message of the page passes in its shape", () => {
  assert.ok(pageMessage({ type: "panel.ready", build: "0.8.0", shell: true, shellVersion: "0.2.0" }));
  assert.ok(pageMessage({ type: "panel.navigate", path: "/items/4f1c", query: { view: "table" }, mode: "push" }));
  assert.ok(pageMessage({ type: "panel.title", text: "Notes" }));
  assert.ok(pageMessage({ type: "panel.open", owner: "core", path: "/settings/plugins", query: {} }));
});

test("a page's message of another shape is dropped", () => {
  for (const data of [
    null,
    "panel.ready",
    { type: "panel.ready", build: "1", shell: "yes" },
    { type: "panel.ready", build: "1", shell: true, shellVersion: 2 },
    { type: "panel.navigate", path: "items", query: {}, mode: "push" },
    { type: "panel.navigate", path: "//evil.example/x", query: {}, mode: "push" },
    { type: "panel.navigate", path: "/x", query: { n: 1 }, mode: "push" },
    { type: "panel.navigate", path: "/x", query: {}, mode: "jump" },
    { type: "panel.location", path: "/x", query: {}, at: null },
    { type: "panel.unknown" },
  ]) {
    assert.equal(pageMessage(data), null, JSON.stringify(data));
  }
});

test("the core's messages pass in their shape and nothing else does", () => {
  assert.ok(coreMessage({ type: "panel.location", path: "/", query: {}, at: "2026-11-08T10:15:00.123456Z" }));
  assert.ok(coreMessage({ type: "panel.watermark", at: "2026-11-08T10:15:00.123456Z" }));
  assert.equal(coreMessage({ type: "panel.location", path: "/", query: {}, at: 7 }), null);
  assert.equal(coreMessage({ type: "panel.navigate", path: "/", query: {}, mode: "push" }), null);
});

test("a moment passes as the string it is, to the microsecond", () => {
  const at = "2026-11-08T10:15:00.123456Z";
  assert.equal(coreMessage({ type: "panel.location", path: "/", query: {}, at })?.type === "panel.location" && (coreMessage({ type: "panel.location", path: "/", query: {}, at }) as { at: string }).at, at);
});

test("a page's ready says whether it renders the shell; a page built before the shell is one without it", () => {
  assert.deepEqual(pageMessage({ type: "panel.ready", build: "1", shell: true, shellVersion: "0.2.0" }), {
    type: "panel.ready", build: "1", shell: true, shellVersion: "0.2.0",
  });
  assert.deepEqual(pageMessage({ type: "panel.ready", build: "1" }), {
    type: "panel.ready", build: "1", shell: false, shellVersion: "",
  });
});

test("Shift and an arrow pressed in the page pass as panel.keys; another key does not", () => {
  for (const key of ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"]) assert.deepEqual(pageMessage({ type: "panel.keys", key }), { type: "panel.keys", key });
  assert.equal(pageMessage({ type: "panel.keys", key: "Enter" }), null);
  assert.equal(pageMessage({ type: "panel.keys" }), null);
});

test("the context travels with panel.location; a core without it means one moment", () => {
  const at = "2026-11-08T10:15:00.123456Z";
  assert.deepEqual(coreMessage({ type: "panel.location", path: "/", query: {}, at, against: "2026-11-01T00:00:00.000000Z", side: "a", milestone: "v3" }), {
    type: "panel.location", path: "/", query: {}, at, against: "2026-11-01T00:00:00.000000Z", side: "a", milestone: "v3",
  });
  assert.deepEqual(coreMessage({ type: "panel.location", path: "/", query: {}, at }), { type: "panel.location", path: "/", query: {}, at, against: null, side: null, milestone: null });
  assert.equal(coreMessage({ type: "panel.location", path: "/", query: {}, at, side: "c" }), null);
});

test("anchors travel in chains of at most 8 anchors of at most 200 characters", () => {
  assert.ok(pageMessage({ type: "panel.pointer", chain: ["field:Account.email", "table:Account"] }));
  assert.ok(pageMessage({ type: "panel.pointer", chain: null }));
  assert.equal(pageMessage({ type: "panel.pointer", chain: Array.from({ length: 9 }, (_, index) => `n:${index}`) }), null);
  assert.equal(pageMessage({ type: "panel.choose", chain: ["x".repeat(201)] }), null);
  assert.equal(pageMessage({ type: "panel.choose", chain: [] }), null);
  assert.ok(coreMessage({ type: "panel.mark", chain: null }));
  assert.ok(coreMessage({ type: "panel.bring", chain: ["row:acc-06213"] }));
  assert.equal(coreMessage({ type: "panel.bring", chain: null }), null);
  assert.ok(coreMessage({ type: "panel.step", delta: -1 }));
  assert.equal(coreMessage({ type: "panel.step", delta: 2 }), null);
});

test("panel.shown names an anchor of its chain; the counts are whole numbers", () => {
  const chain = ["field:Account.email", "table:Account"];
  assert.ok(pageMessage({ type: "panel.shown", chain, anchor: "table:Account", held: false, hidden: false, brought: false }));
  assert.equal(pageMessage({ type: "panel.shown", chain, anchor: "table:Other", held: false, hidden: false, brought: false }), null);
  assert.ok(pageMessage({ type: "panel.counts", added: 2, removed: 1, changed: 0 }));
  assert.equal(pageMessage({ type: "panel.counts", added: -1, removed: 1, changed: 0 }), null);
});

test("a page asks for now with panel.now and nothing else", () => {
  assert.deepEqual(pageMessage({ type: "panel.now", at: "2026-11-01T00:00:00.000000Z" }), { type: "panel.now" });
});

test("camera messages carry a bounded centre and zoom in one rendered scope", () => {
  const observation = {type: "panel.camera", scope: "left", personal: true, frame: {x: -20, y: 50, zoom: 0.5}};
  assert.deepEqual(pageMessage(observation), observation);
  const apply = {type: "panel.applyCamera", scope: "right", frame: observation.frame};
  assert.deepEqual(coreMessage(apply), apply);
  const withViewport = {...observation.frame, viewport: {width: 1085, height: 796}};
  assert.deepEqual(pageMessage({...observation, frame: withViewport})?.type, observation.type);
  assert.deepEqual(coreMessage({...apply, frame: withViewport}), {...apply, frame: withViewport});
  const exact = {...withViewport, origin:{x:-51.125, y:37.75}};
  assert.deepEqual(coreMessage({...apply, frame:exact}), {...apply, frame:exact});
  for (const origin of [null, {x:1}, {x:1, y:Infinity}, {x:"1", y:2}, {x:1e9, y:0}]) {
    assert.equal(pageMessage({...observation, frame:{...withViewport, origin}}), null);
    assert.equal(coreMessage({...apply, frame:{...withViewport, origin}}), null);
  }
  for (const viewport of [{width: 0, height: 1}, {width: 1, height: -1}, {width: 1}, {width: Infinity, height: 1}]) {
    assert.equal(pageMessage({...observation, frame: {...observation.frame, viewport}}), null);
  }
  for (const frame of [{x: Infinity, y: 2, zoom: 1}, {x: 0, y: 0, zoom: 0}, {x: 0, y: 0, zoom: 4.01}, {x: 0, y: "0", zoom: 2}]) {
    assert.equal(pageMessage({...observation, frame}), null);
    assert.equal(coreMessage({...apply, frame}), null);
  }
});

test("shared cards carry only the bounded local identity or a close event", () => {
  const card = {anchor:"users:123", kind:"tooltip"};
  for (const [parse, type] of [[pageMessage, "panel.card"], [coreMessage, "panel.leaderCard"]] as const) {
    assert.deepEqual(parse({type, scope:"b", card:{...card,title:"local only"}}), {type, scope:"b", card});
    assert.deepEqual(parse({type, scope:"a", card:null}), {type, scope:"a", card:null});
    for (const invalid of [{...card, anchor:""}, {...card, anchor:"x".repeat(201)}, {...card, kind:"html"}]) {
      assert.equal(parse({type, scope:"one", card:invalid}), null);
    }
  }
});

test("only background pointers can use negative scene coordinates", () => {
  const sample = (anchor: string, x: number) => ({type:"panel.motion", scope:"one", point:{anchor,x,y:0.5}});
  const point = sample("canvas:background", -240);
  assert.deepEqual(pageMessage(point), point);
  assert.equal(pageMessage(sample("users:123", -240)), null);
  assert.equal(pageMessage(sample("canvas:background", Infinity)), null);
});

test("a shared dialog publishes its identity and discards form values", () => {
  const card = {anchor:"dialog:invite", kind:"dialog"};
  const event = {type:"panel.card", scope:"one", card};
  assert.deepEqual(pageMessage({...event, card:{...card, email:"private@example.test"}}), event);
});

test("form previews preserve ordinary values and omit password and one-time code fields", () => {
  const card = {anchor:"dialog:invite", kind:"dialog", fields:{email:"demo@example.test",jobTitle:"",administrator:false}};
  const event = {type:"panel.card", scope:"one", card};
  const sensitive = "must not be relayed";
  assert.deepEqual(pageMessage({...event, card:{...card, fields:{...card.fields,
    password:sensitive, oneTimeCode:"123456", verificationCode:"654321"}}}), event);
  assert.deepEqual(pageMessage({...event, card:{anchor:"dialog:methods", kind:"dialog", fields:card.fields}}),
    {...event, card:{anchor:"dialog:methods", kind:"dialog"}});
});

test("panel controls use bounded local pixels and records retain their fractional coordinates", () => {
  const point = {anchor:"panel:viewport", x:340.5, y:28};
  const event = {type:"panel.motion", scope:"one", point};
  assert.deepEqual(pageMessage(event), event);
  for (const change of [{x:-1}, {y:100001}, {x:NaN}, {anchor:"users:2"}]) {
    assert.equal(pageMessage({...event, point:{...point, ...change}}), null);
  }
});

test("only the core supplies a local dialog with passive inputs and a single focus offset", () => {
  const field = {label:"Package URL", value:"pkg:github/", focusScroll:[61, 0]};
  const card = {anchor:"dialog:install", kind:"dialog"};
  const event = {type:"panel.leaderCard", scope:"one", card, inputs:[field]};
  assert.deepEqual(coreMessage(event), event);
  assert.deepEqual(pageMessage({...event, type:"panel.card"}), {type:"panel.card", scope:"one", card});
  for (const c of [null, {...card, kind:"tooltip"}]) assert.equal(coreMessage({...event, card:c}), null);
  for (const inputs of [
    [field, field], [{...field, value:"a".repeat(10001)}], [{...field, label:"x".repeat(161)}],
    [{...field, value:false}], Array(33).fill({label:"First", value:""}),
    ...[[0], [1, 2, 3], [0, Infinity], [1000001, 0], ["4", 0]].map(focusScroll => [{...field, focusScroll}]),
  ]) assert.equal(coreMessage({...event, inputs}), null);
});

test("a passive click requires a point and expires within the ERD animation", () => {
  const point = {anchor:"users:1", x:0.25, y:0.5};
  const row = {id:"1", name:"Anna", seq:1, point, ttl:700, click:true};
  const batch = {type:"panel.peers", scope:"one", enabled:true, reset:false, rows:[row]};
  assert.deepEqual(coreMessage(batch), batch);
  for (const change of [{click:"yes"}, {click:1}, {ttl:701}, {ttl:0}, {point:null}, {point:{...point, x:1.01}}]) {
    assert.equal(coreMessage({...batch, rows:[{...row, ...change}]}), null);
  }
});


test("panel.notify accepts a short plain message and never accepts a sender or an action", () => {
  const send = (text: unknown) => pageMessage({type:"panel.notify", text});
  assert.deepEqual(send("  Draft   saved.  "), {type:"panel.notify", text:"Draft saved"});
  assert.deepEqual(send("Proceed?"), {type:"panel.notify", text:"Proceed?"});
  assert.deepEqual(send("Saving..."), {type:"panel.notify", text:"Saving..."});
  assert.ok(send("🌲".repeat(240)));
  for (const text of ["", ".", "   ", "a".repeat(241), "break\u0000", "fake\u202e", {}, 3, null]) {
    assert.equal(send(text), null);
  }
  for (const field of ["owner", "person", "action", "html", "dismiss", "id", "duration"]) {
    assert.equal(pageMessage({type:"panel.notify", text:"Hello", [field]:"core"}), null);
  }
  assert.equal(coreMessage({type:"panel.notify", text:"Hello"}), null);
});

test("only an owner-relative unavailable page and explicit item scope pass", () => {
  const notice = {type: "panel.pageUnavailable", path: "/items/7", scope: {item_id: "7"}};
  assert.deepEqual(pageMessage(notice), notice);
  for (const changed of [{scope: null}, {scope: {id: 7}}, {path: "//other"}, {path: "/../other"}, {path: "/items?query"}]) {
    assert.equal(pageMessage({...notice, ...changed}), null);
  }
});
