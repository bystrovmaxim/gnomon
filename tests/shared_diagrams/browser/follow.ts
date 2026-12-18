/** Exercise the installed pages through the core's existing Follow controls. */
import assert from "node:assert/strict";
import { setTimeout as wait } from "node:timers/promises";
import type { Page } from "playwright";
import { account, code, frame, install, start, url } from "./demo.ts";
import { checkMotion } from "./motion.ts";
import { openView } from "./controls.ts";
import { A } from "./plugins.ts";

const workspace = url + "/w/" + code("both");
const pane = (page: Page, side = 0) => frame(page, side).locator(".mx-canvas");
const stop = (page: Page) => page.getByRole("button", { name: "Stop", exact: true });
const zoom = (page: Page) => pane(page).getAttribute("data-zoom");
const node = (page: Page) => pane(page).locator("g.node[data-room-anchor]").filter({hasText: "accepted"}).first();
const select = (page: Page, name: string) => page.locator(".mx-node", { hasText: "Diagrams " + name }).first().click();

async function until(test: () => Promise<boolean>, reason: string) {
  for (let i = 0; i < 70; ++i) {
    if (await test()) return;
    await wait(100);
  }
  assert.fail(reason);
}

async function join(anna: Page, boris: Page, path: string) {
  await Promise.all([anna, boris].map(async page => {
    await page.goto(workspace + path);
    await pane(page).first().waitFor();
  }));
  await boris.getByRole("button", { name: "View Anna", exact: true }).click();
  await boris.getByRole("group", { name: "Anna", exact: true }).getByRole("button", { name: "Follow", exact: true }).click();
  await stop(boris).waitFor();
}

async function leave(page: Page) {
  await stop(page).click();
  await page.getByRole("button", { name: "Stop following", exact: true }).click();
  await stop(page).waitFor({ state: "hidden" });
}

async function agree(anna: Page, boris: Page) {
  const previous = await zoom(anna);
  await pane(anna).press("-");
  await until(async () => previous !== await zoom(anna) && await zoom(anna) === await zoom(boris),
    "Boris did not receive the leader's zoom");
}

async function explore(anna: Page, boris: Page) {
  const back = boris.getByRole("button", {name:"Return to Anna’s view"});
  const box = (await pane(boris).boundingBox())!;
  const x = box.x + 80, y = box.y + box.height - 120;
  await boris.mouse.move(x, y);
  await boris.mouse.down();
  await boris.mouse.move(x + 94, y - 40, {steps:6});
  await boris.mouse.up();
  await back.waitFor();
  const personal = await zoom(boris);
  await pane(anna).press("-");
  await wait(350);
  assert.notEqual(await zoom(anna), personal);
  assert.equal(await zoom(boris), personal);
  await back.click();
  await back.waitFor({state:"hidden"});
  await until(async () => await zoom(boris) === await zoom(anna), "Return lost the latest frame");
}

async function feedback(anna: Page, boris: Page) {
  const mark = node(anna);
  const key = await mark.getAttribute("data-room-anchor");
  assert(key && /^d:[0-9a-f]{16}:[0-9a-f]{48}$/.test(key));
  const target = pane(boris).locator('[data-room-anchor="' + key + '"]');
  await target.waitFor();
  await mark.hover();
  await frame(anna).locator('[data-card-source="personal"]').waitFor();
  await frame(boris).locator('[data-card-source="leader"]').waitFor();
  await frame(boris).locator(".mx-peer-pointer:visible").first().waitFor();
  await checkMotion(anna,mark,target);
  await mark.click();
  await pane(anna).locator("[data-selected]").waitFor();
  await pane(boris).locator("[data-mx-leader-selection]").waitFor();
  assert.equal(await target.getAttribute("data-mx-leader-selection") !== null, true);
  assert.equal(await pane(boris).locator("[data-selected]").count(), 0);
}

async function denyRecord(anna: Page, boris: Page) {
  // An occurrence that neither server has granted. Even a real click must stay private.
  const key = "d:" + "0".repeat(16) + ":" + "0".repeat(48);
  const target = node(anna);
  const previous = (await target.getAttribute("data-room-anchor"))!;
  await target.evaluate((el, invalid) => el.setAttribute("data-room-anchor", invalid), key);
  await target.click();
  await wait(500);
  assert.equal(await frame(boris).locator(
    '[data-mx-leader-selection], [data-card-source="leader"], .mx-peer-click:visible, .mx-peer-pointer:visible'
  ).count(), 0);
  assert(await stop(boris).isVisible());
  await target.evaluate((el, original) => el.setAttribute("data-room-anchor", original), previous);
  const box = (await pane(anna).boundingBox())!;
  await anna.mouse.click(box.x+box.width-35, box.y+box.height-110);
}

async function revokeComparison(anna: Page, boris: Page, name: string) {
  // The marketplace fixture has both grants. Apply a narrower test reader only to Boris.
  const path = "/diagram_" + name + "?diagram=status&mode=diff&from=" + A;
  await join(anna, boris, path);
  await node(anna).hover();
  await frame(boris).locator('[data-card-source="leader"]').waitFor();
  const api = "**/p/diagram_" + name + "/api/**";
  let denied = 0;
  await boris.route(api, async route => {
    const {pathname, searchParams} = new URL(route.request().url());
    if (!/\/(diagram|detail)$/.test(pathname)) return route.continue();
    if (searchParams.get("mode") === "one" && searchParams.get("at") === A) return route.continue();
    denied++;
    await wait(110);
    await route.fulfill({status:403,json:{error:"unavailable"}}).catch(() => {});
  });
  try {
    await openView(anna, "roles");
    await frame(boris).getByRole("alert").filter({hasText:"unavailable"}).waitFor();
    assert(denied > 0);
    assert(await stop(boris).isVisible());
    await wait(200);
    const stale = '[data-room-anchor], [data-card-source], [data-mx-leader-selection], [data-selected], g.node';
    assert.equal(await frame(boris).locator(stale).count(),0);
  } finally { await boris.unroute(api); }
  await openView(anna, "status");
  await node(boris).waitFor();
  await leave(boris);
  console.log("Passed loss of the second grant during Follow", name);
}

async function split(anna: Page, boris: Page, name: string) {
  const path = "/diagram_" + name + "?diagram=status&mode=side_by_side&from=" + A;
  await join(anna, boris, path);
  const keys: string[] = [];
  for (const side of [0, 1]) {
    const record = (page: Page) => pane(page, side).locator("g.node[data-room-anchor]").filter({hasText:"accepted"}).first();
    await record(anna).waitFor();
    await record(boris).waitFor();
    const token = await record(anna).getAttribute("data-room-anchor");
    assert(token);
    assert.equal(token, await record(boris).getAttribute("data-room-anchor"));
    keys.push(token);
  }
  assert.notEqual(keys[0],keys[1]);
  await boris.setViewportSize({width:390, height:844});
  const flip = boris.locator(".mx-half.phone-shown .mx-flip");
  await flip.waitFor();
  for (const side of ["a","b"]) {
    await flip.locator("button." + side).click();
    await boris.locator(".mx-half.phone-shown .mx-flip ." + side + ".on").waitFor();
  }
  await boris.setViewportSize({width:1050, height:860});
  await leave(boris);
  console.log("Passed split and phone", name);
}

async function drawings(anna: Page, boris: Page, name: string) {
  await Promise.all([anna, boris].map(page => node(page).waitFor()));
  console.log("Follow", name, "Lifecycle");
  await until(() => pane(boris).evaluate(() => Reflect.get(window, "reading") === true), "Following tab was writable");
  const gestures = () => boris.evaluate(() => Reflect.get(window, "gestures") ?? 0);
  const before = await gestures();
  await agree(anna, boris);
  assert.equal(await gestures(), before, "Following echoed a remote gesture");
  await denyRecord(anna, boris);
  await feedback(anna, boris);
  await explore(anna, boris);
  for (const [family, selector] of [
    ["roles", 'g.node[data-room-anchor] title'],
    ["events", "[data-box][data-room-anchor]"],
    ["domain", "g.edge[data-room-anchor]"],
    ["map", "[data-layout-hash] canvas"],
  ]) {
    await openView(anna, family);
    for (const page of [anna, boris]) {
      await page.waitForURL(url => url.pathname === new URL(anna.url()).pathname);
      await pane(page).locator(selector).first().waitFor({state:"attached"});
      assert.equal(await frame(page).locator('[data-shell="bar"]').count(), 1);
    }
    await wait(250);
    await agree(anna, boris);
    assert(await stop(boris).isVisible());
    console.log("Passed", name, family);
  }
}

export async function follow() {
  const browser = await start();
  try {
    const anna = await account(browser, "Anna", 1390);
    await install(anna, "both");
    const boris = await account(browser, "Boris", 1050, anna);
    const vera = await account(browser, "Vera", 1200, anna);
    const writes: string[] = [];
    const errors: string[] = [];
    for (const page of [anna,boris,vera]) page.on("pageerror",e => errors.push(e.message));
    await boris.addInitScript(() => {
      window.addEventListener("message", event => {
        if (event.origin !== location.origin) return;
        if (event.data?.type === "panel.tab") Reflect.set(window, "reading", event.data.context.readOnly);
        if (event.data?.type === "panel.camera" && event.data.personal) {
          Reflect.set(window, "gestures", (Reflect.get(window, "gestures") ?? 0) + 1);
        }
      });
    });
    boris.on("request",request => {
      if (request.url().includes("/p/diagram_") && request.method() !== "GET") writes.push(request.method());
    });
    let disconnect: (() => Promise<void>) | undefined;
    await boris.routeWebSocket("**/presence", route => {
      const upstream = route.connectToServer();
      disconnect = async () => {
        await upstream.close({ code: 1000, reason: "Reconnect" });
        await route.close({ code: 1000, reason: "Reconnect" });
      };
    });
    await vera.goto(workspace + "/diagram_b?diagram=events&at=" + A);
    await pane(vera).locator("[data-box]").first().waitFor();
    await wait(500);
    const independent = [vera.url(), await zoom(vera)];
    await join(anna, boris, "/diagram_a");
    await drawings(anna, boris, "A");
    const drop = disconnect;
    assert(drop);
    await drop();
    await until(async () => disconnect !== drop, "Presence did not reconnect");
    await stop(boris).waitFor();
    const last = boris.url();
    await anna.locator(".mx-tree-button[aria-label=Back]").click();
    await anna.waitForURL(url => url.pathname === new URL(workspace).pathname);
    await anna.locator(".mx-tree-foot .mx-node").first().click();
    await anna.locator(".mx-tree-scroll .mx-node", {hasText:"Users"}).click();
    await anna.waitForURL(u => u.pathname.endsWith("/core/settings/users"));
    await wait(550);
    assert.equal(boris.url(),last);
    assert(await stop(boris).isVisible());
    console.log("Passed administrative page denial");
    await anna.locator(".mx-tree-button[aria-label=Back]").click();
    await anna.waitForURL(url => url.pathname === new URL(workspace).pathname);
    await select(anna, "B");
    await boris.waitForURL(u => u.pathname.endsWith("/diagram_b"));
    await drawings(anna, boris, "B");
    assert.deepEqual([vera.url(), await zoom(vera)], independent);
    assert.equal(await frame(vera).locator('[data-mx-leader-selection],[data-card-source="leader"]').count(), 0);
    await leave(boris);
    for (const name of ["a","b"]) {
      await split(anna,boris,name);
      await revokeComparison(anna,boris,name);
    }
    assert.deepEqual(writes, []);
    assert.deepEqual(errors, []);
    console.log("Passed Follow, reconnect and Stop in both packages");
  } finally { await browser.close(); }
}
