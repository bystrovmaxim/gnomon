// Two ordinary installs on the local events stand. All writes belong to fresh fixture organizations.
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { setTimeout as delay } from "node:timers/promises";
import { assertIcons } from "./audit-icons.mjs";

const frame = page => page.frameLocator("iframe.mx-panel-frame");
const button = (parent, name) => parent.getByRole("button", { name, exact: true });
const heading = (page, name) => frame(page).getByRole("heading", { name, exact: true });
const installed = (panel, name) => panel.locator(".prow").filter({ has: button(panel, name) });
const node = (page, title) => page.locator(".mx-node").filter({ hasText: title });
const ready = page => page.locator("iframe.mx-panel-frame:not(.waiting)").waitFor({ timeout: 30_000 });

async function post(context, path, data, headers = {}) {
  const response = await context.request.post(path, { data, headers });
  assert.equal(response.status(), 200, `${path} returned ${response.status()}`);
  return response.json();
}

async function account(context, name, codeFor) {
  const email = name + "@example.com";
  const start = Date.now() - 1000;
  const password = randomUUID() + "Aa9!";
  await post(context, "/api/v1/sign-up", { email, password });
  const code = await codeFor(email, start);
  const { consent_token } = await post(context, "/api/v1/sign-up/confirm", { email, code });
  const { session_token } = await post(context, "/api/v1/account", { consent_token, name, accepted: true });
  await context.addCookies([{
    name: "__Host-maxitor_session", value: session_token, url: "https://localhost/", secure: true, httpOnly: true,
  }]);
  return email;
}

async function workspace(owner, member, email, code) {
  await post(owner, "/api/v1/organizations", { name: code, code });
  const { binding } = await post(owner, "/api/v1/presence/bind", { code });
  const headers = { "x-maxitor-tab": binding, "x-maxitor-tab-revision": "0" };
  const { invitation } = await post(owner, "/api/v1/organizations/invitations", { code, email, is_admin: false }, headers);
  await post(member, "/api/v1/invitations/accept", { invitation_id: invitation.id });
  const root = "/w/" + code;
  assert.equal((await member.request.get(`/api/v1/organizations/${code}/plugins`)).status(), 404);
  const admin = await owner.newPage();
  await admin.goto(root + "/core/settings/plugins");
  const panel = frame(admin);
  await panel.getByRole("radio", { name: /Installed/, checked: true }).waitFor();
  assert.equal(await panel.locator(".prow").count(), 0);
  return { owner, member, admin, panel, code, root, headers };
}

async function install({ panel, code, owner }, title, connects) {
  await panel.getByRole("radio", { name: /Marketplace/ }).click();
  const card = panel.locator(".mcard").filter({ has: panel.locator(".ptitle", { hasText: new RegExp("^" + title) }) });
  const install = button(card, "Install");
  await install.press("Enter");
  const confirm = button(panel, "Install " + title);
  await confirm.waitFor();
  if (connects) {
    const effect = panel.locator(".plugin-effects");
    await effect.getByText("Connected", { exact: true }).waitFor();
    await effect.getByText("Visible", { exact: true }).waitFor();
    await button(panel, "Cancel").click();
    const list = await (await owner.request.get(`/api/v1/organizations/${code}/plugins`)).json();
    assert.equal(list.installed.length, 1);
    await install.click();
    await effect.getByText("Connected", { exact: true }).waitFor();
  }
  await confirm.click();
  const row = installed(panel, title);
  await row.locator(".stt.enabled, .stt.failed").waitFor({ timeout: 300_000 });
  assert.equal(await row.locator(".stt.failed").count(), 0);
  assert.equal(await panel.locator(".prow").count(), connects ? 2 : 1);
  console.log(`${code} installed ${title}`);
}

async function waitForRunner(context, path) {
  for (let i = 0; i < 300; i++) {
    const response = await context.request.get(path, { headers: { "Sec-Fetch-Dest": "iframe" } });
    if (![502, 503].includes(response.status())) {
      assert.equal(response.status(), 200, path);
      return;
    }
    await delay(1000);
  }
  throw new Error("Runner did not start " + path);
}

async function items({ owner, code, headers }) {
  const api = `/p/notes/api/${code}`;
  await waitForRunner(owner, api + "/lists/list_items");
  const rows = [];
  for (const name of ["Cedar", "Maple"]) {
    const title = code + " " + name;
    const { item_id } = await post(owner, api + "/items", { title }, headers);
    rows.push({ key: item_id, title });
  }
  return rows;
}

async function overview(page, root) {
  await page.goto(root);
  await node(page, "Dashboard").first().press("Enter");
  await heading(page, "Overview").waitFor();
  await button(page, "Back").click();
  await node(page, "Dashboard").first().waitFor();
  await page.locator(".mx-level-head").waitFor({ state: "detached" });
}

async function visit(page, root, items, connected) {
  await page.goto(root);
  await node(page, "Notes").first().click();
  await page.locator(".mx-level-head", { hasText: "Notes" }).waitFor();
  for (const { title, key } of items) {
    const links = page.locator(`a.mx-node[href*="/items/${key}"]`);
    const dashboard = page.locator(`a.mx-node[href="${root}/dashboard/items/${key}"]`);
    if (!await links.count()) await node(page, title).click();
    await links.first().waitFor();
    assert.deepEqual((await links.allTextContents()).map(s => s.trim()),
      connected ? ["Draft", "Published", "Dashboard"] : ["Draft", "Published"]);
    if (connected) {
      await dashboard.press("Enter");
      await heading(page, title).waitFor();
      assert.equal(await dashboard.count(), 1);
    }
  }
}

async function toggle({ panel }, title, enable) {
  const change = enable ? "Enable" : "Disable";
  const row = installed(panel, title);
  await button(row, change).click();
  const effect = panel.locator(".plugin-effects");
  await effect.getByText("Connected", { exact: true }).waitFor();
  const cells = effect.locator("tbody tr").last().locator("td");
  assert.deepEqual(await cells.allTextContents(), enable ? ["Hidden", "Visible"] : ["Visible", "Hidden"]);
  await button(panel.locator(".ft"), change).click();
  await button(row, enable ? "Disable" : "Enable").waitFor();
}

async function openFromPanel(page, root) {
  await page.goto(root + "/dashboard/overview");
  await heading(page, "Overview").waitFor();
  await ready(page);
  // Use the same message as useOpen from the actual mounted, same-origin consumer.
  await frame(page).locator("body").evaluate(() => {
    parent.postMessage({ type: "panel.open", owner: "notes", path: "/", query: {} }, location.origin);
  });
  await page.waitForURL("**" + root + "/notes");
  await page.goBack();
  await heading(page, "Overview").waitFor();
}

async function runPair(owner, member, email, code, dashboardFirst) {
  const org = await workspace(owner, member, email, code);
  const { root, admin } = org;
  const reader = await member.newPage();
  if (dashboardFirst) {
    await install(org, "Dashboard", false);
    await waitForRunner(member, `/p/dashboard/${code}/overview`);
    await overview(reader, root);
    await install(org, "Notes", true);
    org.items = await items(org);
  } else {
    await install(org, "Notes", false);
    org.items = await items(org);
    await visit(reader, root, org.items, false);
    await install(org, "Dashboard", true);
  }
  await waitForRunner(member, `/p/dashboard/${code}/overview`);
  await visit(reader, root, org.items, true);
  await assertIcons(reader);
  await assertIcons(admin);
  await openFromPanel(reader, root);
  await reader.setViewportSize({ width: 390, height: 844 });
  await reader.goto(`${root}/dashboard/items/${org.items[0].key}`);
  await heading(reader, org.items[0].title).waitFor();
  assert.ok(await reader.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await assertIcons(reader);
  await reader.close();
  return org;
}

async function within(promise, label) {
  let timer;
  try {
    return await Promise.race([promise, new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error(label)), 15_000);
    })]);
  } finally {
    clearTimeout(timer);
  }
}

async function reread(page) {
  // Request a fresh read over the normal panel protocol without changing the fixture item.
  await page.locator("iframe.mx-panel-frame").evaluate(el => {
    el.contentWindow.postMessage({ type: "panel.watermark", at: new Date().toISOString() }, location.origin);
  });
}

async function missing(page, target) {
  await page.getByText("No such page", { exact: true }).waitFor();
  assert.equal(new URL(page.url()).pathname, target);
  assert.equal(await page.locator("iframe.mx-panel-frame").count(), 0);
  await page.getByRole("link", { name: "Back to the organization" }).waitFor();
}

const readPath = (org, item = org.items[0]) => `/p/dashboard/api/${org.code}/item?item_id=${item.key}`;

async function checkRevocation(first, second) {
  const { root, member, items: [item] } = first;
  const target = `${root}/dashboard/items/${item.key}`;
  const api = readPath(first);
  assert.deepEqual(await (await member.request.get(api)).json(), item);
  for (const url of [readPath(second), readPath(first, second.items[0])]) {
    const response = await member.request.get(url);
    assert.equal(response.status(), 404);
    assert.ok(!(await response.text()).includes(second.items[0].title));
  }

  const data = await member.newPage();
  const tree = await member.newPage();
  const disconnected = Promise.withResolvers();
  const reconnect = Promise.withResolvers();
  const captured = Promise.withResolvers();
  const release = Promise.withResolvers();
  const delivered = Promise.withResolvers();
  // Delay only the notification. The data request goes through the live gateway.
  await data.routeWebSocket(`**/organizations/${first.code}/presence`, socket => {
    const server = socket.connectToServer();
    server.onClose(async (code, reason) => {
      if (code === 4411) {
        disconnected.resolve();
        await reconnect.promise;
      }
      if (!data.isClosed()) await socket.close({ code, reason });
    });
  });
  try {
    for (const page of [data, tree]) {
      await page.goto(target);
      await heading(page, item.title).waitFor();
      await ready(page);
    }
    const origin = await tree.evaluate(() => performance.timeOrigin);
    // Hold the successful response until the tree in this tab no longer contains the page.
    await tree.route("**" + api, async route => {
      const response = await route.fetch();
      captured.resolve(response.status());
      await release.promise;
      await route.fulfill({ response });
      delivered.resolve();
    }, { times: 1 });
    await reread(tree);
    assert.equal(await within(captured.promise, "Missing in-flight read"), 200);
    const responses = [];
    tree.on("response", r => { if (r.url().endsWith(api)) responses.push(r.status()); });
    const pending = Promise.withResolvers();
    await data.route("**" + api, async route => {
      pending.resolve();
      await disconnected.promise;
      await route.continue();
    }, { times: 1 });
    await reread(data);
    await within(pending.promise, "Missing data-first read");
    const denied = data.waitForResponse(r => r.url().endsWith(api));
    const [response] = await Promise.all([denied, toggle(first, "Notes", false)]);
    assert.equal(response.status(), 404);
    await missing(data, target);
    await missing(tree, target);
    assert.deepEqual(responses, []);
    release.resolve();
    await within(delivered.promise, "Late response was not released");
    await missing(tree, target);
    reconnect.resolve();
    console.log("OK   Data-first denial and tree-first removal with a late success");

    assert.equal((await member.request.get(api)).status(), 404);
    assert.deepEqual(await (await second.member.request.get(readPath(second))).json(), second.items[0]);
    const saved = await member.newPage();
    await saved.goto(target);
    await missing(saved, target);
    await overview(saved, root);
    await saved.close();
    await tree.getByRole("link", { name: "Back to the organization" }).click();
    await tree.waitForURL("**" + root);
    await node(tree, "Dashboard").first().waitFor();
    assert.equal(await node(tree, "Notes").count(), 0);
    await toggle(first, "Notes", true);
    await node(tree, "Notes").first().click();
    await node(tree, item.title).click();
    await tree.locator(`a.mx-node[href="${target}"]`).click();
    await heading(tree, item.title).waitFor();
    assert.equal(await tree.evaluate(() => performance.timeOrigin), origin);
    await toggle(first, "Dashboard", false);
    await visit(tree, root, first.items, false);
    await toggle(first, "Dashboard", true);
    await visit(tree, root, first.items, true);
  } finally {
    disconnected.resolve();
    release.resolve();
    reconnect.resolve();
  }
}

export async function checkOptionalPlugins(browser, base, codeFor) {
  const url = new URL(base);
  assert.equal(url.hostname, "localhost", "Use the isolated localhost stand with file outbox");
  const options = { baseURL: base, extraHTTPHeaders: { Origin: url.origin }, viewport: { width: 1366, height: 925 } };
  const owner = await browser.newContext(options);
  const member = await browser.newContext(options);
  const other = await browser.newContext(options);
  try {
    for (const ctx of [owner, member, other]) {
      ctx.setDefaultTimeout(15_000);
      await ctx.addInitScript(() => localStorage.setItem("maxitor_cookie_consent", "1"));
    }
    const run = Date.now().toString(36);
    await account(owner, "owner-" + run, codeFor);
    const email = await account(member, "reader-" + run, codeFor);
    const first = await runPair(owner, member, email, "d-" + run, true);
    const otherEmail = await account(other, "other-" + run, codeFor);
    const second = await runPair(owner, other, otherEmail, "n-" + run, false);
    await checkRevocation(first, second);
    console.log("OK   Optional connections and both stale tabs");
  } finally {
    await Promise.all([other.close(), member.close(), owner.close()]);
  }
}


export { account, workspace, post, installed, button, frame, waitForRunner };
