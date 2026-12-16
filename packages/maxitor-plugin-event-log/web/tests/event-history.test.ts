import { test } from "node:test";
import assert from "node:assert/strict";
import { historyOf, checkHistory } from "../../../maxitor-panel/src/protocol.ts";
import { JOURNAL_HISTORY } from "../app/[org]/history.ts";
import { viewState, readScope, queryAt } from "../app/[org]/journal.ts";

test("history uses only the plugin's three registered actions", () => {
  const history = historyOf(JOURNAL_HISTORY)!;
  assert.deepEqual(Object.keys(history.kinds!), ["core_event","plugin_event"]);
  const actions = ["event_log_bars","list_event_milestones","event_milestone_card"];
  assert.deepEqual(checkHistory(history, {actions,compare:[]}).refused, []);
  assert.equal(checkHistory(history,{actions:actions.slice(1),compare:[]}).refused.length,1);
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
