import assert from "node:assert/strict";
import {test} from "node:test";
import {readFileSync} from "node:fs";
import {skipTarget,sameHead,alarmLabel,stoppedLabel,statusLabel,skipLabel,skipWarning,queueIssue} from "../lib/eventStatus.ts";

test("the plugin list has no delivery panel or background status poll", () => {
  const page = readFileSync(new URL("../components/PluginsPage.tsx", import.meta.url), "utf8");
  const [list, rest] = page.split("function PluginOverview(");
  const [details, dialog] = rest.split("function DetailsPanel(");
  assert.ok(!list.includes("<PluginOverview"));
  assert.match(dialog, /<PluginOverview details=\{d\}/);
  assert.ok(!list.includes("<EventStatus") && !list.includes("eventStatus("));
  assert.match(details, /d\.state === "enabled"/);
  assert.match(details, /subscriber=\{d\.passport_id\}/);
  const status = readFileSync(new URL("../components/EventStatus.tsx", import.meta.url), "utf8");
  assert.ok(!status.includes("<summary>Event delivery") && !status.includes('className="event-delivery"'));
});

test("empty and unavailable are different and attempts stay visible",()=>{
  assert.notEqual(statusLabel(false,0), statusLabel(true,0));
  assert.notEqual(statusLabel(true,1), statusLabel(true,0));
  assert.equal(queueIssue({attempts:0,error:null}),"Waiting");
  assert.equal(queueIssue({attempts:1,error:"http://password@internal/private"}),"Delivery failed");
});
test("skip is explicit and never promises rollback",()=>{
  assert.equal(skipLabel,"Skip further delivery attempts");
  assert.equal(skipWarning,"The queue will continue. An attempt already sent may still finish. Changes already made will remain.");
});

test("only an administrator in a writable tab can confirm the same failing head", () => {
  const head = {organization:"org",subscriber:"reader",position:7,event_id:"id",event:"Changed",attempts:2,age:3,
    depth:1,next_retry:"today",error:"offline",alarms:["attempts"],payload:"private",secret:"token",address:"local"};
  const reviewed = {code:"pine",subscriber:"reader",position:7,event_id:"id"};
  assert.deepEqual(skipTarget("pine",false,head), reviewed);
  assert.equal(skipTarget(undefined,false,head), null);
  assert.equal(skipTarget("pine",true,head), null);
  assert.equal(skipTarget("pine",false,{...head,attempts:0}), null);
  for (const changed of [{organization:"other"},{subscriber:"other"},{position:8},{event_id:"old"}]) {
    assert.equal(sameHead(head,{...head,...changed}),false);
  }
  assert.equal(stoppedLabel,"Further delivery attempts have stopped for this event.");
  assert.equal(alarmLabel("unknown_organization"), "Unknown organization");
  assert.equal(alarmLabel("stale"),"Report overdue");
  assert.equal(alarmLabel("private"),"Check delivery");
  const view=readFileSync(new URL("../components/EventStatus.tsx",import.meta.url),"utf8");
  assert.match(view,/onClick=\{\(\) => setDecision\(null\)\}>Cancel/);
  assert.ok(view.indexOf("{skipWarning}") < view.indexOf("void confirm(item)"));
  assert.match(view,/!code && "writers" in data/);
  assert.doesNotMatch(view,/item\.(payload|secret|address|error)/);
  assert.match(view,/await refresh\(\)/);
});
