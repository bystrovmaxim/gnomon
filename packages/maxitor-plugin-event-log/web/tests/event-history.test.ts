import { test } from "node:test";
import assert from "node:assert/strict";
import { historyOf, checkHistory } from "../../../maxitor-panel/src/protocol.ts";
import { JOURNAL_HISTORY } from "../app/[org]/history.ts";
import { viewState, readScope, queryAt } from "../app/[org]/journal.ts";

test("Now receives only activity bars, without event milestones or cards", () => {
  const history = historyOf(JOURNAL_HISTORY)!;
  assert.deepEqual(history, { bars: "event_log_bars" });
  assert.deepEqual(checkHistory(history, { actions: ["event_log_bars"], compare: [] }).refused, []);
  assert.equal(checkHistory(history, { actions: [], compare: [] }).refused.length, 1);
});

test("a late result cannot revive a withdrawn view or replace a different moment", async () => {
  const scope=readScope();
  const first=scope.start();
  let resolve!: (value:string)=>void;
  const delayed=new Promise<string>(r=>{resolve=r;}).then(value => scope.current(first) ? value : null);
  scope.clear();
  const next=scope.start();
  resolve("Old title");
  assert.equal(await delayed,null);
  assert.ok(scope.current(next));
  assert.equal(queryAt("a","b"),"a");
  assert.equal(queryAt("a","c"),"a");
  assert.notEqual(queryAt(null,"b"),queryAt(null,"c"));
  assert.equal(viewState(null,null),"loading");
  assert.equal(viewState(null,403),"denied");
  assert.equal(viewState(null,500),"retry");
  assert.equal(viewState([],null),"empty");
  assert.equal(viewState([1],null),"ready");
});

test("journal rows name the action and source without inventing private details", async () => {
  const { eventLabel, sourceLabel, describe, countLabel } = await import("../app/[org]/journal.ts");
  assert.equal(eventLabel("PluginInstalledEvent"), "Plugin installed");
  assert.equal(eventLabel("NoteAddedEvent"), "Note created");
  assert.equal(eventLabel("NoteEditedEvent"), "Note edited");
  assert.equal(eventLabel("APITokenRevokedEvent"), "API token revoked");
  assert.equal(eventLabel("Event"), "Event");
  assert.equal(sourceLabel("core"), "Maxitor");
  assert.equal(sourceLabel("io.github.bystrovmaxim.notes"), "Notes");
  assert.equal(sourceLabel("org.sample.project-tasks"), "Project tasks");
  assert.equal(countLabel(1, false), "1 event");
  assert.equal(countLabel(3, false), "3 events");
  assert.equal(countLabel(20, true), "20 events loaded");
  assert.equal(describe({fields: null}), "");
  assert.equal(describe({fields: {new_title: "Billing", old_title: "Payments", item_id: "a"}}), "Payments → Billing");
});

test("details keep every plugin field, including falsy and nested values", async () => {
  const { describe, fieldRows } = await import("../app/[org]/journal.ts");
  const fields = { amount: 0, paid: false, extra: null, tags: ["<b>literal</b>", ""], data: { nested: 7 } };
  assert.deepEqual(fieldRows(fields).map(row => row.name), Object.keys(fields));
  assert.deepEqual(fieldRows(fields).map(row => JSON.parse(row.value)), Object.values(fields));
  assert.equal(describe({ fields: { editor_name: "Anna", editor_id: "a", note_id: "12345678-1234", item_title: "Billing" } }),
    "Anna · Billing · #12345678");
});

test("every journal row remains reachable, including offscreen entries on narrow canvases", async () => {
  const { feedLayout, visibleRows } = await import("../app/[org]/journal.ts");
  for (const size of [320, 390, 1360, 1920]) {
    const layout = feedLayout(size);
    assert.ok(layout.width <= size && layout.width <= 840 && layout.width >= 256);
    assert.ok(layout.bounds.width >= size - 64);
    const first = visibleRows(10000, 0, 720);
    const last = visibleRows(10000, layout.row(9999).y, 720);
    assert.equal(first.start, 0);
    assert.ok(first.end < 32);
    assert.equal(last.end, 10000);
    assert.ok(last.start > 9968);
    assert.equal(layout.row(1).y, layout.row(0).y + layout.row(0).height);
    assert.equal(layout.row(0).x, layout.x);
  }
});
