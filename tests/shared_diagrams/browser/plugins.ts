/** Both marketplace wheels must work without any viewer endpoint or warm browser data. */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { setTimeout as wait } from "node:timers/promises";
import type { Page, Route } from "playwright";
import { checkBar, checkControls, checkNavigation, openView } from "./controls.ts";
import { account, code, frame, install, start, url } from "./demo.ts";

export const families = ["status", "roles", "events", "domain", "map"];
export const A = "2026-12-15T12:33:38.000000Z";
export const B = "2026-12-17T10:28:04.000000Z";
const base = (name: string, org = "both") => url + "/w/" + code(org) + "/diagram_" + name;
const selectors: Record<string, string> = {
  status: "g.node[data-room-anchor]", roles: "g.node[data-room-anchor]",
  domain: "g.node[data-room-anchor]", events: "[data-box][data-room-anchor]", map: "[data-layout-hash] canvas",
};

async function drawing(page: Page, name: string, family: string, mode: string) {
  const address = base(name) + "?diagram=" + family + mode;
  await page.goto(address);
  const split = mode.includes("side_by_side");
  for (let side = 0; side < (split ? 2 : 1); ++side) {
    const pane = frame(page, side);
    await pane.locator(selectors[family]).first().waitFor({state:"attached", timeout:18000});
    assert.equal(await pane.locator(".mx-shell").count(),1);
    assert.equal(await pane.locator(".mx-canvas").count(),1);
    assert.equal(await pane.locator('[data-shell="bar"]').count(),1);
    assert.equal(await pane.locator('[data-shell="layers"]').count(),0);
    assert.equal(await pane.locator("[data-diagram-region]").count(),1);
    assert.equal(await pane.getByTestId("hover-cards").count(),["domain","events","map"].includes(family) ? 1 : 0);
    const stepper = pane.locator("[data-stepper]");
    if (!mode.includes("mode=") || (split && side === 0)) assert.equal(await stepper.count(), 0);
    else if (family === "roles") {
      await stepper.waitFor();
      assert.equal(await stepper.count(), 1);
      assert.equal(await stepper.getByRole("button", {name:"Next change"}).count(), 1);
    }
    const pin = await pane.locator("[data-renderer]").getAttribute("data-sha256");
    assert.match(pin!, /^[a-f0-9]{64}$/);
    if (process.env.DRAWING_DIGEST) assert.equal(pin,process.env.DRAWING_DIGEST);
    if (family === "domain") {
      const edges = new Set();
      for (const key of ["invited_by", "accepted_user", "decided_by"]) {
        const link = pane.locator("g.edge").filter({hasText:key}).filter({hasText:"InvitationCoreEntity->maxitor.core.entities.UserCoreEntity"});
        assert.equal(await link.count(),1,key);
        const occurrence = await link.getAttribute("data-room-anchor");
        assert(occurrence, key);
        edges.add(occurrence);
      }
      assert.equal(edges.size,3);
      if (!mode) {
        const relation = pane.locator('g.edge[data-erd-edge$="|accepted_user"]');
        const point = await relation.locator("path.erd-hit").first().evaluate(element => {
          const path = element as SVGPathElement;
          for (let i=1; i<20; ++i) {
            const p = path.getPointAtLength(path.getTotalLength() * i / 20).matrixTransform(path.getScreenCTM()!);
            if (document.elementFromPoint(p.x,p.y)?.closest("g.edge") === path.closest("g.edge")) return {x:p.x, y:p.y};
          }
          return null;
        });
        const panel = (await page.locator("iframe.mx-panel-frame").nth(side).boundingBox())!;
        assert(point, "The accepted_user line has no reachable point");
        await page.mouse.click(panel.x + point.x, panel.y + point.y);
        await pane.locator('g.edge[data-selected][data-erd-edge$="|accepted_user"]').waitFor();
        const field = (await pane.locator(".mx-canvas").boundingBox())!;
        await page.mouse.click(field.x + field.width - 30,field.y + field.height - 102);
        assert.equal(await pane.locator("[data-selected]").count(),0);
      }
    }
    if (family === "status") await pane.locator("g.edge").filter({hasText:"sent->accepted"}).waitFor({state:"attached"});
    if (family === "roles") await pane.locator("g.node").filter({hasText:"AcceptInvitationAction"}).first().waitFor({state:"attached"});
    if (family === "events") await pane.locator('[data-box$="InvitationAcceptedEvent"]').first().waitFor({state:"attached"});
  }
  assert.equal(await page.locator("iframe.mx-panel-frame").count(),split ? 2 : 1);
  assert.equal(await page.getByText("This page has no Maxitor frame").count(),0);
}

async function move(page: Page, select = true) {
  const canvas = frame(page).locator(".mx-canvas");
  await wait(200); // The fit follows the first SVG or WebGL paint.
  const box = (await canvas.boundingBox())!;
  const initial = Number(await canvas.getAttribute("data-zoom"));
  await page.mouse.move(box.x+box.width*0.36,box.y+box.height*0.58);
  await page.mouse.wheel(12,28);
  await wait(80);
  await page.keyboard.down("Control");
  await page.mouse.wheel(0,90);
  await page.keyboard.up("Control");
  for (let i=0;i<30 && Number(await canvas.getAttribute("data-zoom")) === initial;i++) await wait(50);
  assert.notEqual(Number(await canvas.getAttribute("data-zoom")),initial);
  if (select) {
    const node = canvas.locator("g.node[data-room-anchor]").filter({hasText:"accepted"}).first();
    await node.click();
    await node.locator("xpath=self::*[@data-selected]").waitFor({state:"attached"});
    await page.mouse.click(box.x+box.width-30,box.y+box.height-95);
    assert.equal(await canvas.locator("[data-selected]").count(),0);
  }
}

/** A touch initially belongs to the SVG. Transferring it to the canvas must retain both fingers. */
async function pinch(page: Page) {
  const canvas = frame(page).locator(".mx-canvas");
  const session = await page.context().newCDPSession(page);
  try {
    const box = (await canvas.boundingBox())!;
    const start = Number(await canvas.getAttribute("data-zoom"));
    const points = (radius: number) => [-1,1].map((sign, i) => ({
      id: i + 1, x: box.x + box.width/2 + sign*radius, y: box.y + box.height/2,
    }));
    await session.send("Input.dispatchTouchEvent", {type:"touchStart",touchPoints:points(120)});
    for (const radius of [100,85,66]) {
      await session.send("Input.dispatchTouchEvent", {type:"touchMove",touchPoints:points(radius)});
      await wait(80);
    }
    await session.send("Input.dispatchTouchEvent", {type:"touchEnd",touchPoints:[]});
    const end = Number(await canvas.getAttribute("data-zoom"));
    assert(Math.abs(end - start * 66/120) < 0.002, "Pinch stopped early or applied twice: " + end);
    assert.equal(await canvas.locator("[data-selected]").count(),0);
    await frame(page).getByRole("button",{name:"Fit to window",exact:true}).click();
    await wait(480);
    assert.equal(Number(await canvas.getAttribute("data-zoom")), start);
  } finally { await session.detach(); }
}

async function standalone(page: Page, name: string) {
  await page.goto(base(name,name));
  const pane = frame(page);
  for (const [index, family] of families.entries()) {
    await openView(page,family);
    // Tree navigation updates the host URL before the new canvas replaces the old one.
    await pane.locator(selectors[family]).first().waitFor({state:"attached"});
    await checkBar(pane,family);
    if (!index) {
      await wait(260);
      await pinch(page);
      await pane.getByRole("button",{name:"Dot — top to bottom",exact:true}).click();
      await page.waitForURL(u => u.searchParams.get("organization-domain-invitation-core-entity-layout") === "tb");
    }
  }
  console.log("Passed standalone tree, pinch and fit",name);
}

async function restricted(page: Page, name: string) {
  const pattern = "**/p/diagram_" + name + "/api/**";
  let denied = 0, allowed = 0;
  const pending: Promise<void>[] = [];
  async function filter(route: Route) {
    const target = new URL(route.request().url());
    if (target.pathname.endsWith("/history/list_diagram_milestones")) {
      const response = await route.fetch();
      const data = await response.json();
      return route.fulfill({ response, json:{...data, milestones:data.milestones.filter((item:{at:string}) => item.at === A)} });
    }
    if (!/\/(diagram|detail)$/.test(target.pathname)) return route.continue();
    if (target.searchParams.get("at") !== A || target.searchParams.get("mode") !== "one") {
      denied++;
      return route.fulfill({status:403,json:{error:"unavailable"}});
    }
    allowed++;
    return route.continue();
  }
  await page.route(pattern, route => {
    const task = filter(route);
    pending.push(task);
    return task;
  });
  try {
    await drawing(page,name,"status","&at=" + A);
    await move(page);
    assert(allowed > 0);
    assert.equal(denied,0,"The first revision fetched other data");
    const before = allowed;
    for (const date of ["?at=" + B, ""]) {
      await page.goto(base(name) + date);
      await frame(page).getByRole("alert").filter({hasText:"unavailable"}).waitFor();
      assert.equal(await frame(page).locator("g.node").count(),0);
      assert.equal(before,allowed);
    }
    assert(denied > 0);
  } finally {
    await page.unroute(pattern);
    // The history request may finish after the diagram has already refused access.
    await Promise.all(pending);
  }
}

export async function verifyPlugins() {
  const browser = await start();
  try {
    const admin = await account(browser,"Anna");
    for (const org of ["a","b","both"]) await install(admin,org);
    const page = await account(browser,"Boris",1320,admin);
    const problem: string[] = [];
    const hashes = new Set<string>();
    let reads = 0;
    const pending: Promise<void>[] = [];
    page.on("pageerror",error => problem.push(error.message));
    page.on("response", response => {
      const {pathname} = new URL(response.url());
      if (pathname.includes("/_next/static/") && response.status() >= 400) problem.push(pathname);
      if (/^\/p\/diagram_[ab]\/api\/.+\/(diagram|detail)$/.test(pathname) && response.ok()) {
        reads++;
        pending.push(response.body().then(bytes => {hashes.add(createHash("sha256").update(bytes).digest("hex"));}, () => {}));
      }
    });
    await page.route(/\/api\/(?:v1\/(?:list-|map\/|events-explorer|compare|lifecycle-|domain-use-case|element-card)|sidebar)/,
      async route => { problem.push("Viewer request"); await route.abort(); });
    for (const name of ["a","b"]) {
      await standalone(admin,name);
      await checkNavigation(page, frame(page), base(name));
      for (const family of families) {
        console.log("Opening",name,family);
        for (const mode of ["","&at="+A, "&mode=diff&from="+A, "&mode=side_by_side&from="+A]) {
          await drawing(page,name,family,mode);
          if (mode === "") {
            await checkControls(page, frame(page), family);
            await move(page,family === "status");
          }
        }
        console.log("Passed",name,family);
      }
      await page.route("**/p/diagram_" + name + "/api/**/diagram?op=lifecycle**",route =>
        route.fulfill({ status:503, json:{error:"unavailable"} }),{times:1});
      await page.goto(base(name));
      await frame(page).getByRole("button",{name:"Retry"}).click();
      await frame(page).locator("g.node").first().waitFor({state:"attached"});
      await restricted(page,name);
      console.log("Passed retry and restricted reads",name);
    }
    await Promise.all(pending);
    assert.deepEqual(problem,[]);
    assert(hashes.size > 5);
    console.log(JSON.stringify({journeys:10,reads,viewerRequests:0,answerDigests:[...hashes].sort()}));
  } finally { await browser.close(); }
}
