import assert from "node:assert/strict";
import { test } from "node:test";
import { Notifications } from "../lib/notifications.ts";
import { initialPresence, TabPresence, type Presence } from "../lib/presence.ts";

test("two tabs bind independently; only explicit activity selects a tab; a reconnect reuses its binding", async (t) => {
  let issued = 0;
  const sockets: Socket[] = [];
  class Socket {
    static OPEN = 1;
    readyState = 1;
    onmessage?: (event: {data: string}) => void;
    onclose?: (event: {code: number}) => void;
    bufferedAmount = 0;
    sent: Array<Record<string, unknown>> = [];
    constructor() { sockets.push(this); }
    send(data: string) { this.sent.push(JSON.parse(data)); }
    receive(data: object) { this.onmessage?.({data: JSON.stringify(data)}); }
    close() { this.onclose?.({code: 1000}); }
    handshake() { this.receive({type: "ready", version: 1}); this.receive({type: "attached"}); }
  }
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const globals = globalThis as unknown as Record<string, unknown>;
  const previous = new Map(["window", "WebSocket", "fetch", "document"].map(k => [k, globals[k]]));
  Object.assign(globals, {window: {location: {href:"https://example.org/w/pines"}}, WebSocket: Socket, document: {hidden:false},
    fetch: async () => ({ok:true, json:async () => ({binding: String(++issued)})})});
  t.after(() => { for (const [key, value] of previous) { if (value === undefined) delete globals[key]; else globals[key] = value; } });
  const updates: Presence[] = [];
  const moves: string[][] = [];
  const pointerBatches: Array<{reset:boolean; rows:Array<{point:unknown}>}> = [];
  const modes: boolean[] = [];
  const preserved: string[] = [];
  const notifications = new Notifications("pines", "b");
  const first = new TabPresence("pines", state => updates.push(state), {
    notify: notifications.follow,
    go: (page, query) => { moves.push([page, query]); },
    pointers: batch => pointerBatches.push(batch),
    preserveDrafts: binding => preserved.push(binding),
    context: (_binding, _revision, locked) => { modes.push(locked); },
    lost: () => {},
  });
  const second = new TabPresence("pines", () => {});
  await Promise.all([first.connect(), second.connect()]);
  const [a,b] = sockets;
  a.handshake(); b.handshake();
  assert.notEqual(a.sent[0].binding,b.sent[0].binding);
  first.navigate("/notes"); first.activity();
  assert.deepEqual(a.sent.slice(-2).map(m => m.active), [false,true]);
  const row = {id:"anna",name:"Anna",followers:0,away:false};
  const chunk = {type:"snapshot",version:1,view:1,revision:8,chunk:0,complete:false,people:[row],removed:[]};
  a.receive(chunk);
  assert.equal(updates.at(-1)?.people.length,0);
  a.receive({...chunk, chunk:1, complete:true,people:[]});
  assert.deepEqual(updates.at(-1)?.people,[row]);
  assert.equal(updates.at(-1)?.accessRevision, initialPresence.accessRevision, "the first snapshot reset the open frame");
  first.navigate("/");
  a.receive({...chunk,complete:true});
  assert.deepEqual(updates.at(-1)?.people,[]);
  a.onclose?.({code:4429});
  assert.equal(updates.at(-1)?.unavailable,true);
  t.mock.timers.tick(1000);
  const c = sockets[2];
  c.handshake();
  assert.equal(c.sent[0].binding,a.sent[0].binding);
  assert.equal(c.sent[1].active,false);
  c.receive({...chunk,view:2,revision:0,complete:true});
  assert.equal(updates.at(-1)?.unavailable,false);
  assert.equal(c.sent[1].collaboration, undefined);
  assert.equal(updates.at(-1)?.followSupported, false);
  c.receive({type: "attached", follow: 1});
  assert.equal(c.sent.at(-1)?.collaboration, true);
  first.command("anna");
  const request = c.sent.at(-1)!;
  assert.equal(modes.at(-1), true);
  c.receive({type: "follow_result", status: "ok", request_id: request.request_id, revision: 3});
  const state = {type: "follow_state", view: 2, self: "boris", revision: 3, mode_revision: 1, leader: "Anna", blocked: false};
  c.receive({...state, revision: 2, destination: ["/private", ""]});
  c.receive({...state, destination: ["/notes", "mode=diff&from=yesterday"]});
  assert.deepEqual(moves, [["/notes", "mode=diff&from=yesterday"]]);
  assert.equal(modes.at(-1), true);
  assert.equal(updates.at(-1)?.leader, "Anna");
  assert.equal(updates.at(-1)?.followSupported, true);
  const scene = {x:20, y:40, zoom:2};
  first.observeCamera("a", scene, true);
  t.mock.timers.tick(80);
  assert.equal(updates.at(-1)?.detached, true);
  assert.equal(c.sent.at(-1)?.active, true);
  assert.equal(c.sent.at(-1)?.cameras, undefined);
  c.receive({...state, cameras:{a:scene}});
  assert.equal(updates.at(-1)?.detached, true);
  first.returnToCamera();
  assert.equal(updates.at(-1)?.detached, false);
  assert.deepEqual(updates.at(-1)?.cameras, {a:scene});
  first.command("anna");
  c.receive({type: "follow_result", status: "stale", request_id: c.sent.at(-1)!.request_id, revision: 4});
  assert.equal(updates.at(-1)?.error, "The group changed. Try again.");
  first.navigate("/notes");
  assert.equal(updates.at(-1)?.error, "");
  c.receive({type:"attached", follow:1, take_lead:1});
  const handover = {...state, view:3, revision:5, mode_revision:3, handover_revision:5,
    handover_leader:"Anna", cooldown_ms:3000, can_take_lead:true};
  c.receive(handover);
  c.receive(handover);
  assert.deepEqual(preserved, [a.sent[0].binding]);
  assert.deepEqual(notifications.snapshot().map(item => item.kind), ["handover"]);
  assert.equal(updates.at(-1)?.canTakeLead, true);
  c.receive({...handover, revision:4, mode_revision:2, leader:null});
  assert.equal(updates.at(-1)?.leader, "Anna");
  c.receive({...handover, cooldown_ms:0});
  first.takeLead();
  assert.equal(c.sent.at(-1)?.type, "take_lead");
  assert.equal(c.sent.at(-1)?.revision, 5);
  assert(!("target" in c.sent.at(-1)!));
  c.receive({...handover, pointer_epoch:8, revision:6});
  const point = {anchor:"users:alice",x:0.25,y:0.75};
  first.motion("a", point);
  first.motion("b", point);
  first.motion("a", null); // Late leave from the previous pane.
  assert.equal(c.sent.filter(m => m.type === "pointer").length,1);
  t.mock.timers.tick(51);
  assert.deepEqual(c.sent.at(-1)?.point,{...point,pane:"b"});
  c.receive({type:"pointers",epoch:8,view:3,rows:[{id:"alice",seq:1,point}]});
  assert.equal(pointerBatches.at(-1)?.rows.length,1);
  c.receive({type:"pointer_reset",epoch:9,view:3});
  c.receive({type:"pointers",epoch:8,view:3,rows:[{id:"alice",seq:2,point}]});
  assert.deepEqual(pointerBatches.at(-1),{reset:true,rows:[]});
  c.receive({...handover,pointer_epoch:8,revision:6});
  first.motion("one",point);
  assert.equal(c.sent.filter(m => m.type === "pointer").length,2);
  const self = {...row, id:"boris", name:"Boris"};
  const snapshot = {...chunk, view:3, revision:9, complete:true};
  c.receive({...snapshot, people:[self, row]});
  assert.deepEqual(updates.at(-1)?.people, [row]);
  c.receive({...snapshot, people:[{...self, followers:1}, row]});
  assert.deepEqual(updates.at(-1)?.people.map(person => person.id), ["boris", "anna"]);
  c.receive({type:"follower_joined", name:"Carol"});
  c.receive({type:"follower_joined", name:"David"});
  t.mock.timers.tick(60000);
  c.receive({type:"follower_joined", name:"Carol"});
  const notices = notifications.snapshot();
  assert.deepEqual(notices.map(item => item.kind === "panel" ? item.text : item.name), ["Anna", "Carol", "David"]);
  notifications.dismiss(notices[1].id);
  c.receive({...snapshot, people:[self, row]});
  assert.deepEqual(updates.at(-1)?.people, [row]);
  assert.deepEqual(notifications.snapshot(), [notices[0], notices[2]]);
  // Older relays still receive control values. A measured layout needs an explicit capability.
  const layout = {version:1 as const, boxes:[{kind:"dialog" as const, rect:[0,0,320,80] as [number,number,number,number]}], paints:[]};
  const form = {kind:"dialog" as const, title:"New", actions:[], fields:[]};
  const lastPreview = () => JSON.parse(atob(String(c.sent.filter(message => message.type === "preview").at(-1)?.data)));
  c.receive({type:"attached", follow:1, preview:1});
  c.receive({...handover, revision:12, leader:null, share_camera:true});
  first.observePreview("one", {...form, layout});
  assert.deepEqual(lastPreview(), {one:form});
  t.mock.timers.tick(50);
  c.receive({type:"attached", follow:1, preview:1, windows:1});
  c.receive({...handover, revision:13, leader:null, share_camera:true});
  first.observePreview("one", {...form, layout});
  assert.deepEqual(lastPreview(), {one:{...form, layout}});
  t.mock.timers.tick(50);
  first.observePreview("one", {...form, layout:{...layout, paints:[{color:"x".repeat(76800)}]}});
  assert.deepEqual(lastPreview(), {one:form});
  first.observePreview("one", null);
  assert.deepEqual(lastPreview(), {});
  const input = {kind:"text" as const, label:"Package URL", value:"pkg:github/"};
  const active = {...form, kind:"fields" as const, fields:[{...input, focusScroll:[61, 0] as [number, number]}]};
  t.mock.timers.tick(50);
  first.observePreview("one", active);
  assert.deepEqual(lastPreview(), {one:{...active, fields:[input]}});
  t.mock.timers.tick(50);
  c.receive({type:"attached", follow:1, preview:1, windows:1, focus_scroll:1});
  c.receive({...handover, revision:14, leader:null, share_camera:true});
  first.observePreview("one", active);
  assert.deepEqual(lastPreview(), {one:active});
  const latestView = () => c.sent.filter(message => message.type === "view").at(-1)!;
  const branches = Array.from({length:128}, (_, i) => i.toString(16).padStart(24, "0"));
  const focus = {selection:"users:" + "x".repeat(190), legend:true};
  first.observeFocus("a", focus);
  first.observeFocus("b", focus);
  first.observeShell({tree:{collapsed:false, branches}});
  assert.deepEqual(latestView().shell, {});
  first.motion("a", point, true);
  assert(!c.sent.some(frame => frame.click));
  c.receive({type:"attached", follow:1, preview:1, attention:1});
  c.receive({...handover, revision:15, leader:null, share_camera:true, pointer_epoch:12});
  first.observeShell({tree:{collapsed:true, branches}});
  const viewFrame = latestView();
  const shared = viewFrame.shell as {tree:{collapsed:boolean; branches:string[]}, panels:unknown};
  assert(Buffer.byteLength(JSON.stringify(viewFrame)) <= 4096);
  assert.deepEqual(shared.panels, {a:focus, b:focus});
  assert.equal(shared.tree.collapsed, true);
  assert(shared.tree.branches.length > 0);
  assert.deepEqual(shared.tree.branches, branches.slice(-shared.tree.branches.length));
  first.motion("a", point, true);
  assert.equal(c.sent.at(-1)?.click, true);
  c.receive({type:"pointers",epoch:12,view:3,clock_ms:-1000,rows:[{id:"alice",seq:4,click:true,ttl:700,point}]});
  assert.deepEqual(pointerBatches.at(-1), {reset:false, rows:[]});
  first.observeFocus("a", null);
  assert.deepEqual((latestView().shell as {panels:unknown}).panels, {b:focus});
  first.stop(); second.stop();
});

test("only a reload can consume a recent participating tab and the server decides its mode", async t => {
  const sockets: Socket[] = [];
  class Socket {
    static OPEN = 1;
    readyState = 1;
    sent: Array<Record<string, unknown>> = [];
    onmessage?: (event: {data:string}) => void;
    onclose?: (event: {code:number}) => void;
    constructor() { sockets.push(this); }
    send(data: string) { this.sent.push(JSON.parse(data)); }
    receive(message: object) { this.onmessage?.({data:JSON.stringify(message)}); }
    close() { this.onclose?.({code:1000}); }
    attach() {
      this.receive({type:"ready", version:1});
      this.receive({type:"attached", follow:1, pointers:1, preview:1});
      return this.sent[0].binding;
    }
  }
  const storage = new Map<string, string>();
  const globals = globalThis as unknown as Record<string, unknown>;
  const previous = new Map(["window","WebSocket","fetch","sessionStorage"].map(k => [k, globals[k]]));
  let issued = 0;
  let navigation = "navigate";
  t.mock.timers.enable({apis:["Date", "setTimeout"], now:1000});
  t.mock.method(performance, "getEntriesByType", () => [{type:navigation}]);
  Object.assign(globals, {
    window:{location:{href:"https://example.org/w/pines"}}, WebSocket:Socket,
    sessionStorage:{
      getItem:(k:string) => storage.get(k) ?? null,
      removeItem:(k:string) => storage.delete(k),
      setItem:(k:string,v:string) => storage.set(k,v),
    },
    fetch:async () => ({ok:true, json:async () => ({binding:(++issued).toString(16).padStart(96,"0")})}),
  });
  t.after(() => {
    for (const [key, value] of previous) {
      if (value === undefined) delete globals[key];
      else globals[key] = value;
    }
  });
  const modes: boolean[] = [];
  const states: Presence[] = [];
  const tab = (code = "pines", user = "boris") => new TabPresence(code, value => states.push(value), {
    context: (_binding, _revision, locked) => modes.push(locked), go: () => {}, lost: () => {},
  }, user);
  const first = tab();
  await first.connect();
  const binding = sockets[0].attach();
  const view = {type:"follow_state", view:0, revision:1, mode_revision:1, self:"boris", leader:"Anna", leader_id:"a"};
  sockets[0].receive(view);
  assert.equal(storage.size, 0, "A duplicate of the running tab must never inherit its binding");
  first.prepareReload();
  first.stop();
  const saved = [...storage];
  assert.equal(saved.length, 1);
  assert(!saved[0][1].includes("Anna"));
  navigation = "reload";
  modes.length = 0;
  const probe = tab();
  const mounting = probe.connect();
  probe.stop();
  await mounting;
  const resumed = tab();
  await resumed.connect();
  assert.deepEqual(modes, [true]);
  assert.equal(storage.size, 0);
  assert.equal(sockets[1].attach(), binding);
  assert.equal(issued, 1);
  sockets[1].receive(view);
  assert.equal(states.at(-1)?.leader, "Anna");
  assert(!sockets[1].sent.some(frame => frame.type === "follow"));
  sockets[1].receive({...view, leader:null, revision:2, mode_revision:2});
  assert.equal(modes.at(-1), false);
  assert.equal(states.at(-1)?.error, "", "Ending a live link is silent");
  resumed.prepareReload();
  resumed.stop();
  assert.equal(storage.size, 0, "Stop leaves no pending link");

  const restore = () => storage.set(...saved[0]);
  for (const [how, code, user] of [
    ["navigate", "pines", "boris"], ["back_forward", "pines", "boris"],
    ["reload", "forest", "boris"], ["reload", "pines", "alice"],
  ]) {
    restore();
    navigation = how;
    const other = tab(code, user);
    await other.connect();
    assert.notEqual(sockets.at(-1)!.attach(), binding);
    assert.equal(storage.size, 0);
    other.stop();
  }
  navigation = "reload";
  restore();
  const changed = tab();
  await changed.connect();
  const rejected = sockets.at(-1)!;
  assert.equal(rejected.attach(), binding);
  rejected.onclose?.({code:4409});
  t.mock.timers.tick(1000);
  await new Promise(resolve => setImmediate(resolve));
  const replacement = sockets.at(-1)!;
  assert.notEqual(replacement.attach(), binding);
  assert.equal(modes.at(-1), true);
  replacement.receive({...view, leader:null, mode_revision:0});
  assert.equal(modes.at(-1), false);
  assert.equal(states.at(-1)?.error, "", "An expired link after reload is silent");
  assert(!replacement.sent.some(frame => frame.type === "follow"));
  changed.stop();

  restore();
  t.mock.timers.tick(14000);
  const late = tab();
  await late.connect();
  assert.notEqual(sockets.at(-1)!.attach(), binding, "An expired handoff must not be used");
  late.stop();
  storage.set(saved[0][0], "bad json");
  const damaged = tab();
  await damaged.connect();
  assert.notEqual(sockets.at(-1)!.attach(), binding);
  damaged.stop();
});
