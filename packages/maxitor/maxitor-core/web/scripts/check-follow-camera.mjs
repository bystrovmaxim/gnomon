// The two accounts must have access to the same populated page on the local stand.
import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";
import { checkHandover } from "./follow-handover-checks.mjs";
import { checkPointers } from "./follow-pointer-checks.mjs";
import { checkCards } from "./follow-card-checks.mjs";
import { chromium } from "playwright";

const origin = process.env.MAXITOR_STAND_URL ?? "http://localhost:3000";
const route = process.env.MAXITOR_CAMERA_PATH ?? "/w/demo/core/settings/users";
const phone = process.argv.includes("--phone");
const leaderName = process.env.MAXITOR_LEADER_NAME ?? "Demo";
const browser = await chromium.launch({channel: process.env.MAXITOR_CHROME_CHANNEL});
const sockets = new WeakMap();
async function open(prefix, width) {
  const context = await browser.newContext({baseURL: origin, viewport: {width, height: 840}, hasTouch: width < 600});
  const response = await context.request.post("/api/v1/sign-in/password", {headers: {origin}, data: {
    email: process.env[prefix + "_EMAIL"], password: process.env[prefix + "_PASSWORD"],
  }});
  assert(response.ok(), "Login returned " + response.status());
  await context.addCookies([{name: "__Host-maxitor_session", value: (await response.json()).session_token,
    url: "https://" + new URL(origin).host + "/", secure: true, httpOnly: true}]);
  const page = await context.newPage();
  page.on("websocket", socket => {
    if (new URL(socket.url()).pathname.endsWith("/presence")) sockets.set(page, socket);
  });
  await page.goto(route);
  return page;
}
async function read(canvas) {
  return canvas.evaluate(el => {
    const m = new DOMMatrix(getComputedStyle(el.querySelector(".mx-canvas-scene")).transform);
    return [(el.clientWidth / 2 - m.e) / m.a, (el.clientHeight / 2 - m.f) / m.d, m.a];
  });
}
function same(a, b) { return a.every((v, i) => Math.abs(v - b[i]) < 0.01); }
async function expectFrame(canvas, expected) {
  for (let i = 0; i < 65; i++) {
    if (same(await read(canvas), expected)) return;
    await delay(100);
  }
  assert.deepEqual(await read(canvas), expected);
}
async function move(canvas, key) {
  await canvas.focus();
  await canvas.press(key);
}
async function check() {
  const leader = await open("MAXITOR_LEADER", 1340);
  const follower = await open("MAXITOR_FOLLOWER", phone ? 390 : 1120);
  const compared = new URL(route, origin).searchParams.get("mode") === "side_by_side";
  const pane = (page, i) => page.frameLocator("iframe.mx-panel-frame").nth(i).getByRole("application").first();
  const index = compared ? 1 : 0;
  const a = pane(leader, index), b = pane(follower, index);
  await a.waitFor(); await b.waitFor();
  for (const page of [leader, follower]) {
    const cookies = page.getByRole("dialog", {name:"Cookies"});
    if (await cookies.isVisible()) await cookies.getByRole("button", {name:"Accept", exact:true}).click();
  }
  const card = follower.getByRole("group", {name: leaderName, exact: true});
  const person = follower.getByRole("button", {name: "View " + leaderName, exact: true});
  async function choose() {
    if (phone) {
      await follower.getByRole("button", {name: "More people on this page"}).click();
      await follower.getByRole("group", {name: "People on this page"}).getByRole("button", {name: new RegExp(leaderName)}).click();
    } else await person.click();
  }
  const users = new URL(route, origin).pathname.endsWith("/core/settings/users");
  const content = page => page.frameLocator("iframe.mx-panel-frame").nth(index);
  if (process.argv.includes("--take-lead")) {
    await checkHandover({leader, follower, phone, users, choose, card, sockets, compared});
    console.log(route, phone ? "phone" : "desktop", "— hand-over verified");
    return;
  }
  let draft, scroll;
  const cards = process.argv.includes("--cards");
  const pointers = process.argv.includes("--pointers");
  if (!pointers && !cards && users && !compared && !phone) {
    await leader.setViewportSize({width:1340, height:430});
    await content(leader).getByRole("button", {name:"Invite", exact:true}).click();
    draft = content(leader).getByRole("textbox", {name:"Job title (optional)"});
    await draft.fill("Unsaved camera check");
    scroll = await draft.evaluate(input => {
      input.setSelectionRange(2, 8);
      const dialog = input.closest('[role="dialog"]');
      dialog.scrollTop = 60;
      return dialog.scrollTop;
    });
    assert(scroll > 0, "The fixture requires a scrollable editor");
  }
  await choose();
  await card.getByRole("button", {name:"Follow", exact:true}).click();
  const stop = follower.getByRole("button", {name: "Following " + leaderName + (phone ? " · actions" : " · Stop")});
  await stop.waitFor({timeout:10000}).catch(async error => {
    console.error("Follow state:", await follower.locator(".mx-people").innerText());
    throw error;
  });
  if (pointers) {
    await checkPointers({leader, follower, phone, compared, socket:sockets.get(follower)});
    console.log(route, phone ? "phone" : "desktop", "— private pointer geometry verified");
    return;
  }
  if (cards) {
    await checkCards(leader, follower, index, phone, process.argv.includes("--private-draft"), sockets.get(follower));
    console.log(route, phone ? "phone" : "desktop", "— shared card checks passed");
    return;
  }
  if (draft) {
    assert.deepEqual(await draft.evaluate(input => [input.value, input.selectionStart, input.selectionEnd,
      input === input.ownerDocument.activeElement, input.closest('[role="dialog"]').scrollTop]), ["Unsaved camera check", 2, 8, true, scroll]);
    await draft.press("Escape");
    await draft.waitFor({state:"hidden"});
    await leader.setViewportSize({width:1340,height:840});
    const user = content(follower).getByRole("button", {name:"Open user " + leaderName});
    await user.click();
    const dialog = content(follower).getByRole("dialog");
    await dialog.waitFor();
    await dialog.getByRole("button", {name:"Close"}).press("Escape");
    await dialog.waitFor({state:"hidden"});
    assert.equal(await follower.getByRole("dialog", {name:"Stop following?"}).count(), 0);
  }
  const target = follower.getByRole("button", {name: "Return to " + leaderName + "’s view"});
  await move(a, "ArrowRight"); await move(a, "+");
  await expectFrame(b, await read(a));
  await choose();
  await card.waitFor();
  await follower.keyboard.press("Escape");
  assert.equal(await target.count(), 0);
  const before = await read(b);
  if (users && compared) {
    const filters = content(follower).getByRole("complementary", {name:"Filters"});
    await filters.hover();
    await follower.mouse.wheel(0, 160);
    await delay(180);
    assert(same(before, await read(b)), "Scrolling the filters moved the canvas");
    assert.equal(await target.count(), 0);
  }
  if (phone) await content(follower).getByRole("button", {name:"Zoom in", exact:true}).tap();
  else await move(b, "ArrowDown");
  await target.waitFor();
  const loose = await read(b);
  assert(!same(before, loose));
  await move(a, "ArrowLeft"); await move(a, "-");
  await delay(450);
  assert(same(loose, await read(b)), "Detached camera moved with the leader");
  assert.equal(await target.count(), 1);
  if (users) {
    if (compared) {
      const filters = content(leader).getByRole("complementary", {name:"Filters"});
      const toggle = filters.locator(".mx-filters-button");
      if (await toggle.isVisible() && await toggle.getAttribute("aria-expanded") === "false") await toggle.click();
      await filters.getByRole("checkbox").first().click();
      await follower.waitForURL(url => url.searchParams.has("changes"));
    } else {
      await content(leader).getByRole("searchbox").fill(leaderName);
      await follower.waitForURL(url => url.searchParams.get("search") === leaderName);
    }
    assert.equal(await target.count(), 1);
    await move(a, "ArrowRight");
  }
  await target.click();
  await expectFrame(b, await read(a));
  if (compared && !phone) {
    const left = pane(leader, 0);
    const right = await read(b);
    await move(left, "ArrowUp");
    await expectFrame(pane(follower, 0), await read(left));
    assert(same(right, await read(b)), "A camera move changed pane B");
  }
  await stop.click();
  if (phone) await follower.getByRole("dialog", {name:"Following " + leaderName}).getByRole("button", {name:"Stop following"}).click();
  await follower.getByRole("button", {name:"Stop following", exact:true}).click();
  await stop.waitFor({state:"hidden"});
  const last = await read(b);
  await move(a, "ArrowRight");
  await delay(450);
  assert(same(last, await read(b)), "Stopping moved the follower's camera");
  console.log(route, phone ? "phone" : "desktop", "— camera followed, detached, returned and stopped");
}
try { await check(); } finally { await browser.close(); }
