// Settings → Plugins on the dedicated maxitor-removal-94 stand. Never accept a session from another stand.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import { lstatSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";

import { assertIcons } from "./audit-icons.mjs";
import { install, upload } from "./check-optional-events.mjs";
import { button, frame, installed, post, waitForRunner } from "./check-optional-plugins.mjs";

const root = fileURLToPath(new URL("../../../../../", import.meta.url));
const fixtures = fileURLToPath(new URL("../../tests/events_host/", import.meta.url));
const stand = "maxitor-removal-94";
const notes = { id: "io.github.bystrovmaxim.notes", shortName: "notes", title: "Notes" };
const approved = [
  "installed", "details", "checking", "readonly", "denied",
  "required", "protected", "pending", "unavailable", "delivery", "changed",
  "confirm", "ready", "disabled", "subscriber", "long",
  "removing", "resumed", "unknown", "removed", "market", "fresh",
];
const settings = code => "/w/" + code + "/core/settings/plugins";
const plugins = code => "/api/v1/organizations/" + code + "/plugins";
const notesAPI = code => "/p/notes/api/" + code;
const sheet = org => org.panel.locator(".plugin-removal");
const review = org => button(org.panel.locator(".plugin-profile"), "Review removal");
const confirm = org => button(sheet(org), "Remove permanently");
const exact = org => sheet(org).locator("input#confirm");

function seed(base) {
  assert.equal(process.env.MAXITOR_STAND_CONTAINER, stand);
  assert.match(base, /^http:\/\/localhost:\d+$/);
  const outbox = join(root, ".core-stand/outbox");
  assert.equal(resolve(process.env.MAXITOR_STAND_OUTBOX ?? outbox), outbox);
  const path = resolve(outbox, "../events", stand, "private/removal-browser.json");
  assert.equal(realpathSync(path), path);
  const info = lstatSync(path);
  assert(info.isFile() && info.nlink === 1 && info.uid === process.getuid() && !(info.mode & 0o077));
  const setup = JSON.parse(readFileSync(path, "utf8"));
  assert(setup.origin === base && setup.stand === stand && setup.token && setup.secondToken && setup.token !== setup.secondToken);
  const codes = ["desktop", "phone", "beta"].map(key => setup.codes[key]);
  assert.equal(new Set(codes).size, 3);
  for (const code of codes) assert.match(code, /^rm-[a-f0-9]{14}$/);
  const evidence = join(root, ".core-stand/removal-evidence", String(Date.now()));
  mkdirSync(evidence, { recursive: true, mode: 0o700 });
  return { ...setup, evidence };
}

function fixture(script, ...args) {
  const result = execFileSync(join(root, ".venv/bin/python"), [join(fixtures, script), ...args],
    { cwd: root, encoding: "utf8", timeout: 180_000 });
  return JSON.parse(result);
}

function control(org, action) {
  assert.equal(fixture("removal_browser_setup.py", action, org.size).ok, true, action);
}

async function until(message, observe) {
  const limit = Date.now() + 60_000;
  do {
    if (await observe()) return;
    await delay(250);
  } while (Date.now() < limit);
  throw new Error(message);
}

async function read(context, path, headers = {}) {
  const response = await context.request.get(path, { headers });
  assert.equal(response.status(), 200, "Expected an authorized read");
  return response.json();
}

async function prepare(browser, setup, size, contexts, folder) {
  const phone = size === "phone";
  const code = setup.codes[size];
  const viewport = phone ? { width: 375, height: 812 } : { width: 1366, height: 925 };
  for (const token of [setup.token, setup.secondToken]) {
    const context = await browser.newContext({ baseURL: setup.origin, extraHTTPHeaders: { Origin: setup.origin },
      viewport, hasTouch: phone, isMobile: phone });
    contexts.push(context);
    context.setDefaultTimeout(30_000);
    await context.addInitScript(() => localStorage.setItem("maxitor_cookie_consent", "1"));
    await context.addCookies([{ name: "__Host-maxitor_session", value: token,
      url: "https://localhost/", secure: true, httpOnly: true }]);
  }
  const [owner, deputy] = contexts;
  const { binding } = await post(owner, "/api/v1/presence/bind", { code });
  const headers = { "x-maxitor-tab": binding, "x-maxitor-tab-revision": "0" };
  const admin = await owner.newPage();
  await admin.addInitScript(() => {
    addEventListener("message", event => {
      if (event.origin === location.origin && event.source === parent && event.data?.type === "panel.tab")
        window.checkedTab = event.data.context;
    });
  });
  const panel = frame(admin);
  await admin.goto(settings(code));
  await panel.getByRole("radio", { name: /Installed/, checked: true }).waitFor();
  const listing = await read(owner, plugins(code));
  assert.equal(listing.installed.length + listing.removed.length, 0, "Start a fresh private removal stand");
  const { projects, tasks } = fixture("browser_releases.py", folder, "--references");
  const { standalone: observer } = fixture("browser_releases.py", folder);
  for (const plugin of [projects, tasks, observer]) {
    assert.equal(createHash("sha256").update(readFileSync(plugin.path)).digest("hex"), plugin.sha256);
    assert.match(plugin.shortName, /^(reference_projects|reference_tasks|optional_observer)_[0-9a-f]{10}$/);
  }
  // Keep a single route through consecutive scenarios. A pending request always finishes with its original handler.
  const actions = { handle: null };
  await admin.route("**/*", route => {
    const request = route.request();
    if (actions.handle && request.method() === "POST" && request.headers()["next-action"])
      return actions.handle(route);
    return route.continue();
  });
  return { owner, deputy, admin, panel, size, phone, viewport, code, headers, projects, tasks, observer, actions,
    beta: setup.codes.beta, evidence: setup.evidence, seen: new Map() };
}

async function record(org, name, mode = "live", page = org.admin) {
  assert(!org.seen.has(name), name + " was repeated");
  await assertIcons(page);
  const scope = await page.locator("iframe.mx-panel-frame").count() ? frame(page) : page;
  const fits = await scope.locator("body").evaluate(body => {
    const width = body.ownerDocument.documentElement.clientWidth;
    return body.scrollWidth <= width + 1 &&
      [...body.querySelectorAll(".plugin-removal, .plugin-profile, .mx-dialog [role=alert], .progress-label, .pmeta")]
        .filter(el => el.getClientRects().length).every(el => el.scrollWidth <= el.clientWidth + 1);
  });
  assert(fits, name + " overflowed its panel");
  await page.screenshot({ path: join(org.evidence, org.size + "-" + name + ".png") });
  org.seen.set(name, mode);
  console.log("OK", org.size, name, mode);
}

async function dismiss(page) {
  const notifications = page.getByRole("button", { name: /^Dismiss notification:/ });
  for (const notice of (await notifications.all()).reverse()) await notice.press("Enter");
}

async function details(org, plugin = notes) {
  await dismiss(org.admin);
  await button(installed(org.panel, plugin.title), "Details").press("Enter");
  await review(org).waitFor();
  const profile = org.panel.locator(".plugin-profile");
  await profile.getByRole("heading", { name: plugin.title, exact: true }).waitFor();
  return profile;
}

async function open(org, plugin = notes) {
  await details(org, plugin);
  await review(org).press("Enter");
  await sheet(org).waitFor();
}

async function cancel(org) {
  await org.admin.keyboard.press("Escape");
  await review(org).waitFor();
  await until("Escape did not restore focus", () => review(org).evaluate(el => el === el.ownerDocument.activeElement));
  await button(org.panel.locator(".plugin-profile"), "Close").press("Enter");
  await org.panel.locator(".plugin-profile").waitFor({ state: "hidden" });
}

async function change(org, plugin, enabled) {
  await dismiss(org.admin);
  const row = installed(org.panel, plugin.title);
  const verb = enabled ? "Enable" : "Disable";
  await button(row, verb).press("Enter");
  await button(org.panel.locator(".mx-dialog .ft"), verb).press("Enter");
  await button(row, enabled ? "Disable" : "Enable").waitFor();
}

async function readyToRemove(org, plugin) {
  await exact(org).waitFor();
  assert.equal(await exact(org).inputValue(), "");
  assert(await confirm(org).isDisabled());
  await exact(org).fill(plugin.shortName);
  await sheet(org).getByText("Name matches", { exact: true }).waitFor();
  assert(await confirm(org).isEnabled());
}

async function listed(org, plugin) {
  const all = await read(org.owner, plugins(org.code));
  const rows = all.installed.filter(row => row.passport_id === plugin.id);
  assert.equal(rows.length, 1);
  return rows[0];
}

async function publish(org, title) {
  const api = notesAPI(org.code);
  await waitForRunner(org.owner, api + "/lists/list_items");
  const { item_id } = await post(org.owner, api + "/items", { title }, org.headers);
  await post(org.owner, api + "/notes", { item_id, body: title }, org.headers);
  const saved = await post(org.owner, api + "/revisions", { item_id, title, comment: "Published" }, org.headers);
  assert.equal(saved.number, 1);
  return item_id;
}

// Substitute only selected presentation facts in the browser's copy of a server action reply.
// These checks never submit a confirmation. All screenshots and the report identify the substitutions.
async function withResponses(org, adjust, exercise) {
  let changed = 0;
  async function intercept(route) {
    const response = await route.fetch();
    const body = await response.text();
    const lines = body.split("\n").map(line => {
      const row = /^([\da-f]+:)(\{.+\})$/.exec(line);
      if (!row) return line;
      const result = JSON.parse(row[2]);
      if (!result.ok || !result.data || !adjust(result.data)) return line;
      changed++;
      return row[1] + JSON.stringify(result);
    });
    await route.fulfill({ response, body: lines.join("\n") });
  }
  org.actions.handle = intercept;
  try {
    await exercise();
    assert(changed, "The controlled response never reached the panel");
  } finally {
    org.actions.handle = null;
  }
}

async function controlledSheet(org, name) {
  const mode = "controlled response";
  const dialog = sheet(org);
  const scrolls = await dialog.evaluate(card => {
    const box = card.closest(".mx-dialog");
    box.scrollTop = 0;
    return box.scrollHeight > box.clientHeight + 1;
  });
  const delivery = name === "delivery-panel";
  if (scrolls) await record(org, delivery ? name + "-summary" : name, mode);
  const visible = await dialog.evaluate(card => {
    const box = card.closest(".mx-dialog");
    box.scrollTop = box.scrollHeight;
    const { top, bottom } = box.getBoundingClientRect();
    const controls = [...card.querySelectorAll(":scope > .ft button")];
    return controls.length === 2 && controls.every(button => {
      const area = button.getBoundingClientRect();
      return area.height > 0 && area.top >= top - 1 && area.bottom <= bottom + 1;
    });
  });
  assert(visible, name + " actions were cut off");
  await record(org, scrolls && !delivery ? name + "-actions" : name, mode);
}

async function presentations(org) {
  const cases = [
    ["pending", "reference_release_pending", /Waiting for confirmation/],
    ["unavailable", "reference_unverified", /Link status unavailable/],
    ["delivery", "pending_events", /Waiting · 1 event.*Awaiting confirmation · 1 event/],
    ["subscriber", null, /2 pending deliveries will close.*1 event may still finish/],
    ["mixed", null, /Only data managed by Maxitor/],
    ["external", null, /no Maxitor-managed data/],
  ];
  for (const [name, refusal, text] of cases) {
    const plugin = name === "subscriber" ? org.observer : notes;
    await withResponses(org, data => {
      if (name === "delivery" && Array.isArray(data.queues)) {
        data.queues = [{ organization: org.code, writer: notes.id, subscriber: org.observer.id,
          depth: 2, position: 1, age: 5, attempts: 1, in_flight: true, can_skip: false,
          event: "ItemAddedEvent", event_id: "00000000-0000-4000-8000-000000000001",
          next_retry: new Date().toISOString(), error: null, alarms: [] }];
        return true;
      }
      const impact = data.removal;
      if (!impact || impact.name !== plugin.shortName) return false;
      if (refusal) {
        data.review = "";
        data.refusal = refusal;
        impact.reasons = [refusal];
      }
      if (name === "pending") impact.reference_status = "release_pending";
      if (name === "unavailable") impact.reference_status = "unverified";
      if (name === "delivery") {
        data.pending_events = 2;
        data.event_effects = [{ writer: notes.id, subscriber: org.observer.id, affected: 2, in_flight: 1,
          before_kind: "optional", after_kind: "none", before: [], after: [], reason: "pending" }];
      }
      if (name === "subscriber") Object.assign(impact, { closing_deliveries: 2, closing_in_flight: 1 });
      if (name === "mixed" || name === "external") Object.assign(impact, { managed: name === "mixed", external: true });
      return true;
    }, async () => {
      await open(org, plugin);
      await sheet(org).filter({ hasText: text }).waitFor();
      if (refusal) {
        assert.equal(await exact(org).count(), 0);
        assert.equal(await confirm(org).count(), 0);
      } else {
        const scope = await sheet(org).locator(".scope").innerText();
        assert.match(scope, /Backups are untouched.*plugin owner handles external data/);
        if (name !== "subscriber") assert.doesNotMatch(scope, /start empty/);
        await readyToRemove(org, plugin);
      }
      await controlledSheet(org, name);
      if (name === "delivery") {
        await button(sheet(org), "Review delivery").press("Enter");
        const delivery = sheet(org).locator(".plugin-access");
        await delivery.getByText("Event delivery", { exact: true }).waitFor();
        await delivery.getByText("Optional observer · 2 pending", { exact: true }).waitFor();
        await delivery.getByText("Awaiting reply", { exact: true }).waitFor();
        await controlledSheet(org, "delivery-panel");
      }
      await cancel(org);
    });
  }

  const long = { title: "Engineering change requests and release decisions",
    shortName: "engineering_change_requests_and_release_decisions" };
  const display = { name: long.shortName, title: long.title };
  const search = org.panel.getByRole("searchbox", { name: "Search plugins" });
  await withResponses(org, data => {
    const item = data.installed?.find(row => row.passport_id === notes.id) ??
      (data.passport_id === notes.id ? data : data.removal?.name === "notes" ? data.removal : null);
    if (!item) return false;
    Object.assign(item, display);
    return true;
  }, async () => {
    await search.fill("Notes");
    await open(org, long);
    await readyToRemove(org, long);
    await controlledSheet(org, "long");
    if (org.phone) {
      await org.admin.setViewportSize({ width: 320, height: 640 });
      await controlledSheet(org, "long-320");
      await org.admin.setViewportSize(org.viewport);
    }
    await cancel(org);
  });
  await search.fill("");
  await installed(org.panel, notes.title).waitFor();
}

async function confirmation(org) {
  await details(org);
  await record(org, "details");
  const release = Promise.withResolvers();
  let paused = false;
  async function check(route) {
    const request = route.request();
    if (request.postData()?.includes(org.original.installation_id)) {
      paused = true;
      await release.promise;
    }
    await route.continue();
  }
  org.actions.handle = check;
  try {
    await review(org).press("Enter");
    await sheet(org).getByText("Checking removal", { exact: true }).waitFor();
    assert.equal(await confirm(org).count(), 0);
    await until("The live preview was never requested", () => paused);
    await record(org, "checking", "live with delayed response");
  } finally {
    release.resolve();
    org.actions.handle = null;
  }
  await exact(org).waitFor();
  assert.equal(await exact(org).inputValue(), "");
  const summary = await sheet(org).innerText();
  assert(summary.includes("Alpha") && summary.includes(org.original.version));
  assert.match(summary, /drafts.*past versions/);
  assert.match(summary, /Backups are untouched/);
  assert.match(summary, /cannot be cancelled/);
  await record(org, "confirm");
  for (const name of ["not", "Notes", " notes", "notes ", "tasks", ""]) {
    await exact(org).fill(name);
    assert(await confirm(org).isDisabled());
  }
  await readyToRemove(org, notes);
  await record(org, "ready");
  if (org.phone) {
    await org.admin.setViewportSize({ width: 320, height: 640 });
    await record(org, "ready-320");
    await org.admin.setViewportSize(org.viewport);
  }
  await confirm(org).focus();
  await org.admin.keyboard.press("Tab");
  assert(await button(sheet(org), "Close dialog").evaluate(el => el === el.ownerDocument.activeElement));
  await cancel(org);
  await open(org);
  await exact(org).waitFor();
  assert.equal(await exact(org).inputValue(), "");
  await button(sheet(org), "Cancel").press("Enter");
  await until("Cancel did not restore focus", () => review(org).evaluate(el => el === el.ownerDocument.activeElement));
  await button(org.panel.locator(".plugin-profile"), "Close").press("Enter");
  assert.deepEqual(await listed(org, notes), org.original);
}

async function readerModes(org) {
  const page = await org.deputy.newPage();
  const panel = frame(page);
  try {
    const { at } = await read(org.deputy, "/api/v1/organizations/" + org.code + "/watermark");
    const from = new Date(Date.parse(at) - 3_600_000).toISOString().replace(/(\.\d{3})Z$/, "$1000Z");
    for (const mode of ["past", "diff", "side_by_side"]) {
      const query = new URLSearchParams(mode === "past" ? { at } : { at, mode, from });
      await page.goto(settings(org.code) + "?" + query);
      const views = mode === "side_by_side" ? 2 : 1;
      for (let index = 0; index < views; index++) {
        if (org.phone && views === 2) {
          const flip = page.locator(".mx-half.phone-shown .mx-flip");
          await flip.getByRole("radio", { name: index ? "B" : "A" }).click();
        }
        const view = panel.nth(index);
        await view.locator(".admin-history-notice").waitFor();
        assert.equal(await button(view, "Review removal").count(), 0);
      }
      await assertIcons(page);
    }
    const sentinel = randomUUID();
    let leaked = false;
    page.on("websocket", socket => socket.on("framereceived", ({ payload }) => {
      if (String(payload).includes(sentinel)) leaked = true;
    }));
    await page.goto(settings(org.code));
    await org.admin.bringToFront();
    await org.panel.getByRole("searchbox").focus();
    await page.bringToFront();
    const person = button(page, "View Anna Morozova");
    const more = button(page, "More people on this page");
    await person.or(more).first().waitFor();
    if (await person.isVisible()) await person.click();
    else {
      await more.click();
      await page.getByRole("group", { name: "People on this page" }).getByRole("button", { name: /Anna Morozova/ }).click();
    }
    await button(page.getByRole("group", { name: "Anna Morozova", exact: true }), "Follow").click();
    const following = org.phone ? button(page, "Following Anna Morozova · actions") : page.locator(".mx-follow-status");
    await following.waitFor();
    await details(org);
    const copy = panel.locator(".plugin-profile[inert]");
    await copy.waitFor();
    assert(await copy.locator("button").filter({ hasText: "Review removal" }).isDisabled());
    const overview = copy.locator(".plugin-overview");
    await overview.evaluate(el => el.ownerDocument.fonts.ready.then(() => undefined));
    const profileSize = await overview.boundingBox();
    assert(profileSize && profileSize.height > 120, "The observer needs a readable profile");
    async function checkProfile() {
      const area = await overview.boundingBox();
      assert(area && Math.abs(area.height - profileSize.height) <= 1 && Math.abs(area.width - profileSize.width) <= 1,
        "The private confirmation changed the observer's profile size");
    }
    await review(org).press("Enter");
    await exact(org).fill(sentinel);
    await sheet(org).getByText("Enter the exact name shown above.").waitFor();
    assert(await sheet(org).evaluate(el => el.closest('[role="dialog"]').hasAttribute("data-follow-private")));
    await checkProfile();
    await record(org, "readonly", "live", page);
    await checkProfile();
    assert.equal(await panel.locator(".plugin-removal, input#confirm").count(), 0);
    assert(!(await panel.locator("body").innerText()).includes(sentinel));
    assert(!leaked && !org.admin.url().includes(sentinel));
    assert(await exact(org).evaluate((el, marker) => {
      const win = el.ownerDocument.defaultView;
      return ![win.localStorage, win.sessionStorage].some(store => JSON.stringify(store).includes(marker));
    }, sentinel));
    await cancel(org);
    await button(page, org.phone ? "Following Anna Morozova · actions" : "Stop").click();
    if (org.phone) await button(page.getByRole("dialog", { name: "Following Anna Morozova" }), "Stop following").click();
    await button(page, "Stop following").click();
    await following.waitFor({ state: "hidden" });
    assert(!leaked);
  } finally {
    await page.close();
  }
}

async function denied(org) {
  const { users } = await read(org.deputy, "/api/v1/organizations/" + org.code + "/users");
  const user = users.find(row => row.name === "Anna Morozova");
  assert(user?.is_admin);
  const mark = async is_admin => {
    const { binding } = await post(org.deputy, "/api/v1/presence/bind", { code: org.code });
    await post(org.deputy, "/api/v1/organizations/users/administrator",
      { code: org.code, user_id: user.id, is_admin }, { "x-maxitor-tab": binding, "x-maxitor-tab-revision": "0" });
  };
  await open(org);
  await readyToRemove(org, notes);
  await mark(false);
  try {
    assert.equal((await org.owner.request.get(plugins(org.code))).status(), 404);
    // A membership push may already have retired the entire Settings view.
    if (await confirm(org).isVisible()) await confirm(org).press("Enter").catch(async error => {
      if (await confirm(org).isVisible()) throw error;
    });
    await sheet(org).waitFor({ state: "hidden" });
    assert.equal((await read(org.deputy, plugins(org.code))).installed.find(row => row.passport_id === notes.id).state, "enabled");
    await until("The expired administrator still sees Settings", async () =>
      await org.admin.getByText("Choose a section in the tree", { exact: true }).isVisible() ||
      await org.admin.getByText("No such page", { exact: true }).isVisible() ||
      await org.panel.getByText(/No such page|Administration access lost/).first().isVisible());
    await record(org, "denied");
  } finally {
    await mark(true);
    await org.admin.goto(settings(org.code));
    await installed(org.panel, notes.title).waitFor();
  }
}

async function required(org) {
  const { projects } = org;
  await upload(org, projects, false);
  await install(org, projects);
  await change(org, projects, false);
  await open(org);
  await sheet(org).getByText("Projects", { exact: true }).waitFor();
  await sheet(org).getByText(/disabled.*Requires Notes/).waitFor();
  assert.equal(await confirm(org).count(), 0);
  await record(org, "required");
  await cancel(org);
  // Remove the disabled dependent itself using its private, exact passport name.
  await open(org, projects);
  await sheet(org).getByText(/The plugin is disabled/).waitFor();
  await record(org, "disabled");
  await readyToRemove(org, projects);
  await confirm(org).press("Enter");
  await org.panel.locator(".prow.gone").filter({ hasText: projects.title }).waitFor({ timeout: 90_000 });
  assert.equal((await listed(org, notes)).state, "enabled");
}

async function changed(org) {
  await open(org);
  await readyToRemove(org, notes);
  // A later review in this exact tab retires the first proof, without changing the installation.
  const tab = await exact(org).evaluate(el => el.ownerDocument.defaultView.checkedTab);
  assert(tab?.binding && Number.isInteger(tab.revision) && !tab.readOnly);
  const replacement = await post(org.owner, "/api/v1/plugins/preview", {
    code: org.code, passport_id: notes.id, installation_id: org.original.installation_id, operation: "remove",
  }, { "x-maxitor-tab": tab.binding, "x-maxitor-tab-revision": String(tab.revision) });
  assert(replacement.review);
  await confirm(org).press("Enter");
  await sheet(org).getByText("The review has changed", { exact: true }).waitFor();
  assert.equal(await exact(org).count(), 0);
  await record(org, "changed");
  await button(sheet(org), "Check again").press("Enter");
  await exact(org).waitFor();
  assert.equal(await exact(org).inputValue(), "");
  await cancel(org);
}

async function protectedLink(org) {
  const api = "/p/" + org.tasks.shortName + "/api/" + org.code;
  await waitForRunner(org.owner, api + "/items");
  const task = await post(org.owner, api + "/items", { key: "42", title: "Keep the task", text: "Independent" }, org.headers);
  const { items } = await read(org.owner, api + "/selection?relation=attachment");
  assert.equal(items.length, 1);
  const slot = task.slots[0];
  const fields = { source: task.source, relation: slot.relation, slot: slot.slot };
  const link = await post(org.owner, api + "/references/attach",
    { ...fields, operation_id: randomUUID(), target: items[0].target, owner: slot.owner }, org.headers);
  assert.equal(link.outcome, "saved");
  await open(org);
  await sheet(org).getByText(/protected link is still in use/i).waitFor();
  assert.equal(await exact(org).count(), 0);
  assert(!(await sheet(org).innerText()).includes(items[0].target.key));
  await record(org, "protected");
  await cancel(org);
  const saved = (await read(org.owner, api + "/items")).items.find(row => row.source.lifetime === task.source.lifetime);
  const attached = saved.slots.find(entry => entry.slot.id === slot.slot.id);
  assert.deepEqual(attached.target, items[0].target);
  const released = await post(org.owner, api + "/references/detach",
    { ...fields, slot: attached.slot, operation_id: randomUUID() }, org.headers);
  assert.equal(released.outcome, "saved");
  await open(org);
  await until("The previous link never released", async () => {
    if (await exact(org).isVisible()) return true;
    const retry = button(sheet(org), "Check again");
    if (await retry.isVisible()) await retry.press("Enter");
    return false;
  });
  assert.equal(await exact(org).inputValue(), "");
  await cancel(org);
}

async function showOnCanvas(org, target) {
  if (!org.phone) return target.scrollIntoViewIfNeeded();
  const canvas = await org.panel.locator(".mx-canvas").boundingBox();
  const middle = canvas.y + canvas.height / 2;
  const offset = async () => {
    const rect = await target.boundingBox();
    return rect.y + rect.height / 2 - middle;
  };
  await org.admin.mouse.move(canvas.x + 12, middle);
  await org.admin.mouse.wheel(0, await offset());
  await until("The plugin control did not clear the toolbars", async () => Math.abs(await offset()) < 50);
}

async function removeNotes(org) {
  const { admin, panel, original } = org;
  const before = await read(org.owner, notesAPI(org.beta) + "/lists/list_items");
  assert(before.entries.length);
  const old = await org.deputy.newPage();
  const link = "/w/" + org.code + "/notes/items/" + org.item + "/published?_installation_notes=" + original.installation_id;
  await waitForRunner(org.deputy, "/p/notes/" + org.code);
  await old.goto(link);
  await frame(old).locator(".nt-card").first().waitFor();
  await open(org);
  await readyToRemove(org, notes);
  let confirmations = 0;
  let accepted = false;
  async function loseReply(route) {
    const request = route.request();
    if (!request.postData()?.includes(original.installation_id))
      return route.continue();
    confirmations++;
    const response = await route.fetch();
    const committed = response.ok() && (await response.text()).includes('"state":"removing"');
    // Simulate a proxy losing the committed reply. The action must recover from a read.
    await route.fulfill({ status: 502, contentType: "text/plain", body: "Lost response" });
    accepted = committed;
  }
  const row = panel.locator('.prow[data-room-anchor="plugins:' + original.installation_id + '"]');
  control(org, "pause-before-batch");
  try {
    org.actions.handle = loseReply;
    try {
      await exact(org).press("Enter");
      await until("Expected the original acceptance to commit", () => accepted);
      await row.locator(".stt.removing").waitFor();
      assert.equal(confirmations, 1);
    } finally {
      org.actions.handle = null;
    }
    await dismiss(admin);
    await row.scrollIntoViewIfNeeded();
    const progress = row.getByRole("status");
    await progress.filter({ hasText: /[1-9][0-9,]* records? left/ }).waitFor();
    assert.equal(await row.getByRole("button").count(), 0);
    await record(org, "removing", "live with lost reply");
    await old.locator('iframe.mx-panel-frame[src*="/p/notes/"]').waitFor({ state: "detached" });
    assert.equal((await org.deputy.request.get(notesAPI(org.code) + "/lists/list_items")).status(), 404);
    assert.deepEqual((await read(org.owner, notesAPI(org.beta) + "/lists/list_items")).entries, before.entries);
    control(org, "unknown-count");
    await progress.filter({ hasText: /Progress unavailable/ }).waitFor();
    assert.doesNotMatch(await progress.innerText(), /0 records left/);
    await record(org, "unknown", "live with unavailable count");
    control(org, "resume-after-restart");
    await progress.filter({ hasText: /records? left · Resumed/ }).waitFor();
    await record(org, "resumed", "live after installer restart");
  } finally {
    control(org, "release-worker");
  }
  await row.locator(".stt.removed").waitFor({ timeout: 90_000 });
  const notice = panel.locator(".plugin-completion");
  await notice.getByText("Notes removed", { exact: true }).waitFor();
  await notice.scrollIntoViewIfNeeded();
  if (org.phone) await record(org, "removed-confirmation");
  await showOnCanvas(org, row);
  await row.getByText(/Removed from Alpha by Anna Morozova/).waitFor();
  assert(await row.locator("time").getAttribute("datetime"));
  await record(org, "removed");
  const market = button(row, "Open the marketplace");
  if (org.phone) await market.tap();
  else await market.press("Enter");
  await panel.getByRole("radio", { name: /Marketplace/, checked: true }).waitFor();
  const card = panel.locator(".mcard").filter({ has: button(panel, "Notes") });
  await button(card, "Install").waitFor();
  const reinstall = button(card, "Install");
  await showOnCanvas(org, card);
  await record(org, "market");
  if (org.phone) await reinstall.tap();
  else await reinstall.press("Enter");
  await panel.getByText(/new installation in Alpha/).waitFor();
  await button(panel, "Install Notes").press("Enter");
  await installed(panel, "Notes").locator(".stt.enabled").waitFor({ timeout: 120_000 });
  await notice.getByText("Notes installed", { exact: true }).waitFor();
  await dismiss(admin);
  await showOnCanvas(org, installed(panel, "Notes"));
  await record(org, "fresh");
  await row.locator(".stt.removed").waitFor();
  const replacement = await listed(org, notes);
  assert.notEqual(replacement.installation_id, original.installation_id);
  const listing = await read(org.owner, plugins(org.code));
  assert.equal(listing.removed.filter(p => p.installation_id === original.installation_id).length, 1);
  assert.equal(replacement.version, original.version);
  assert.equal(replacement.removal, null);
  const api = notesAPI(org.code) + "/lists/list_items";
  const request = id => org.owner.request.get(api, { headers: { "x-maxitor-installation": id } });
  assert.equal((await request(original.installation_id)).status(), 404);
  await until("The new Notes backend did not start", async () => (await request(replacement.installation_id)).ok());
  assert.deepEqual((await (await request(replacement.installation_id)).json()).entries, []);
  assert.deepEqual((await read(org.owner, notesAPI(org.beta) + "/lists/list_items")).entries, before.entries);
  await old.goto(link);
  await old.getByText("No such page", { exact: true }).waitFor();
  assert.equal(await old.locator('iframe.mx-panel-frame[src*="/p/notes/"]').count(), 0);
  await waitForRunner(org.deputy, "/p/notes/" + org.code);
  await old.goto("/w/" + org.code + "/notes");
  await old.locator('iframe.mx-panel-frame:not(.waiting)[src*="/p/notes/"]').waitFor();
  await old.close();
  await removeDisabledNotes(org, replacement.installation_id);
  assert.deepEqual((await read(org.owner, notesAPI(org.beta) + "/lists/list_items")).entries, before.entries);
}

async function removeDisabledNotes(org, installation) {
  // The fresh copy contains only a service row. Its deletion still needs an independent completion check.
  await change(org, notes, false);
  await open(org);
  await sheet(org).getByText(/The plugin is disabled/).waitFor();
  await readyToRemove(org, notes);
  await record(org, "disabled-notes");
  const row = org.panel.locator('.prow[data-room-anchor="plugins:' + installation + '"]');
  control(org, "pause-after-first-batch");
  try {
    await confirm(org).press("Enter");
    await row.locator(".stt.removing").waitFor();
    await row.getByRole("status").filter({ hasText: "0 records left · Verifying removal" }).waitFor();
    const waiting = await listed(org, notes);
    assert.equal(waiting.installation_id, installation);
    assert.equal(waiting.removal.remaining_records, 0);
    assert.equal(waiting.removal.completed_at, null);
    await dismiss(org.admin);
    await row.scrollIntoViewIfNeeded();
    await record(org, "verifying");
  } finally {
    control(org, "release-worker");
  }
  await row.locator(".stt.removed").waitFor({ timeout: 90_000 });
  const result = await read(org.owner, plugins(org.code));
  assert.equal(result.installed.filter(item => item.passport_id === notes.id).length, 0);
  const history = result.removed.filter(item => item.passport_id === notes.id);
  assert.deepEqual(history.map(item => item.installation_id).sort(), [org.original.installation_id, installation].sort());
  assert(history.every(item => item.removal?.completed_at && item.removal.requested_by === "Anna Morozova"));
}

async function journey(org) {
  const { owner, admin, panel, code, beta } = org;
  if (!org.phone) {
    const other = await owner.newPage();
    await other.goto(settings(beta));
    const { binding } = await post(owner, "/api/v1/presence/bind", { code: beta });
    const target = { owner, code: beta, panel: frame(other), headers: { "x-maxitor-tab": binding, "x-maxitor-tab-revision": "0" } };
    await install(target, notes);
    await publish(target, "Beta keeps this publication");
    await other.close();
  }
  await install(org, notes);
  org.item = await publish(org, "Alpha publication");
  await dismiss(admin);
  org.original = await listed(org, notes);
  assert.equal(org.original.state, "enabled");
  await panel.getByRole("radio", { name: /Installed/, checked: true }).waitFor();
  await record(org, "installed");
  await confirmation(org);
  await readerModes(org);
  await denied(org);
  await required(org);
  for (const plugin of [org.tasks, org.observer]) {
    await upload(org, plugin, false);
    await install(org, plugin);
  }
  await protectedLink(org);
  await changed(org);
  await presentations(org);
  await change(org, notes, false);
  await open(org);
  await sheet(org).getByText(/The plugin is disabled/).waitFor();
  await readyToRemove(org, notes);
  await cancel(org);
  await change(org, notes, true);
  await waitForRunner(owner, notesAPI(code) + "/lists/list_items");
  assert.equal((await listed(org, notes)).installation_id, org.original.installation_id);
  await removeNotes(org);
  assert.deepEqual(approved.filter(name => !org.seen.has(name)), []);
  return Object.fromEntries(org.seen);
}

export async function checkRemoval(browser, base) {
  const setup = seed(base);
  const results = {};
  for (const size of ["desktop", "phone"]) {
    const folder = mkdtempSync(join(tmpdir(), "removal-"));
    const contexts = [];
    try {
      const org = await prepare(browser, setup, size, contexts, folder);
      try {
        results[size] = await journey(org);
      } finally {
        await org.admin.unrouteAll({ behavior: "wait" });
      }
    } finally {
      await Promise.all(contexts.map(context => context.close()));
      rmSync(folder, { recursive: true, force: true });
    }
  }
  writeFileSync(join(setup.evidence, "removal.json"), JSON.stringify(results, null, 2) + "\n", { mode: 0o600 });
  console.log("Verified all", approved.length, "approved removal states on desktop and phone.", setup.evidence);
}
