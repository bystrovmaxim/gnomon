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
  assert.match(queueIssue({attempts:0,error:null,in_flight:true}), /reply/i);
  assert.match(queueIssue({attempts:1,error:"offline",in_flight:false}), /offline/i);
  assert.notEqual(queueIssue({attempts:1,error:"incompatible"}), queueIssue({attempts:1,error:"offline"}));
});

test("provider recovery shows the true first source and retained outcomes even after the queue drains", async () => {
  const {deliveryScope, resolutionLabel, waitingBehind} = await import("../lib/eventStatus.ts");
  const effects = [{writer:"org.source", subscriber:"org.observer", affected:3}];
  const other = {subscriber:"org.other",writer:"org.source"};
  const first = {subscriber:"org.observer",writer:"core"};
  const revoked = {...first,writer:"org.source",revoked:3,ineligible:2,skipped:0,delivered:1};
  const status = {queues:[first, other], resolutions:[revoked, {...revoked,...other}]};
  assert.deepEqual(deliveryScope(status,"org.source",effects).queues,[first]);
  assert.deepEqual(deliveryScope({...status,queues:[]},"org.source",effects).resolutions,[revoked]);
  assert.equal(waitingBehind(first,effects[0]),true);
  assert.equal(waitingBehind(revoked,effects[0]),false);
  const label = resolutionLabel(revoked);
  assert.match(label,/Access revoked.*3/);
  assert.match(label,/Skipped.*0/);
  assert.match(label,/ended.*2/);
  assert.match(label,/Delivered.*1/);
  const view=readFileSync(new URL("../components/EventStatus.tsx",import.meta.url),"utf8");
  assert.match(view,/item\.writer/);
  assert.match(view,/resolutionLabel/);
  assert.match(view,/can_skip/);
  assert.doesNotMatch(view,/!queues\.length && !message/);
});
test("skip is explicit and never promises rollback",()=>{
  assert.equal(skipLabel,"Skip further delivery attempts");
  assert.equal(skipWarning,"The queue will continue. An attempt already sent may still finish. Changes already made will remain.");
});

test("only an administrator in a writable tab can confirm the same failing head", () => {
  const head = {organization:"org",subscriber:"reader",writer:"core",position:7,event_id:"id",event:"Changed",attempts:2,age:3,
    can_skip:true,in_flight:false,
    depth:1,next_retry:"today",error:"offline",alarms:["attempts"],payload:"private",secret:"token",address:"local"};
  const reviewed = {code:"pine",subscriber:"reader",position:7,event_id:"id"};
  assert.deepEqual(skipTarget("pine",false,head), reviewed);
  assert.equal(skipTarget(undefined,false,head), null);
  assert.equal(skipTarget("pine",true,head), null);
  for (const changed of [{can_skip:false}, {can_skip:undefined}, {position:0}, {position:2**53}, {attempts:0}, {attempts:NaN}]) {
    assert.equal(skipTarget("pine",false,{...head,...changed}), null);
  }
  for (const changed of [{organization:"other"},{subscriber:"other"},{writer:"other"},{position:8},{event_id:"old"}]) {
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
