// The two accounts must have access to the same populated page on the local stand.
import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";
import { checkNotices } from "./follow-notification-checks.mjs";
import { checkToolbar } from "./follow-toolbar-checks.mjs";
import { checkReload, watchReload } from "./follow-reload-checks.mjs";
import { checkAttention } from "./follow-attention-checks.mjs";
import { checkHandover } from "./follow-handover-checks.mjs";
import { checkPointers } from "./follow-pointer-checks.mjs";
import { checkForms, expectGeometry } from "./follow-form-checks.mjs";
import { checkCards } from "./follow-card-checks.mjs";
import { chromium } from "playwright";

const origin = process.env.MAXITOR_STAND_URL ?? "http://localhost:3000";
const route = process.env.MAXITOR_CAMERA_PATH ?? "/w/demo/core/settings/users";
const phone = process.argv.includes("--phone");
const toolbar = process.argv.includes("--toolbar");
const retina = process.argv.includes("--forms") && process.argv.includes("--retina");
const leaderName = process.env.MAXITOR_LEADER_NAME ?? "Demo";
const browser = await chromium.launch({channel: process.env.MAXITOR_CHROME_CHANNEL});
const leaderBrowser = process.env.MAXITOR_LEADER_BROWSER_PATH
  ? await chromium.launch({executablePath: process.env.MAXITOR_LEADER_BROWSER_PATH})
  : browser;
const sockets = new WeakMap();
const links = new WeakMap();
const reload = process.argv.includes("--reload");
const slowFirstPane = reload && process.argv.includes("--slow-first-pane");
let allowFirstPane;
const checkReconnect = process.argv.includes("--reconnect");
async function open(prefix, width) {
  const context = await (prefix === "MAXITOR_LEADER" ? leaderBrowser : browser).newContext({
    baseURL: origin, viewport: {width, height: 840}, hasTouch: width < 600,
    // Compare forms at the same native scale. The toolbar check only magnifies the viewer.
    deviceScaleFactor: retina || (toolbar && prefix === "MAXITOR_FOLLOWER") ? 2 : 1,
  });
  const response = await context.request.post("/api/v1/sign-in/password", {headers: {origin}, data: {
    email: process.env[prefix + "_EMAIL"], password: process.env[prefix + "_PASSWORD"],
  }});
  assert(response.ok(), "Login returned " + response.status());
  await context.addCookies([{name: "__Host-maxitor_session", value: (await response.json()).session_token,
    url: "https://" + new URL(origin).host + "/", secure: true, httpOnly: true}]);
  const page = await context.newPage();
  if (checkReconnect) {
    await page.routeWebSocket("**/presence", route => {
      const upstream = route.connectToServer();
      links.set(page, async () => {
        await upstream.close({code:1000, reason:"test reconnection"});
        await route.close({code:1000, reason:"test reconnection"});
      });
    });
  }
  page.on("websocket", socket => {
    if (new URL(socket.url()).pathname.endsWith("/presence")) sockets.set(page, socket);
  });
  if (reload) await watchReload(page);
  if (slowFirstPane && prefix === "MAXITOR_FOLLOWER") {
    const gate = new Promise(resolve => { allowFirstPane = resolve; });
    await page.route(url => url.searchParams.get("_side") === "a", async request => {
      await gate;
      await request.continue();
    }, {times:1});
  }
  await page.goto(route, {waitUntil:slowFirstPane ? "domcontentloaded" : "load"});
  return page;
}
async function read(canvas) {
  return canvas.evaluate(el => {
    const m = new DOMMatrix(getComputedStyle(el.querySelector(".mx-canvas-scene")).transform);
    return [m.e, m.f, m.a];
  });
}
function same(a, b) { return a.length === b.length && a.every((v, i) => v === b[i]); }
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
  if (process.argv.includes("--attention") && !phone && !compared && new URL(route, origin).pathname.endsWith("/core/settings/users")) {
    const tree = follower.locator(".mx-tree:not(.drawer)");
    await tree.getByRole("link", {name:"Plugins"}).click();
    await follower.waitForURL("**/core/settings/plugins");
    await tree.getByRole("link", {name:"Users"}).click();
    await follower.waitForURL("**/core/settings/users");
    await b.waitFor();
  }
  const card = follower.getByRole("group", {name: leaderName, exact: true});
  const person = follower.getByRole("button", {name: "View " + leaderName, exact: true});
  async function choose() {
    if (phone && !await person.isVisible()) {
      await follower.getByRole("button", {name: "More people on this page"}).click();
      await follower.getByRole("group", {name: "People on this page"}).getByRole("button", {name: new RegExp(leaderName)}).click();
    } else await person.click();
  }
  const users = new URL(route, origin).pathname.endsWith("/core/settings/users");
  const content = page => page.frameLocator("iframe.mx-panel-frame").nth(index);
  const stop = follower.getByRole("button", {name: phone ? `Following ${leaderName} · actions` : "Stop", exact:true});
  if (process.argv.includes("--header")) {
    const name = (await follower.locator(".mx-avatar").getAttribute("title")).split("\n")[0];
    const self = leader.getByRole("button", {name:"View " + leaderName, exact:true});
    const notice = leader.getByRole("status").filter({hasText:name + " started following you"});
    await person.waitFor();
    await leader.getByRole("button", {name:"View " + name, exact:true}).waitFor();
    for (const page of [leader, follower]) {
      assert.equal(await page.locator(".mx-person").count(), 1);
      const [people, moment, profile] = await Promise.all([".mx-people", ".mx-pill", ".mx-avatar"]
        .map(selector => page.locator(selector).first().boundingBox()));
      assert(people.x + people.width <= moment.x && moment.x + moment.width <= profile.x);
      assert(profile.x + profile.width <= page.viewportSize().width);
    }
    async function start() {
      await choose();
      await card.getByRole("button", {name:"Follow", exact:true}).click();
      await self.locator("small").filter({hasText:/^1$/}).waitFor({timeout:5000});
      await notice.waitFor();
      assert.equal(await notice.count(), 1);
      assert.equal(await notice.textContent(), name + " started following you");
    }
    async function finish() {
      await stop.click();
      if (phone) {
        const actions = follower.getByRole("dialog", {name:"Following " + leaderName});
        await actions.getByRole("button", {name:"Take lead", exact:true}).waitFor();
        await actions.getByRole("button", {name:"Stop following"}).click();
      }
      await follower.getByRole("button", {name:"Stop following", exact:true}).click();
      await self.waitFor({state:"hidden"});
      await stop.waitFor({state:"hidden"});
      assert.equal(await follower.locator(".mx-people .mx-presence-notice").count(), 0, "Stop should finish silently");
    }
    const dismiss = leader.getByRole("button", {name:/Dismiss notification: .* started following you/});
    await start();
    await stop.waitFor();
    const status = follower.locator(".mx-follow-status");
    const take = follower.getByRole("button", {name:"Take lead", exact:true});
    if (phone) {
      assert(!await status.isVisible());
      assert(!await take.isVisible());
    } else {
      assert.equal(await status.textContent(), "Following " + leaderName);
      await status.locator("strong").click();
      assert.equal(await follower.getByRole("dialog", {name:"Stop following?"}).count(), 0);
      assert(await stop.isVisible());
    }
    const row = phone ? [stop] : [stop, take];
    const original = follower.viewportSize();
    for (const width of phone ? [320, 360, original.width] : [761, 866, original.width]) {
      await follower.setViewportSize({...original, width});
      const pill = await follower.locator(".mx-pill").boundingBox();
      let right = 0;
      for (const action of row) {
        const box = await action.boundingBox();
        assert.deepEqual([box.y, box.height], [pill.y, pill.height], "Follow actions align exactly with the time control");
        assert(box.x > right && box.x + box.width <= pill.x);
        right = box.x + box.width;
      }
      const profile = await follower.locator(".mx-avatar").boundingBox();
      assert(pill.width > 0 && pill.x + pill.width <= profile.x && profile.x + profile.width <= width);
      const time = follower.locator(".mx-pill-main");
      assert(await time.evaluate(el => el.scrollWidth <= el.clientWidth), "The time control fits at " + width);
      const label = time.locator(".mx-pill-name");
      if (await label.textContent() === "Now") {
        assert(await label.evaluate(el => el.scrollWidth <= el.clientWidth), "Now must be fully visible at " + width);
      }
    }
    await checkNotices(leader, follower, notice, phone);
    if (checkReconnect) {
      await links.get(leader)();
      await delay(1500);
      await self.waitFor();
    }
    await finish();
    // Undismissed notices must survive a fresh connection without multiplying.
    await start();
    await finish();
    await leader.reload();
    await notice.waitFor({timeout:5000});
    assert.equal(await notice.count(), 1);
    await dismiss.click();
    await notice.waitFor({state:"hidden"});
    await start();
    await dismiss.click();
    await finish();
    await leader.reload();
    await leader.getByRole("button", {name:"View " + name, exact:true}).waitFor();
    assert.equal(await notice.count(), 0);
    console.log("Header alignment, independent actions, silent stop, notices and rejoin passed", phone ? "phone" : "desktop");
    return;
  }
  if (process.argv.includes("--take-lead")) {
    await checkHandover({leader, follower, phone, users, choose, card, sockets, compared});
    console.log(route, phone ? "phone" : "desktop", "— hand-over verified");
    return;
  }
  let draft, scroll;
  const cards = process.argv.includes("--cards");
  const pointers = process.argv.includes("--pointers");
  const attention = process.argv.includes("--attention");
  if (!reload && !attention && !pointers && !cards && users && !compared && !phone) {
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
  if (slowFirstPane) {
    assert(compared);
    await follower.locator("iframe.mx-panel-frame.waiting").first().waitFor({state:"attached",timeout:3000});
  }
  await card.getByRole("button", {name:"Follow", exact:true}).click();
  if (slowFirstPane) {
    await delay(120);
    allowFirstPane();
  }
  await stop.waitFor({timeout:10000}).catch(async error => {
    console.error("Follow state:", await follower.locator(".mx-people").innerText());
    throw error;
  });
  if (reload) {
    await checkReload({leader, follower, users, phone, compared, stop, leaderName, pane, read, move, expectFrame});
    return;
  }
  if (attention) {
    await checkAttention({leader, follower, users, phone, compared, stop, leaderName, sockets});
    return;
  }
  if (process.argv.includes("--forms")) {
    await checkForms(leader, follower, content, sockets);
    return;
  }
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
    const sharedInvite = content(follower).getByRole("dialog", {name:/Invite to/});
    await sharedInvite.waitFor();
    await expectGeometry(content(leader).getByRole("dialog", {name:/Invite to/}), sharedInvite);
    const peerField = sharedInvite.locator('input[maxlength="160"]');
    for (const value of ["Unsaved camera check", "Updated in the open form", ""]) {
      if (await draft.inputValue() !== value) await draft.fill(value);
      for (let i = 0; i < 65 && await peerField.inputValue() !== value; i++) await delay(100);
      assert.equal(await peerField.inputValue(), value);
    }
    assert.equal(await sharedInvite.locator("[inert]").count(), 1);
    await draft.press("Escape");
    await sharedInvite.waitFor({state:"hidden"});
    const sharedUser = content(follower).getByRole("dialog", {name:"User " + leaderName});
    await content(leader).getByRole("button", {name:"Open user " + leaderName}).click();
    await sharedUser.waitFor();
    await content(leader).getByRole("dialog", {name:"User " + leaderName}).getByRole("button", {name:"Close"}).click();
    await sharedUser.waitFor({state:"hidden"});
    const profile = leader.locator("button.mx-avatar");
    await profile.click();
    const peerProfile = follower.locator(".mx-menu[inert]").filter({hasText:"Organizations"});
    await peerProfile.waitFor();
    await profile.click();
    await peerProfile.waitFor({state:"hidden"});
    const timeButton = leader.locator(".mx-pill").getByRole("button", {name:/Now/}).first();
    await timeButton.click();
    const scale = follower.locator('[role="dialog"][aria-label="Pick a moment"][inert]');
    await scale.waitFor();
    await leader.getByRole("button", {name:"Reading the scale"}).click();
    await scale.locator(".mx-legend").waitFor();
    await timeButton.click();
    await scale.waitFor({state:"hidden"});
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
  if (users && !phone && !compared) {
    const initial = await read(b);
    const field = await b.boundingBox();
    const x = field.x + 72, y = field.y + field.height - 120;
    await follower.mouse.move(x, y);
    await follower.mouse.down();
    await follower.mouse.move(x + 93, y - 38, {steps:6});
    await follower.mouse.up();
    await target.waitFor({state:"visible", timeout:4000});
    assert.equal(await target.count(), 1);
    assert(await target.isEnabled());
    assert(await stop.isVisible());
    const local = await read(b);
    assert(!same(initial, local));
    await move(a, "ArrowUp");
    await move(a, "+");
    const current = await read(a);
    assert.notEqual(current[2], initial[2]);
    await delay(450);
    assert.deepEqual(await read(b), local);
    await target.click();
    await target.waitFor({state:"hidden", timeout:4000});
    await expectFrame(b, current);
    await move(a, "-");
    await move(a, "ArrowDown");
    await expectFrame(b, await read(a));
    assert(await stop.isVisible());
    console.log("Follower drag exposed Return. One click restored the latest leader pan, zoom and live updates");
  }
  const before = await read(b);
  if (compared) {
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
  await checkToolbar(follower, target, toolbar);
  const loose = await read(b);
  assert(!same(before, loose));
  await move(a, "ArrowLeft"); await move(a, "-");
  await delay(450);
  assert(same(loose, await read(b)), "Detached camera moved with the leader");
  assert.equal(await target.count(), 1);
  if (users || compared) {
    if (compared) {
      const filters = content(leader).getByRole("complementary", {name:"Filters"});
      const toggle = filters.locator(".mx-filters-button");
      if (await toggle.isVisible() && await toggle.getAttribute("aria-expanded") === "false") await toggle.click();
      await filters.getByRole("checkbox").first().click();
      await follower.waitForURL(url => url.searchParams.has(users ? "changes" : "change"));
    } else {
      await content(leader).getByRole("searchbox").fill(leaderName);
      await follower.waitForURL(url => url.searchParams.get("search") === leaderName);
    }
    assert.equal(await target.count(), 1);
    await move(a, "ArrowRight");
  }
  // The untouched comparison pane must acknowledge the new filters even if its
  // previous camera came from the leader and local motion affected only B.
  if (compared && !phone) await move(pane(leader, 0), "ArrowDown");
  await target.click();
  await target.waitFor({state:"hidden",timeout:4000});
  await expectFrame(b, await read(a));
  if (compared && !phone) {
    const left = pane(leader, 0);
    await expectFrame(pane(follower, 0), await read(left));
    const right = await read(b);
    await move(left, "ArrowUp");
    await expectFrame(pane(follower, 0), await read(left));
    assert(same(right, await read(b)), "A camera move changed pane B");
    assert.equal(await target.count(), 0);
    console.log("Both comparison panes returned after the filter change and kept separate camera positions");
  }
  if (users && !phone && !compared) {
    const fieldBox = await b.boundingBox();
    const clickX = fieldBox.x + 64, clickY = fieldBox.y + fieldBox.height - 120;
    await content(follower).getByRole("searchbox").click();
    await follower.mouse.move(clickX, clickY);
    await follower.mouse.down();
    await follower.mouse.move(clickX + 2, clickY + 1);
    await follower.mouse.up();
    await move(a, "ArrowLeft");
    await expectFrame(b, await read(a));
    assert.equal(await target.count(), 0, "A click with two pixels of pointer jitter detached the camera");
    if (checkReconnect) {
      for (const page of [follower, leader]) {
        const disconnect = links.get(page);
        assert(disconnect);
        await disconnect();
        for (let i = 0; i < 60 && links.get(page) === disconnect; i++) await delay(100);
        assert.notEqual(links.get(page), disconnect, "The tab did not reconnect");
        await stop.waitFor();
        await move(a, "ArrowRight");
        await expectFrame(b, await read(a));
        assert.equal(await target.count(), 0, "Reconnection detached the camera");
      }
      console.log("Both presence sockets recovered without pressing Follow again");
    }
    const beforeDrag = await read(a);
    const box = await a.boundingBox();
    assert(box);
    const x = box.x + box.width / 2, y = box.y + box.height * 0.8;
    await leader.mouse.move(x, y);
    await leader.mouse.down();
    await leader.mouse.move(x + 80, y - 45, { steps: 8 });
    await leader.mouse.up();
    const dragged = await read(a);
    assert(!same(beforeDrag, dragged), "Dragging the leader's canvas should move it");
    await expectFrame(b, dragged);
    await content(leader).getByRole("button", { name: "Zoom in", exact: true }).click();
    const zoomed = await read(a);
    assert(zoomed[2] > dragged[2]);
    await expectFrame(b, zoomed);
    // Compare the rendered records in local CSS pixels, including the identity column.
    const cells = page => content(page).locator(".user-directory thead th").evaluateAll(nodes => {
      const origin = nodes[0].closest(".mx-canvas").getBoundingClientRect();
      return nodes.map(node => {
        const rect = node.getBoundingClientRect();
        return [rect.left - origin.left, rect.top - origin.top, rect.width, rect.height];
      });
    });
    async function tabOffsets(page) {
      return content(page).locator(".mx-layer-pill").evaluate(pill => {
        const rect = element => element.getBoundingClientRect();
        const search = rect(document.querySelector(".directory-toolbar .search"));
        const table = rect(document.querySelector(".user-directory"));
        return Array.from(pill.querySelectorAll("button"), button => {
          const tab = rect(button);
          return [search.left - tab.right, search.top - tab.top, table.left - tab.left, table.top - tab.bottom];
        });
      });
    }
    async function checkAlignment(label) {
      let drift, consecutiveMatches = 0;
      for (let attempt = 0; attempt < 65; attempt++) {
        const [expected, actual, tabs, peerTabs] = await Promise.all([
          cells(leader), cells(follower), tabOffsets(leader), tabOffsets(follower),
        ]);
        assert.equal(expected.length, 6, "Users must display all six columns");
        assert.equal(actual.length, expected.length);
        assert.equal(tabs.length, 3, "Users, Invitations and History must be present");
        assert.equal(peerTabs.length, tabs.length);
        const actualGeometry = [...actual, ...peerTabs];
        drift = Math.max(...[...expected, ...tabs].flatMap((rect, i) =>
          rect.map((n, j) => Math.abs(actualGeometry[i][j] - n))));
        consecutiveMatches = drift === 0 ? consecutiveMatches + 1 : 0;
        if (consecutiveMatches === 3) break;
        await delay(100);
      }
      assert(consecutiveMatches === 3, `Users table or tab-to-content offset differs by ${drift} CSS px after ${label}`);
      console.log(label, "— maximum table and tab-to-content discrepancy:", drift, "CSS px");
      assert.equal(await target.count(), 0, "Resizing detached the follower");
    }
    const savedViewport = follower.viewportSize();
    for (const width of [390, 860, savedViewport.width]) {
      await follower.setViewportSize({ width, height: 730 });
      await expectFrame(b, zoomed);
      await checkAlignment("follower width " + width);
    }
    await follower.setViewportSize(savedViewport);
    const scenePosition = await read(a);
    const leaderViewport = leader.viewportSize();
    for (const width of [390, 920, leaderViewport.width]) {
      await leader.setViewportSize({width, height:width === leaderViewport.width ? leaderViewport.height : 680});
      await expectFrame(a, scenePosition);
      await expectFrame(b, scenePosition);
      await checkAlignment("leader width " + width);
    }
    // Measure the literal 400 CSS pixel translation at 1:1. At a fractional zoom Chromium
    // converts each end of a transformed rectangle to a float separately.
    await move(a, "-");
    const unit = await read(a);
    assert.equal(unit[2], 1);
    await expectFrame(b, unit);
    const initialCells = await cells(leader);
    await a.hover({position:{x:80,y:400}});
    await leader.mouse.wheel(400, 0);
    const panned = [unit[0] - 400, unit[1], unit[2]];
    await expectFrame(a, panned);
    await expectFrame(b, panned);
    const pannedCells = await cells(leader);
    initialCells.forEach((cell, i) => {
      assert.equal(pannedCells[i][0] - cell[0], -400, `Column ${i + 1} must pan with the table`);
    });
    await checkAlignment("horizontal pan after resize");
    // Reproduce side-by-side windows with the search box just beyond History.
    await leader.setViewportSize({width:866, height:730});
    await follower.setViewportSize({width:925, height:730});
    await checkAlignment("two desktop windows of different widths");
    const gap = (await tabOffsets(leader))[2][0];
    const beforeAlignment = await read(a);
    const delta = Math.round(gap) - 2;
    await a.hover({position:{x:80,y:400}});
    await leader.mouse.wheel(delta, 0);
    const besideHistory = [beforeAlignment[0] - delta, beforeAlignment[1], beforeAlignment[2]];
    await expectFrame(a, besideHistory);
    await expectFrame(b, besideHistory);
    assert.equal((await tabOffsets(leader))[2][0], gap - delta, "Search must sit beside History");
    await checkAlignment("search beside History after horizontal pan");
    await leader.setViewportSize(leaderViewport);
    await follower.setViewportSize(savedViewport);
    for (const [label, value] of [["Invitations", "invitations"], ["History", "history"], ["Users", null]]) {
      const option = page => content(page).getByRole("radio", { name: new RegExp("^" + label) });
      await option(leader).click();
      await follower.waitForURL(url => url.searchParams.get("tab") === value, { timeout: 10000 });
      await content(follower).locator('button[role="radio"][aria-checked="true"]').filter({hasText:label}).waitFor();
    }
    const otherTab = await leader.context().newPage();
    try {
      const organization = new URL(leader.url());
      organization.pathname = organization.pathname.replace(/users$/, "organization");
      organization.search = "";
      await otherTab.goto(organization.href);
      await otherTab.bringToFront();
      await content(otherTab).getByRole("button", { name: "Zoom in", exact: true }).click();
      await follower.waitForURL(url => url.pathname === organization.pathname, { timeout: 10000 });
      await expectFrame(b, await read(pane(otherTab, 0)));
      await leader.bringToFront();
      await content(leader).getByRole("radio", { name: "History", exact: true }).click();
      await follower.waitForURL(url => url.pathname.endsWith("/settings/users") && url.searchParams.get("tab") === "history", { timeout: 10000 });
    } finally {
      await otherTab.close();
    }
    console.log("Mouse drag, zoom, Users layers and switching the leader’s browser tab followed");
  }
  await stop.click();
  if (phone) await follower.getByRole("dialog", {name:"Following " + leaderName}).getByRole("button", {name:"Stop following"}).click();
  await follower.getByRole("button", {name:"Stop following", exact:true}).click();
  await stop.waitFor({state:"hidden"});
  if (users && !compared) {
    const layers = content(follower).locator(".mx-layer-pill");
    await layers.evaluate(element => new Promise((resolve, reject) => {
      const deadline = performance.now() + 5000;
      function checkCentre() {
        const rect = element.getBoundingClientRect();
        if (rect.left + rect.width / 2 === innerWidth / 2) return resolve(true);
        if (performance.now() > deadline) return reject(new Error("Stop must restore the local tab centre"));
        requestAnimationFrame(checkCentre);
      }
      checkCentre();
    }));
  }
  const last = await read(b);
  await move(a, "ArrowRight");
  await delay(450);
  assert(same(last, await read(b)), "Stopping moved the follower's camera");
  console.log(route, phone ? "phone" : "desktop", "— camera followed, detached, returned and stopped");
}
try { await check(); } finally {
  if (leaderBrowser !== browser) await leaderBrowser.close();
  await browser.close();
}
