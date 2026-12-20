// packages/maxitor/maxitor-core/web/tests/plugin-requirements.test.ts
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { requirementText, requirementRefusal } from "../lib/pluginRequirements.ts";

const base = { extension: "probe", version: ">=1.0,<2" };

test("a blocked change explains the original permission and counts each in-flight position only once", async () => {
  const {permissionChange, effectCount, blockedChange} = await import("../lib/eventAccess.ts");
  const effect = {writer:"org.stock",subscriber:"org.orders",before_kind:"required",after_kind:"optional",
    before:[],after:[],affected:3,in_flight:1,reason:"kind_changed"};
  assert.equal(permissionChange(effect),"Required → Optional");
  assert.equal(permissionChange({...effect,before_kind:"optional",after_kind:"required"}),"Optional → Required");
  assert.match(effectCount(effect),/^3 pending deliveries.*1 in flight/);
  assert.doesNotMatch(effectCount(effect),/4/);
  const plan = {blocked:[],cycle:[],refusal:null,event_effects:[effect],pending_events:3};
  assert.equal(blockedChange(plan),true);
  assert.equal(blockedChange({...plan,pending_events:0}),true);
  assert.equal(blockedChange({...plan,pending_events:0,event_effects:[]}),false);
  const page = readFileSync(new URL("../components/PluginsPage.tsx",import.meta.url),"utf8");
  const dialog = page.slice(page.indexOf("function ChangeDialog("),page.indexOf("function PrivateDialog("));
  assert.match(dialog,/plan\.event_effects/);
  assert.match(dialog,/Review again/);
  assert.match(dialog,/onClick=\{onClose\}[^>]*>Cancel/);
  assert.match(dialog,/blocked \|\| pending \|\| following \|\| !plan.review/);
  assert.match(page,/pending_events/);
  assert.match(dialog,/<EventStatus/);
});

test("each active version and missing release is named", () => {
  assert.equal(requirementText({...base, installed_version: null,status:"extension_missing"}),"Requires probe >=1.0,<2, missing");
  assert.equal(requirementText({...base, installed_version:"2.0.0",status:"extension_range"}),"Requires probe >=1.0,<2, installed 2.0.0");
  assert.equal(requirementText({...base, installed_version:"1.1.0",status:"compatible"}),"Requires probe >=1.0,<2, installed 1.1.0");
  assert.equal(requirementRefusal({extension:"probe", range:null, inventory:"selected"}),"Cannot verify the selected release of probe.");
  assert.equal(requirementRefusal({extension:"probe", range:base.version, installed_version:"2.0.0", inventory:"selected"}),"Requires probe >=1.0,<2, selected 2.0.0");
});

test("both lists stay compact and the same single description exposes the important facts", () => {
  const source = readFileSync(new URL("../components/PluginsPage.tsx",import.meta.url),"utf8");
  const cards = source.slice(source.indexOf("const installedRow"),source.indexOf("const nothing"));
  assert.equal(cards.match(/>Details<\/Button>/g)?.length, 2);
  assert.doesNotMatch(cards, /ExtensionRequirements|className="reqs"|Depends on|Needs |Optional plugins|plugin-digest/);
  const profile = source.slice(source.indexOf("function PluginOverview("),source.indexOf("function PrivateDialog("));
  for (const text of ["Pages", "Required plugins", "Required extensions", "Optional plugins", "Optional for",
    "Installation", "Installed by", "Package", "SHA-256", "Database", "Database user", "EventAccess"]) assert.ok(profile.includes(text), text);
  assert.doesNotMatch(profile, /<details|<summary|Technical details/);
  assert.doesNotMatch(source,/installExtension|setupExtension|Install extension|\/extensions\//);
  assert.match(source, /previewPluginChange/);
  assert.match(source, /stale_review/);
});

test("a connected API can lose a page and an administrator can see the reason", async () => {
  const { connectionText, pageText } = await import("../lib/pluginRequirements.ts");
  assert.equal(connectionText("connected"), "Connected");
  assert.equal(pageText("target"), "Target missing");
  assert.equal(pageText("visible"), "Visible");
  assert.equal(new Set(["missing","disabled","version","approval"].map(connectionText)).size, 4);
  const source = readFileSync(new URL("../components/PluginEffects.tsx", import.meta.url),"utf8");
  assert.match(source, /effectStatus\(before, provider\)/);
  assert.match(source, /effectStatus\(after, provider\)/);
  assert.match(source, /before\.pages/);
  assert.match(source, /after\.pages/);
});

test("a page trail keeps its dynamic level and groups siblings only for the same audience", async () => {
  const { pageRoutes, prettyRange } = await import("../lib/pluginRequirements.ts");
  const roles = ["member"];
  const path = ["Library", "Book"];
  assert.deepEqual(pageRoutes([
    {title:"Library", path:[], roles},
    {title:"Draft", path, roles}, {title:"Published", path, roles},
    {title:"Remove", path, roles:["administrator"]},
  ]), [
    {parts:["Library", "Book", "Draft and Published"], audience:"Members"},
    {parts:["Library", "Book", "Remove"], audience:"Administrators"},
  ]);
  assert.equal(prettyRange(">=1.2,<2"), "≥1.2, <2");
});

test("the same relationship names the disabled plugin and explains the attachment in both directions", async () => {
  const { connectionStatus, effectStatus, pageExplanation } = await import("../lib/pluginRequirements.ts");
  const page = {id:"reader:summary", title:"Summary", parent:"library:book", reason:"provider"};
  const edge = {
    provider:"org.library",provider_title:"Library",provider_version:"1.3.0",provider_state:"disabled",
    consumer:"org.reader",consumer_title:"Reader",consumer_version:"1.0.0",consumer_state:"enabled",
    version_range:">=1",reason:"disabled",pages:[page],
  };
  assert.equal(effectStatus({...edge, reason:"inactive", consumer_state:"absent"}, "Library"), "Reader not installed");
  assert.equal(effectStatus({...edge, reason:"missing", provider_title:"library", provider_state:"absent"}, "Library"), "Library not installed");
  assert.equal(effectStatus(edge, "Library"), "Library disabled");
  assert.equal(connectionStatus(edge,false),"Disabled");
  assert.equal(connectionStatus(edge,true),"Library disabled");
  assert.match(pageExplanation(edge,page,"Library"), /Enable Library to show Summary under each readable Library book/);
  assert.match(pageExplanation({...edge, reason:"connected"},{...page, reason:"target"},"Library"),/API access continues/);
});
