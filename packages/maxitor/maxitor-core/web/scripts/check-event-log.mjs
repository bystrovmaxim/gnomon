// Use the shipped Next components in a private app. No API or page from a running user stand is involved.
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { once } from "node:events";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { setTimeout as delay } from "node:timers/promises";
import { chromium } from "playwright";

const web = resolve(import.meta.dirname, "..");
const repo = resolve(web, "../../../..");
const host = resolve(web, "../tests/events_host");
const journal = join(repo, "packages/maxitor-plugin-event-log/web/app");
const next = join(web, "node_modules/next/dist/bin/next");
const root = mkdtempSync(join(tmpdir(), "events-browser-"));
const environment = { ...process.env, NEXT_TELEMETRY_DISABLED: "1" };
const skip = "Skip further delivery attempts";
const button = (page, name) => page.getByRole("button", { name, exact: true });
const allowed = new Set(["entries", "event_log_bars", "list_event_milestones", "event_milestone_card"]);

function build() {
  for (const folder of ["app", "components", "lib"]) mkdirSync(join(root, folder));
  const copy = (source, name) => cpSync(source, join(root, name), { recursive: true });
  symlinkSync(join(web, "node_modules"), join(root, "node_modules"), "dir");
  copy(join(web, "package.json"), "package.json");
  copy(join(journal, "layout.tsx"), "app/layout.tsx");
  for (const name of ["history.ts", "EventLogView.tsx", "journal.ts"]) {
    copy(join(journal, "[org]", name), "app/" + name);
  }
  for (const name of ["components/scale", "components/marks.tsx", "components/JournalAccess.tsx",
    "components/EventStatus.tsx", "lib/colors.ts", "lib/moment.ts", "lib/eventStatus.ts",
    "lib/eventAccess.ts", "lib/presence.ts", "lib/notifications.ts", "lib/core.ts", "lib/plugins-client.ts", "app/plugins.ts"]) copy(join(web, name), name);
  copy(join(host, "fixtures/browser/page.jsx"), "app/page.jsx");
  copy(join(host, "fixtures/browser/plugins-client.js"), "fixture.js");
  const config = JSON.parse(readFileSync(join(web, "tsconfig.json"), "utf8"));
  config.compilerOptions.allowJs = true;
  config.include.push("app/**/*.jsx");
  writeFileSync(join(root, "tsconfig.json"), JSON.stringify(config));
  // The private adapter supplies only the server actions used by this scenario.
  writeFileSync(join(root, "next.config.mjs"), `export default {
    transpilePackages: ["@maxitor/panel", "@maxitor/tokens"],
    webpack(config) {
      config.resolve.alias["@/lib/plugins-client$"] = ${JSON.stringify(join(root,"fixture.js"))};
      return config;
    }
  };`);
  execFileSync(process.execPath, [next, "build", "--webpack"], { cwd: root, env: environment, stdio: "inherit" });
}

async function port() {
  const server = createServer().listen(0, "127.0.0.1");
  await once(server, "listening");
  const number = server.address().port;
  server.close();
  await once(server, "close");
  return number;
}

function channel(child) {
  const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
  let chain = Promise.resolve();
  return (request) => {
    chain = chain.then(async () => {
      if (request) child.stdin.write(JSON.stringify(request) + "\n");
      for (;;) {
        const row = await lines.next();
        assert(!row.done, "Event fixture exited without answering");
        if (row.value.startsWith("BROWSER ")) return JSON.parse(row.value.slice(8));
      }
    });
    return chain;
  };
}

async function walk(browser, base, call, late) {
  const context = await browser.newContext({ viewport: { width: 1360, height: 850 } });
  const page = await context.newPage();
  const admin = await context.newPage();
  const active = new Set();
  const failures = [];
  const issued = [];
  const timings = [];
  let readable = false, skipped = 0, retry = false, hold = null;
  const requests = [];
  const cards = new Set();
  const totals = [];
  let seen = [];
  const queue = { subscriber: "io.test.reader", organization: "atlas", event_id: crypto.randomUUID(),
    position: 1, event: "BlockedEvent", alarms: ["age", "attempts"], attempts: 3, error: "timeout", age: 60, depth: 2 };
  const publish = socket => socket.send(JSON.stringify({ type: "follow_state", view: 1, revision: 1,
    leader: null, readable }));
  await context.routeWebSocket("**/atlas/presence", socket => {
    active.add(socket);
    socket.onClose(() => active.delete(socket));
    socket.send(JSON.stringify({ type: "attached", follow: 1 }));
    publish(socket);
  });
  await context.route("**/api/v1/presence/bind", r => r.fulfill({json:{binding:"fixture"}}));
  await context.route("**/fixture/*", async route => {
    const action = route.request().url().split("/").pop();
    const input = route.request().postDataJSON();
    if (action === "status") {
      return route.fulfill({json:{ok:true, data:{available:true, journal:readable, sources:[],
        queues:skipped ? [] : [queue], thresholds:{age:30,depth:2,attempts:3}}}});
    }
    if (action === "skip") {
      assert.equal(input.event_id, queue.event_id);
      assert.equal(input.position, 1);
      skipped++;
      return route.fulfill({json:{ok:true,data:{stopped:true}}});
    }
    assert(["revoke", "grant"].includes(action));
    if (action === "grant") assert.equal(input.confirmed,true);
    readable = action === "grant";
    await call({op:"access", active:readable});
    for (const socket of active) {
      if (readable) publish(socket);
      else await socket.close({code:4411, reason:"access changed"});
    }
    return route.fulfill({json:{ok:true}});
  });
  await context.route("**/p/event_log/api/**", async route => {
    const request = route.request();
    const url = new URL(request.url());
    const method = url.pathname.split("/").pop();
    requests.push([request.method(), method]);
    if (retry && method === "entries") {
      retry = false;
      return route.fulfill({status:503});
    }
    const reply = await call({op:"read", path:url.pathname, params:Object.fromEntries(url.searchParams)});
    if (reply.status === 200) {
      const result = JSON.parse(reply.body);
      if (method === "entries") seen = result.entries;
      if (method === "event_milestone_card") cards.add(url.searchParams.get("id"));
      if (method === "event_log_bars") totals.push(result.bars.reduce((n,b) => n+b.added,0));
      if (hold && ["entries","event_milestone_card","list_event_milestones","event_log_bars"].includes(method)) {
        hold.started.resolve();
        await hold.gate.promise;
      }
    }
    await route.fulfill({ ...reply, contentType:"application/json" }).catch(error => {
      if (!["canceled", "closed", "handled"].some(s => String(error).includes(s))) failures.push(String(error));
    });
  });
  page.on("pageerror", e => failures.push(e.message));
  const grant = async () => {
    const approve = button(admin, "Grant journal access");
    await approve.waitFor();
    assert(await approve.isDisabled());
    await admin.getByRole("checkbox").press("Space");
    await approve.press("Enter");
    await button(admin, "Withdraw journal access").waitFor();
  };
  const refresh = () => page.evaluate(() => dispatchEvent(new Event("fixture-commit")));
  const rows = page.locator("time[datetime]");
  const ready = async n => {
    await page.waitForFunction(count => document.querySelectorAll("time[datetime]").length === count, n);
    await page.waitForFunction(ids => document.querySelector("[data-history]")?.dataset.history === JSON.stringify(ids), issued);
  };
  try {
    await admin.goto(base+"?review&following");
    await admin.getByText("Retry count", {exact:false}).first().waitFor();
    assert(await admin.getByRole("checkbox").isDisabled());
    assert.equal(await button(admin,skip).count(),0);
    await admin.setViewportSize({width:390,height:800});
    await admin.goto(base+"?review");
    await button(admin,skip).press("Enter");
    await admin.getByText(/An attempt already sent may still finish/).waitFor();
    await admin.getByRole("group",{name:skip}).getByText("Cancel").click();
    assert.equal(skipped,0);
    await button(admin,skip).click();
    await admin.getByRole("group",{name:skip}).getByRole("button",{name:skip}).click();
    await admin.getByText(/Further delivery attempts have stopped/).waitFor();
    assert.equal(skipped,1);
    await page.goto(base);
    await page.getByText("Checking journal access").waitFor();
    retry = true;
    await grant();
    await button(page,"Retry").click();
    await page.getByText("Waiting for the first organization event").waitFor();
    await page.locator(".mx-pill-main").click();
    const actions = late ? [["accept"],["enable"],["task"]] : [["accept"],["add","Payments"],["rename","Billing"],["task"]];
    for (const [action,value] of actions) {
      const start = Date.now();
      const result = await call({op:"issue",action,value});
      issued.push(result.id);
      await refresh();
      await ready(issued.length);
      const saved = Date.parse(seen.find(row => row.id === result.id).saved_at);
      const visible = Date.now()-saved;
      assert(visible>=0 && visible<=5000,"More than five seconds from commit to visible row and point");
      timings.push({id:result.id, toCommitMs:saved-start, visibleMs:visible});
    }
    assert.deepEqual(seen.map(r => r.id),[...issued].reverse());
    await page.waitForFunction(n => document.querySelectorAll(".mx-point-ref").length===n, issued.length);
    assert(totals.includes(issued.length));
    for (let i=0;i<issued.length;i++) {
      const dot = page.locator(".mx-point-ref").nth(i).locator("..").locator("circle").first();
      const box = await dot.boundingBox();
      assert(box);
      await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
      await page.locator(".mx-track-tip.card").waitFor();
      for(let n=0;n<80 && !cards.has(issued[i]);n++) await delay(50);
      assert(cards.has(issued[i]));
    }
    const second = [...seen].reverse()[1].saved_at;
    const link = new URL(base);
    link.searchParams.set("at",second);
    await page.goto(link.href);
    await ready(2);
    await page.reload();
    await ready(2);
    await page.locator(".mx-pill-now").click();
    await ready(issued.length);
    await page.goBack();
    await ready(2);
    await page.locator(".mx-pill-now").click();
    await ready(issued.length);
    if (!late) await page.getByText("Payments → Billing").first().waitFor();
    hold = {started:Promise.withResolvers(),gate:Promise.withResolvers()};
    await refresh();
    await Promise.race([hold.started.promise, delay(12000, null, {ref:false}).then(() => {
      throw new Error("No delayed history read");
    })]);
    await button(admin,"Withdraw journal access").click();
    await button(admin,"Confirm withdrawal").click();
    await page.getByText("Checking journal access").waitFor();
    hold.gate.resolve();
    hold=null;
    assert.equal(await rows.count(),0);
    assert.equal(await page.locator(".mx-pill-main").count(),0);
    await page.goBack();
    await page.waitForTimeout(1100);
    assert.equal(await rows.count(),0);
    await grant();
    await page.goto(base);
    await ready(issued.length);
    assert(requests.every(([verb,name]) => verb==="GET" && allowed.has(name)));
    assert.deepEqual(failures,[]);
    console.log(JSON.stringify({late,timings,cards:[...cards],requests:requests.length}));
  } finally {
    hold?.gate.resolve();
    await context.close();
  }
}

async function run() {
  const number = await port();
  const base = "http://127.0.0.1:"+number+"/";
  const server = spawn(process.execPath,[next,"start","-H","127.0.0.1","-p",String(number)],{
    cwd:root, env:environment, stdio:"inherit",
  });
  const child = spawn("uv",["run","--frozen","--extra","dev","--inexact","python",join(host,"browser.py")],{
    cwd:repo,stdio:["pipe","pipe","inherit"],
  });
  const call = channel(child);
  let browser;
  try {
    assert((await call()).ready);
    browser = await chromium.launch();
    await walk(browser,base,call,false);
    assert((await call({op:"next"})).late);
    await walk(browser,base,call,true);
  } finally {
    await browser?.close();
    server.kill();
    child.stdin.end(JSON.stringify({op:"stop"})+"\n");
    if (child.exitCode===null) await once(child,"exit");
    assert.equal(child.exitCode,0);
  }
}

try {
  build();
  if (!process.argv.includes("--build-only")) await run();
} finally {
  rmSync(root,{recursive:true,force:true});
}
