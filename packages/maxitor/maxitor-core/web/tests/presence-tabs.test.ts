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
    sent: Array<Record<string, unknown>> = [];
    constructor() { sockets.push(this); }
    send(data: string) { this.sent.push(JSON.parse(data)); }
    receive(data: object) { this.onmessage?.({data: JSON.stringify(data)}); }
    close() { this.onclose?.({code: 1000}); }
    handshake() { this.receive({type: "ready", version: 1}); this.receive({type: "attached"}); }
  }
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const globals = globalThis as unknown as Record<string, unknown>;
  const previous = new Map(["window", "WebSocket", "fetch"].map(k => [k, globals[k]]));
  Object.assign(globals, {window: {location: {href:"https://example.org/w/pines"}}, WebSocket: Socket,
    fetch: async () => ({ok:true, json:async () => ({binding: String(++issued)})})});
  t.after(() => { for (const [key, value] of previous) { if (value === undefined) delete globals[key]; else globals[key] = value; } });
  const updates: Presence[] = [];
  const first = new TabPresence("pines", state => updates.push(state));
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
  first.stop(); second.stop();
});
