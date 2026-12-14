import assert from "node:assert/strict";
import { test } from "node:test";
import { TabPresence, type Presence } from "../lib/presence.ts";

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
  const first = new TabPresence("pines", state => updates.push(state), {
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
  assert.equal(updates.at(-1)?.handoverNotice, "Anna took the lead.");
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
  first.stop(); second.stop();
});
