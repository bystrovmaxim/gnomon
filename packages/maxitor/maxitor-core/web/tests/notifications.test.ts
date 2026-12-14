import assert from "node:assert/strict";
import { test } from "node:test";
import { Notifications } from "../lib/notifications.ts";

const key = JSON.stringify(["maxitor.follow.notices", "demo", "leader"]);
const boris = {kind: "follow", name: "Борис", person: "b"} as const;

test("restore collapses legacy duplicates, rejoining coalesces until dismissal and a new event can return", t => {
  const saved = new Map([[key, JSON.stringify(["Борис started following you.", "Борис started following you",
    "Борис started following you.", "Anna took the lead.", null, {}, "unexpected"])]]);
  const previous = Object.getOwnPropertyDescriptor(globalThis, "sessionStorage");
  Object.defineProperty(globalThis, "sessionStorage", {configurable: true, value: {
    getItem: (k: string) => saved.get(k), setItem: (k: string, v: string) => saved.set(k, v),
    removeItem: (k: string) => saved.delete(k),
  }});
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, "sessionStorage", previous);
    else Reflect.deleteProperty(globalThis, "sessionStorage");
  });
  const queue = new Notifications("demo", "leader");
  queue.restore();
  assert.equal(JSON.parse(saved.get(key)!).length, 2);
  queue.follow(boris);
  const before = queue.snapshot();
  queue.follow(boris);
  assert.equal(queue.snapshot(), before);
  queue.follow({...boris, name: "Boris"});
  assert.equal(queue.snapshot()[0].id, before[0].id);
  queue.follow({...boris, name: "Boris", person: "another"});
  assert.equal(queue.snapshot().length, 3);
  queue.panel("notes", "Private message");
  assert(!saved.get(key)!.includes("Private message"));
  for (const [code, account] of [["demo", "viewer"], ["other", "leader"]]) {
    const isolated = new Notifications(code, account);
    isolated.restore();
    assert.deepEqual(isolated.snapshot(), []);
  }
  const reload = new Notifications("demo", "leader");
  reload.restore();
  reload.follow({...boris, name: "Boris"});
  assert.equal(reload.snapshot().length, 3);
  for (const {id} of reload.snapshot()) reload.dismiss(id);
  assert(!saved.has(key));
  reload.follow(boris);
  assert.equal(reload.snapshot().length, 1);
});

test("the same text from different owners and genuine Follow events are independent", () => {
  const queue = new Notifications("demo", "me");
  let changes = 0;
  const unsubscribe = queue.subscribe(() => changes++);
  const text = "Борис started following you";
  queue.panel("notes", text);
  queue.panel("notes", text);
  queue.panel("core", text);
  queue.follow(boris);
  queue.follow({...boris, kind: "handover"});
  assert.equal(changes, 4);
  const items = queue.snapshot();
  queue.dismiss(items[0].id);
  assert.deepEqual(queue.snapshot(), items.slice(1));
  unsubscribe();
  queue.panel("notes", text);
  assert.equal(queue.snapshot().length, 4);
  assert.equal(changes, 5);
});
