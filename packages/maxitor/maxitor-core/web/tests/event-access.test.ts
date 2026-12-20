import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {TabPresence, type Presence} from "../lib/presence.ts";
import {canApprove, grantScope, coverageLabel} from "../lib/eventAccess.ts";

test("each writer keeps its own rules, grouped names and exact coverage starts", async () => {
  const { groupSubscriptions, ruleStatus } = await import("../lib/eventAccess.ts");
  const base = {
    writer:"org.stock", ordinal:1, optional:true, status:"active", reason:"", receiver:"/events",
    events:["Created"], channels:["business"], levels:["info"], future:false, sensitive:false,
    matches:["Created/business/info"], starts:{"Created/business/info":"2026-01-01T10:00:00Z"},
  };
  const together = {...base, ordinal:0, status:"incompatible", events:["Created","Cancelled"], matches:[], starts:{},
    reason:"events: no public offer for Cancelled"};
  const core = {...base, writer:"core", ordinal:2, optional:false};
  const groups = groupSubscriptions([together, core, base]);
  assert.deepEqual(groups.get("org.stock"), [together, base]);
  assert.deepEqual(groups.get("core"), [core]);
  assert.match(ruleStatus(together), /Cancelled/);
  assert.equal(ruleStatus(base), "Active");
  assert.doesNotMatch(ruleStatus({...together,reason:"http://token@private"}), /private|token/);
  assert.match(ruleStatus({...base,status:"pending",reason:"missing"}), /verif/i);
  const states = ["disabled","missing","approval","version","unavailable"].map(reason =>
    ruleStatus({...base,status:"inactive",reason}));
  assert.equal(new Set(states).size, states.length);
  const access = readFileSync(new URL("../components/JournalAccess.tsx", import.meta.url), "utf8");
  assert.match(access, /groupSubscriptions/);
  assert.match(access, /rule\.starts/);
  assert.match(access, /rule\.sensitive/);
  assert.match(access, /rule\.future/);
});

test("approval starts unchecked, requires the reviewed digest and covers all future writers",()=>{
  assert.equal(canApprove(false, "a", "a"),false);
  assert.equal(canApprove(true, "a", "b"),false);
  assert.equal(canApprove(true, "a", "a"),true);
  assert.match(grantScope,/future/i);
  assert.match(grantScope,/security/i);
  assert.match(grantScope,/all fields sent by plugins/i);
});

test("gaps are explicit, cancellation is local and access checks own all frame state", () => {
  assert.match(coverageLabel(false), /No event support/);
  assert.doesNotMatch(coverageLabel(true), /No event support/);
  const controls = readFileSync(new URL("../components/JournalAccess.tsx", import.meta.url), "utf8");
  assert.match(controls, /useState\(""\)/);
  assert.match(controls, /onClick=\{onClose\}>Cancel/);
  assert.match(controls, /disabled=\{blocked \|\| !consent\}/);
  const frame = readFileSync(new URL("../components/frame/Frame.tsx", import.meta.url), "utf8");
  assert.match(frame, /presence.checkingAccess.*!presence.journalReadable/);
  assert.match(frame, /<FrameView key=\{presence.accessRevision/);
  for (const setter of ["setTitle", "setHistory", "setChanges", "setCounts", "setMilestones"]) {
    assert.ok(frame.indexOf(setter) > frame.indexOf("function FrameView("));
  }
  assert.doesNotMatch(frame, /window.location.reload\(\)/);
});

for (const mode of ["regular", "follow", "attached page", "revoked", "failed capture"]) {
  const attached = !["regular", "follow"].includes(mode);
  const following = mode === "follow";
  test("permission changes discard cards and preserve the correct destination in " + mode, async t => {
    const sockets: Socket[] = [];
    class Socket {
      static OPEN = 1;
      readyState = 1;
      onmessage?: (event: {data: string}) => void;
      onclose?: (event: {code: number}) => void;
      constructor() { sockets.push(this); }
      send() {}
      close() {}
      receive(data: object) { this.onmessage?.({data: JSON.stringify(data)}); }
    }
    t.mock.timers.enable({apis: ["setTimeout"]});
    const globals = globalThis as unknown as Record<string, unknown>;
    const previous = new Map(["window", "WebSocket", "fetch", "document"].map(k => [k, globals[k]]));
    Object.assign(globals, {window: {location: {href:"https://example.org/w/pines"}}, WebSocket: Socket, document: {hidden:false},
      fetch: async () => ({ok:true, json:async () => ({binding:"tab"})})});
    t.after(() => { for (const [k,v] of previous) v === undefined ? delete globals[k] : globals[k] = v; });
    const states: Presence[] = [];
    const destinations: string[] = [];
    const rechecked: string[] = [];
    const captured: string[] = [];
    const tab = new TabPresence("pines", state => states.push(state), {
      context: () => {}, lost: () => {}, go: page => destinations.push(page),
      recheck: page => { rechecked.push(page); },
      canRecover: () => mode !== "regular",
      preserveDrafts: binding => {
        captured.push(binding + (states.at(-1)?.checkingAccess ? "-late" : ""));
        if (mode === "failed capture") throw new Error("uncloneable private field");
      },
    });
    tab.navigate(attached ? "/reports/items/27" : "/event_log");
    if (!attached) assert.equal(states.at(-1)?.checkingAccess, true);
    await tab.connect();
    const frame = {type:"follow_state", view:1, revision:1, leader:following ? "Alice" : null, readable:true};
    const a = sockets[0];
    a.receive({type:"attached", follow:1});
    a.receive({...frame, cards:{left:"old card"}});
    assert.equal(states.at(-1)?.journalReadable, !attached);
    const old = states.at(-1)?.accessRevision;
    a.onclose?.({code:mode === "revoked" ? 4403 : 4411});
    assert.deepEqual(captured, attached && mode !== "revoked" ? ["tab"] : []);
    assert.equal(states.at(-1)?.checkingAccess, true);
    assert.deepEqual(states.at(-1)?.cards, {});
    if (mode === "revoked") {
      t.mock.timers.tick(1000);
      assert.equal(sockets.length, 1);
      tab.stop();
      return;
    }
    t.mock.timers.tick(1000);
    const b = sockets[1];
    b.receive({type:"attached", follow:1});
    b.receive({...frame, readable:false});
    if (attached) {
      await Promise.resolve();
      assert.deepEqual(rechecked, ["/reports/items/27"]);
      assert.deepEqual(destinations, []);
      assert.equal(states.at(-1)?.checkingAccess, false);
      assert.deepEqual(states.at(-1)?.cards, {});
      tab.stop();
      return;
    }
    assert.deepEqual(destinations, ["/"]);
    assert.equal(states.at(-1)?.journalReadable, false);
    b.receive(frame);
    assert.equal(states.at(-1)?.journalReadable, true);
    assert.notEqual(states.at(-1)?.accessRevision, old);
    a.receive({...frame, revision:8, cards:{left:"late secret"}});
    assert.deepEqual(states.at(-1)?.cards, {});
    b.onclose?.({code:1006});
    assert.equal(states.at(-1)?.journalReadable, false);
    tab.stop();
  });
}

test("journal review shows named sources and keeps release identifiers in the single plugin description", async () => {
  const { sourceName } = await import("../lib/eventAccess.ts");
  const titles = new Map([["io.github.bystrovmaxim.notes", "Notes"]]);
  assert.equal(sourceName("core", titles), "Maxitor");
  assert.equal(sourceName("io.github.bystrovmaxim.notes", titles), "Notes");
  assert.equal(sourceName("io.acme.unknown", titles), "io.acme.unknown");
  assert.equal(coverageLabel(false), "No event support");
  assert.equal(coverageLabel(true), "Sends events");
  const access = readFileSync(new URL("../components/JournalAccess.tsx", import.meta.url), "utf8");
  assert.doesNotMatch(access, /SHA-256|Current coverage|Events extension ·/);
  assert.match(access, /<Coverage sources=\{plan\.sources\}/);
  const page = readFileSync(new URL("../components/PluginsPage.tsx", import.meta.url), "utf8");
  assert.doesNotMatch(page + access, /plugin-technical|<summary>/);
  assert.match(page, /SHA-256/);
  assert.match(access, /Receiver/);
  assert.doesNotMatch(page, /\{row\.purl\}|\{details\.purl\}.*<\/span>/);
});
