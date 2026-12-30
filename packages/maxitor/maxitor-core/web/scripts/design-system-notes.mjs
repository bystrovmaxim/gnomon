// Live Notes on the disposable events stand. The two verified publication histories precede any screen checks.
import assert from "node:assert/strict";
import { runInNewContext } from "node:vm";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { resolve, join } from "node:path";
import { randomUUID } from "node:crypto";
import { execFileSync } from "node:child_process";
import { setTimeout as delay } from "node:timers/promises";
import { post, button, frame, waitForRunner } from "./check-optional-plugins.mjs";
import { expectStatusDisks } from "./check-status-disks.mjs";

const root = resolve(import.meta.dirname, "../../../../..");
const out = process.env.MAXITOR_DESIGN_EVIDENCE;
const desktop = { width: 1360, height: 840 },
  phone = { width: 375, height: 812 };
const passport = readFileSync(join(root, "packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml"), "utf8");
const version = passport.match(/^version: (\S+)$/m)[1];

const panel = "iframe.mx-panel-frame";

function step(label) {
  console.log("Notes ·", label);
}
function command(binary, ...args) {
  return execFileSync(binary, args, { cwd: root, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"], timeout: 30000 }).trim();
}
function verifyBuild() {
  const stand = readFileSync(join(root, ".core-stand/design-container"), "utf8").trim();
  assert.ok(/^[A-Za-z0-9][A-Za-z0-9_.-]*$/.test(stand), "invalid design-container file");
  const rows = command(
    "docker",
    "exec",
    stand,
    "psql",
    "-X",
    "-U",
    "maxitor_installer",
    "-d",
    "maxitor",
    "-Atc",
    "SELECT v.schema_name,v.sha256,b.core_version,b.image FROM plugins.plugin_version v " +
      "JOIN plugins.plugin p ON p.id=v.plugin_id JOIN plugins.plugin_build b ON b.plugin_version_id=v.id " +
      "WHERE p.name='notes' AND v.deployed_at IS NOT NULL AND b.state='built'",
  )
    .split("\n")
    .filter(Boolean);
  assert.ok(rows.length === 1, "expected exactly one deployed Notes build, received " + rows.length);
  const [schema, sha, core, tag] = rows[0].split("|");
  assert.ok(
    schema === "notes_" + version.replaceAll(".", "_") && /^[a-f0-9]{64}$/i.test(sha) && /^[0-9][0-9A-Za-z._-]*$/.test(core) && tag,
    "unexpected build metadata",
  );
  step("verify Notes wheel app sources");
  assert.ok(
    !command("diff", "-qr", "packages/maxitor-plugin-template/web/app", ".core-stand/builds/" + schema + "/wheel-source/app"),
    "Notes wheel source mismatch",
  );
  step("verify bundled panel sources");
  assert.ok(
    !command("diff", "-qr", "packages/maxitor-panel/src", ".core-stand/builds/builder-image/lib/maxitor-panel/src"),
    "panel source mismatch",
  );
  step("verify frontend image");
  const image = command("docker", "image", "inspect", "--format", "{{.Id}}", tag);
  const serving = command("docker", "container", "inspect", "--format", "{{.Image}}", "maxitor-" + stand + "-" + schema + "-frontend");
  assert.ok(/^sha256:[a-f0-9]{64}$/.test(image) && image === serving, "the frontend is serving another image");
  return { schema, version, wheel: sha, core, image };
}
async function openTree(page, workspace, name, next) {
  await page.goto(workspace, { waitUntil: "load" });
  const node = page.locator(".mx-node", { hasText: name }).first();
  await node.waitFor();
  // The server can paint Settings before the first client handler attaches.
  for (let i = 0; i < 3; i++) {
    await node.click();
    try {
      await next.waitFor({ timeout: 3000 });
      return;
    } catch (error) {
      if (error.name !== "TimeoutError") throw error;
    }
    if (!(await node.isVisible())) break;
  }
  await next.waitFor();
}
async function marketplace(owner, page, code) {
  const workspace = "/w/" + code;
  const admin = frame(page);
  step("Settings → Plugins → Marketplace");
  await openTree(page, workspace, "Settings", page.locator(".mx-level-head", { hasText: "Settings" }));
  await page.locator(".mx-tree-scroll .mx-node", { hasText: "Plugins" }).click();
  await page.waitForURL("**" + workspace + "/core/settings/plugins");
  await page.locator(panel + ":not(.waiting)").waitFor();
  await admin.getByRole("radio", { name: /Marketplace/ }).click();
  const notes = admin.locator(".mcard").filter({ has: admin.locator(".ptitle", { hasText: /^Notes/ }) });
  await button(notes, "Install").click();
  await admin.getByRole("heading", { name: "Install Notes " + version }).waitFor();
  await admin.locator(".dlg", { hasText: /is deployed for the first time|is already deployed in Maxitor/ }).waitFor();
  console.log(
    "MARKETPLACE",
    version,
    (await admin.locator(".dlg", { hasText: /is deployed for the first time/ }).count()) ? "first deployment" : "already deployed",
  );
  await button(admin, "Install Notes").click();
  step("wait for Installed → Notes enabled");
  await admin.getByRole("radio", { name: /Installed/ }).waitFor();
  const row = admin.locator(".prow", { hasText: "Notes" });
  await row.locator(".stt.enabled, .stt.failed").waitFor({ timeout: 600000 });
  assert.ok((await row.locator(".stt.enabled").count()) === 1, "Marketplace reported a failed installation");
  step("wait for Notes runtime");
  await waitForRunner(owner, "/p/notes/api/" + code + "/lists/list_items");
  await waitForRunner(owner, "/p/notes/" + code);
  step("open Notes from the workspace tree");
  await openTree(page, workspace, "Notes", page.locator(".mx-level-head", { hasText: "Notes" }));
  await admin.locator(".mx-empty-state", { hasText: "Pick an item" }).waitFor({ timeout: 90000 });
  return verifyBuild();
}

// Read only the sample declarations. The screen renderer is not needed to build the histories.
const mockup = join(root, "specs/084-notes-draft-published/mockup/index.html");
const html = readFileSync(mockup, "utf8");
const data = html.slice(html.indexOf("const ORG = "), html.indexOf("/* ======================= helpers"));
const choices = html.match(/const RACE_CHOICE = \{[^}]+\};/)[0];
const { ORG, PEOPLE, REV, DRAFT0, PAST_DRAFT, V7, RACE_CHOICE, T } = JSON.parse(
  runInNewContext(
    data + choices + "\nJSON.stringify({ORG,PEOPLE,REV,DRAFT0,PAST_DRAFT,V7,RACE_CHOICE,T})",
    {},
    { timeout: 1000, contextCodeGeneration: { strings: false, wasm: false } },
  ),
);
assert.equal(REV.length, 6);
assert.equal(DRAFT0.length, 5);

async function account(browser, origin, codeFor, who, code) {
  const context = await browser.newContext({
    baseURL: origin,
    viewport: desktop,
    locale: "en-US",
    timezoneId: "UTC",
    extraHTTPHeaders: { Origin: origin },
  });
  await context.addInitScript(() => localStorage.setItem("maxitor_cookie_consent", "1"));
  const email = who + "-" + code + "@example.com",
    start = Date.now() - 1000;
  await post(context, "/api/v1/sign-up", { email, password: randomUUID() + "Aa9!" });
  const pin = await codeFor(email, start);
  const { consent_token } = await post(context, "/api/v1/sign-up/confirm", { email, code: pin });
  const { session_token } = await post(context, "/api/v1/account", { consent_token, name: PEOPLE[who].name, accepted: true });
  await context.addCookies([
    { name: "__Host-maxitor_session", value: session_token, url: "https://localhost/", secure: true, httpOnly: true },
  ]);
  return { context, email };
}

async function bind({ context }, code) {
  const { binding } = await post(context, "/api/v1/presence/bind", { code });
  return { "x-maxitor-tab": binding, "x-maxitor-tab-revision": "0" };
}

async function setup(browser, origin, codeFor) {
  assert.match(origin, /^http:\/\/localhost:\d+$/);
  const code = "review-" + Date.now().toString(36) + "-" + randomUUID().slice(0, 4);
  step("register Anna, Ilya and Olga in independent browser contexts");
  const anna = await account(browser, origin, codeFor, "anna", code);
  const ilya = await account(browser, origin, codeFor, "ilya", code);
  const olga = await account(browser, origin, codeFor, "olga", code);
  const people = { anna, ilya, olga };
  await post(anna.context, "/api/v1/organizations", { name: ORG.name, code });
  anna.headers = await bind(anna, code);
  for (const person of [ilya, olga]) {
    const { invitation } = await post(
      anna.context,
      "/api/v1/organizations/invitations",
      { code, email: person.email, is_admin: false },
      anna.headers,
    );
    await post(person.context, "/api/v1/invitations/accept", { invitation_id: invitation.id });
    person.headers = await bind(person, code);
  }
  const page = await anna.context.newPage();
  const errors = [];
  page.on("pageerror", error => errors.push(error.name));
  const build = await marketplace(anna.context, page, code);
  console.log("BUILD", JSON.stringify(build));
  await page.close();
  assert.deepEqual(errors, [], "Marketplace page errors");
  return { browser, origin, code, people, api: "/p/notes/api/" + code, build, maps: {} };
}

async function call(env, who, method, path, data, expected = 200) {
  const { context, headers } = env.people[who];
  const response = await context.request.fetch(env.api + path, { method, headers, data });
  assert.equal(response.status(), expected, method + " " + path.split("?")[0] + " returned " + response.status());
  return response.json();
}
const current = (env, story, view, at = null, who = "anna") =>
  call(env, who, "GET", "/items/" + story.id + "/" + view + (at ? "?at=" + encodeURIComponent(at) : ""));

function midpoint(start, end) {
  const a = Date.parse(start),
    b = Date.parse(end);
  assert.ok(b - a > 1, "Need a real gap between server actions");
  return new Date(Math.floor((a + b) / 2)).toISOString().replace("Z", "000Z");
}
function save(env) {
  if (out)
    writeFileSync(
      join(out, "notes-t032-times.json"),
      JSON.stringify(
        {
          code: env.code,
          build: env.build,
          items: env.maps,
        },
        null,
        2,
      ) + "\n",
    );
}

async function operation(env, story, who, op, key, body, source) {
  const base_revision = story.revisions.length,
    item_id = story.id;
  const note_id = story.keys[key];
  let result;
  if (op === "del") {
    assert.ok(note_id);
    const query = new URLSearchParams({ item_id, base_revision: String(base_revision) });
    result = await call(env, who, "DELETE", "/notes/" + note_id + "?" + query);
  } else if (note_id) {
    result = await call(env, who, "PATCH", "/notes", { item_id, note_id, body, base_body: story.published[key], base_revision });
  } else {
    result = await call(env, who, "POST", "/notes", { item_id, body });
    const draft = await current(env, story, "draft", null, who);
    const note = draft.changes.find(change => change.body === body);
    assert.ok(note?.note_id, "new note must have an ID in its writer's draft");
    story.keys[key] = note.note_id;
  }
  assert.ok(result.changed_at);
  story.operations.push({ source, who, op, key, at: result.changed_at });
  return result.changed_at;
}

async function publish(env, story, revision, resolutions) {
  const { who, n, t, title, release, ops } = revision;
  const result = await call(env, who, "POST", "/revisions", {
    item_id: story.id,
    title,
    comment: title + " · review",
    release,
    resolutions,
  });
  assert.equal(result.number, n);
  story.revisions.push({ n, who, source: t, at: result.changed_at });
  for (const [op, key, body] of ops) {
    if (op === "del") delete story.published[key];
    else story.published[key] = body;
  }
  await verifyPublication(env, story);
}
async function verifyPublication(env, story) {
  const { revision, notes } = await current(env, story, "published");
  const expected = story.revisions.at(-1);
  assert.equal(revision.number, expected.n);
  assert.equal(revision.publisher_name, PEOPLE[expected.who].name);
  assert.equal(Date.parse(revision.at), Date.parse(expected.at));
  const keyed = Object.fromEntries(notes.map(note => [note.id, note.body]));
  assert.deepEqual(keyed, Object.fromEntries(Object.entries(story.published).map(([k, body]) => [story.keys[k], body])));
}

async function applyRevision(env, story, revision) {
  for (const [op, key, body] of revision.ops) {
    const source = revision.n === 6 ? PAST_DRAFT[0].t : "v" + revision.n;
    await operation(env, story, revision.who, op, key, body, source);
  }
  await publish(env, story, revision);
}

async function fixture(env, label, draft = true) {
  step(label + " → recreate REV v1–v6");
  const title = "payments-service" + (label === "direct" ? "" : " " + label);
  const { item_id: id, changed_at: created } = await call(env, "anna", "POST", "/items", { title });
  const story = { id, title, created, keys: {}, revisions: [], operations: [], published: {}, times: {} };
  env.maps[label] = story;
  for (const revision of REV) await applyRevision(env, story, revision);
  const p6 = story.operations.find(op => op.key === "p6");
  story.times.beforeV6 = midpoint(p6.at, story.revisions.at(-1).at);
  const past = await current(env, story, "draft", story.times.beforeV6);
  assert.equal(past.revision.number, 5);
  assert.deepEqual(
    past.changes.map(c => c.note_id),
    [story.keys.p6],
  );
  assert.equal((await current(env, story, "published", story.times.beforeV6)).revision.number, 5);
  story.times.v6 = story.revisions[5].at;
  story.sampleTimes = { "2026-11-09T17:30": story.times.beforeV6 };
  if (draft) {
    step(label + " → recreate Anna's five DRAFT0 changes");
    const moments = [];
    for (const { id, k, body, t } of DRAFT0) moments.push(await operation(env, story, "anna", k === "r" ? "del" : "put", id, body, t));
    story.times.afterTwo = midpoint(moments[1], moments[2]);
    story.times.afterFive = moments[4];
    story.sampleTimes["2026-11-10T10:20"] = story.times.afterTwo;
    const two = await current(env, story, "draft", story.times.afterTwo);
    assert.equal(two.revision.number, 6);
    assert.deepEqual(two.changes.map(c => c.note_id).sort(), [story.keys.p1, story.keys.p2].sort());
    const changes = (await current(env, story, "draft")).changes;
    assert.deepEqual(changes.map(c => c.note_id).sort(), DRAFT0.map(c => story.keys[c.id]).sort());
    assert.equal((await current(env, story, "draft", null, "ilya")).changes.length, 0);
  }
  save(env);
  console.log("HISTORY", label, JSON.stringify({ id, times: story.times }));
  return story;
}
const annaRevision = (n, omit = []) => ({
  n,
  who: "anna",
  t: "Now",
  title: "Refund approvals",
  ops: DRAFT0.filter(d => !omit.includes(d.id)).map(d => [d.k === "r" ? "del" : "put", d.id, d.body]),
});

async function conflicts(env, story) {
  await applyRevision(env, story, V7);
  story.times.olgaV7 = story.revisions.at(-1).at;
  const conflicts = (await current(env, story, "draft")).changes.filter(change => change.conflict);
  const expected = Object.keys(RACE_CHOICE)
    .map(key => story.keys[key])
    .sort();
  assert.deepEqual(conflicts.map(change => change.note_id).sort(), expected);
  const result = await call(
    env,
    "anna",
    "POST",
    "/revisions",
    { item_id: story.id, title: "Refund approvals", comment: "Check conflicts" },
    409,
  );
  assert.equal(result.error, "conflicts");
  assert.deepEqual(result.conflicts.map(c => c.note_id).sort(), expected);
  const before = await current(env, story, "published", story.times.v6);
  const after = await current(env, story, "published", story.times.olgaV7);
  assert.deepEqual([before.revision.number, after.revision.number], [6, 7]);
  const byId = new Map(after.notes.map(note => [note.id, note.body]));
  assert.deepEqual(
    before.notes
      .filter(note => byId.get(note.id) !== note.body)
      .map(note => note.id)
      .sort(),
    expected,
  );
  save(env);
}

async function histories(env) {
  const direct = await fixture(env, "direct");
  const race = await fixture(env, "race");
  step("direct → Anna publishes v7");
  await publish(env, direct, annaRevision(7));
  direct.times.directV7 = direct.revisions.at(-1).at;
  assert.equal((await current(env, direct, "draft")).changes.length, 0);
  step("race → Olga publishes v7, then Anna resolves p2, p4 and p5");
  await conflicts(env, race);
  const resolutions = Object.entries(RACE_CHOICE).map(([key, v]) => ({
    note_id: race.keys[key],
    choice: v === "over" ? "overwrite" : "give_up",
  }));
  await publish(env, race, annaRevision(8, ["p5"]), resolutions);
  race.times.resolvedV8 = race.revisions.at(-1).at;
  assert.equal((await current(env, race, "draft")).changes.length, 0);
  save(env);
  console.log("OUTCOMES", JSON.stringify({ direct: direct.times, race: race.times }));
}

const scenarios = JSON.parse(readFileSync(join(root, "specs/097-maxitor-design-system/notes-scenarios.json"), "utf8"));
const expectedPairs = scenarios.flatMap(({ id, viewports }) => viewports.map(size => id + "-" + size));
async function view(env, size) {
  const mobile = size === "phone";
  const viewport = mobile ? phone : desktop;
  const context = await env.browser.newContext({
    baseURL: env.origin,
    viewport,
    isMobile: mobile,
    hasTouch: mobile,
    locale: "en-US",
    timezoneId: "UTC",
  });
  await context.addCookies(await env.people.anna.context.cookies());
  await context.addInitScript(() => localStorage.setItem("maxitor_cookie_consent", "1"));
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", error => errors.push(error.name));
  page.setDefaultTimeout(12000);
  const panelFrame = frame(page),
    title = panelFrame.locator(".nt-revision");
  const cards = panelFrame.locator(".nt-card");
  const activate = locator => (mobile ? locator.tap() : locator.click());
  const action = name => activate(button(panelFrame, name));
  const dialog = panelFrame.locator(".mx-dialog");
  const filters = panelFrame.locator(".mx-filters");
  const sheet = panelFrame.locator(".mx-filters-button");
  const row = name => filters.getByRole("checkbox", { name, exact: true });
  const address = (story, published = false, query = {}) =>
    "/w/" +
    env.code +
    "/notes/items/" +
    story.id +
    (published ? "/published" : "") +
    (Object.keys(query).length ? "?" + new URLSearchParams(query) : "");
  async function go(story, published = false, query = {}) {
    await page.goto(address(story, published, query), { waitUntil: "domcontentloaded" });
    await page
      .locator(panel + ":not(.waiting)")
      .first()
      .waitFor({ timeout: 45000, state: "attached" });
    if (query.mode !== "side_by_side") {
      await title.waitFor();
      await panelFrame.locator(".mx-bar").waitFor();
    }
  }
  async function record(id, story) {
    const key = id + "-" + size;
    const target = scenarios.find(row => row.id === id);
    assert.ok(target?.viewports.includes(size), key);
    assert.deepEqual(errors, []);
    const url = new URL(page.url());
    const route = url.pathname.split("/notes/items/")[1];
    assert.equal(route, story.id + (target.page === "Published" ? "/published" : ""), key + " item");
    if (out) {
      await page.screenshot({ path: join(out, "live-" + key + ".png"), animations: "disabled", scale: "css" });
    }
    const parts = [];
    for (const child of page.frames().filter(f => new URL(f.url()).pathname.startsWith("/p/notes/"))) {
      parts.push(
        await child.evaluate(() => {
          const rect = selector => {
            const el = document.querySelector(selector);
            if (!el) return null;
            const { x, y, width, height } = el.getBoundingClientRect();
            return [x, y, width, height].map(Math.round);
          };
          return {
            revision: document.querySelector(".nt-ref")?.textContent,
            sections: [...document.querySelectorAll("[data-filter]")].map(el => el.dataset.filter),
            dialog: !!document.querySelector(".mx-dialog"),
            list: !!document.querySelector(".mx-stepper-list"),
            selection: !!document.querySelector(".mx-diff-card"),
            active: document.querySelectorAll(".mx-actions .mx-action").length,
            cards: document.querySelectorAll(".nt-card").length,
            status: [...document.querySelectorAll(".mx-filters [data-sign]")].map(s => s.dataset.sign),
            filters: rect(".mx-filters"),
            actions: rect(".mx-actions"),
            stepper: rect(".mx-stepper"),
            toolbar: rect(".mx-bar"),
            zoom: document.querySelector(".mx-bar-value")?.textContent,
            selected: document.querySelector(".mx-stepper-middle b")?.textContent,
          };
        }),
      );
    }
    assert.equal(parts.length, target.sides?.length ?? 1, key + " Notes frames");
    for (const [index, part] of parts.entries()) {
      const expected = target.sides?.[index] ?? target;
      assert.deepEqual(part.sections, target.filters, key + " filters");
      assert.equal(!!part.stepper, target.compare ?? false, key + " comparison");
      assert.equal(part.active, target.actions, key + " actions");
      assert.equal(part.revision, expected.revision, key + " revision");
      if (expected.steps) assert.equal(part.selected, expected.steps, key + " side " + index);
      if (target.dialog) assert.ok(part.dialog, key + " dialog");
      if (target.selection) assert.ok(part.selection, key + " selection");
      if (target.list) assert.ok(part.list, key + " list");
      assert.equal(part.cards, expected.cards, key + " cards");
    }
    if (target.picker) assert.ok(await page.locator(".mx-scale").isVisible(), key + " picker");
    env.seen ??= {};
    env.seen[key] = { scenario: target.title, path: route, query: Object.fromEntries(url.searchParams), parts };
    if (out) writeFileSync(join(out, "notes-t036-cases.json"), JSON.stringify(env.seen, null, 2) + "\n");
  }
  async function fillAndRedraw(field, value) {
    await field.fill(value);
    await page.setViewportSize({ ...viewport, height: viewport.height - 55 });
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    await page.setViewportSize(viewport);
    assert.equal(await field.inputValue(), value);
  }
  async function openFilters() {
    if (mobile && (await sheet.getAttribute("aria-expanded")) === "false") await activate(sheet);
    await filters.locator(".mx-filter-title").first().waitFor();
  }
  async function closeFilters() {
    if (!mobile) return;
    await activate(button(filters, "Done"));
    await panelFrame.locator('.mx-filters-button[aria-expanded="false"]').waitFor();
  }
  async function toggle(name) {
    const control = row(name);
    const before = await control.getAttribute("aria-checked");
    await activate(control);
    await filters.getByRole("checkbox", { name, exact: true, checked: before === "false" }).waitFor();
  }
  const card = (story, key) => panelFrame.locator('[data-room-anchor="note:' + story.keys[key] + '"]');
  async function tool(story, key, name, published = false) {
    const item = card(story, key);
    if (mobile) {
      await activate(button(item, published ? "Note actions" : "Change actions"));
      await activate(button(dialog, name + (published ? " in my draft" : "")));
    } else await activate(button(item, name));
  }
  const story = label => env.maps[size + "-" + label];
  return {
    env,
    page,
    context,
    size,
    mobile,
    errors,
    f: panelFrame,
    story,
    title,
    cards,
    card,
    dialog,
    action,
    tool,
    record,
    activate,
    openFilters,
    closeFilters,
    toggle,
    row,
    filters,
    sheet,
    address,
    go,
    fillAndRedraw,
  };
}

function expectState(v, scenario, condition) {
  if (condition) return;
  v.env.failures ??= [];
  v.env.failures.push(v.size + " " + scenario);
  console.log("DIFFERENCE", v.size, scenario);
}
const focused = control => control.evaluate(node => document.activeElement === node);

async function draft(v) {
  const {
    page,
    story,
    go,
    mobile,
    cards,
    record,
    f,
    dialog,
    filters,
    sheet,
    activate,
    openFilters,
    closeFilters,
    toggle,
    action,
    tool,
    fillAndRedraw,
    card,
  } = v;
  const normal = story("live");
  await go(normal);
  await page.keyboard.press("Tab");
  assert.ok(await page.evaluate(() => document.activeElement !== document.body));
  assert.equal(await cards.count(), 5);
  assert.deepEqual(await f.locator(".nt-count").allInnerTexts(), ["1 new", "1 deleted", "3 changed"]);
  await record("1.1", normal);
  if (mobile) {
    await record("5.1", normal);
    await activate(button(card(normal, "p2"), "Change actions"));
    await button(dialog, "Edit").waitFor();
    await button(dialog, "Revert").waitFor();
    await record("5.2", normal);
    await page.keyboard.press("Escape");
    await dialog.waitFor({ state: "hidden" });
    await activate(button(page, "The organization's tree"));
    await page.locator(".drawer [aria-current=page]", { hasText: "Draft" }).waitFor();
    await record("5.6", normal);
    await page.keyboard.press("Escape");
    const drawer = page.locator(".mx-tree.drawer");
    await drawer.waitFor({ state: "hidden", timeout: 800 }).catch(() => {});
    expectState(v, "5.6 Escape closes tree", !(await drawer.isVisible()));
    expectState(v, "5.6 Escape returns focus to tree trigger", await focused(button(page, "The organization's tree")));
    if (await drawer.isVisible()) await page.locator(".mx-scrim").tap({ position: { x: phone.width - 10, y: 100 } });
    await page.locator(".drawer").waitFor({ state: "hidden" });
  }
  await openFilters();
  if (mobile) await record("5.5", normal);
  await expectStatusDisks(f, "state", ["+", "~", "−"]);
  await toggle("New");
  await toggle("Changed");
  await f.locator(".nt-state-changed").first().waitFor({ state: "hidden" });
  assert.equal(await cards.count(), 1);
  await closeFilters();
  await record("1.2", normal);
  if (mobile) expectState(v, "5.5 Done returns focus to Filters", await focused(sheet));
  await openFilters();
  await toggle("New");
  await toggle("Changed");
  await closeFilters();
  await cards.nth(4).waitFor();
  await action("New note");
  const editor = dialog.getByLabel("The note's text");
  await fillAndRedraw(editor, "Refunds to a closed card go back as a bank transfer within five working days.");
  assert.ok(await button(dialog, "Write").isEnabled());
  await record("1.4", normal);
  await activate(button(dialog, "Cancel"));
  await tool(normal, "p1", "Edit");
  const inline = card(normal, "p1").getByLabel("The note's text");
  await fillAndRedraw(inline, T.n1b + " The pause doubles each time.");
  assert.ok(await button(card(normal, "p1"), "Save").isEnabled());
  await record("1.5", normal);
  await activate(button(card(normal, "p1"), "Cancel"));
  await tool(normal, "p2", "Revert");
  await button(dialog, "Give up").waitFor();
  await record("1.6", normal);
  await activate(button(dialog, "Keep"));
  await dialog.waitFor({ state: "hidden" });
  assert.equal(await cards.count(), 5);
}

async function revert(v) {
  const { story, go, record, tool, activate, dialog, card, cards, f, openFilters, closeFilters, toggle } = v;
  const item = story("revert");
  await go(item);
  await tool(item, "m1", "Revert");
  await activate(button(dialog, "Remove"));
  await card(item, "m1").waitFor({ state: "detached" });
  await openFilters();
  await f.locator('[data-filter=state] .absent [data-sign="+"]').waitFor();
  await record("1.3", item);
  await toggle("Changed");
  await toggle("Deleted");
  await f.locator(".mx-empty-state", { hasText: "Nothing to show" }).waitFor();
  assert.equal(await cards.count(), 0);
  if (out) await v.page.screenshot({ path: join(out, "only-new-" + v.size + ".png") });
  await toggle("Deleted");
  await toggle("Changed");
  await closeFilters();
  await cards.nth(3).waitFor();
  assert.equal(await f.locator(".nt-state-changed").count(), 3);
  assert.equal(await f.locator(".nt-state-deleted").count(), 1);
}

// Explicitly unchecking every row is different from clearing a filter.
async function noneSelected(v, field, scenario) {
  const { f, filters, cards, activate, page } = v;
  const section = filters.locator('[data-filter="' + field + '"]');
  const rows = section.getByRole("checkbox");
  const count = await rows.count();
  assert.ok(count > 0);
  for (const on of [false, true]) {
    for (let i = 0; i < count; i++) {
      await activate(rows.nth(i));
      await section.getByRole("checkbox", { checked: on }).nth(i).waitFor();
    }
    await page.waitForURL(url => (on ? !url.searchParams.has(field) : url.searchParams.get(field) === ""));
    if (!on) {
      expectState(v, scenario + " " + field + "= hides every card", (await cards.count()) === 0);
      if (out) await page.screenshot({ path: join(out, "none-" + field + "-" + v.size + ".png") });
    } else await f.locator(".nt-card").first().waitFor();
  }
}

async function published(v) {
  const { page, story, go, mobile, cards, record, f, title, filters, activate, openFilters, closeFilters, toggle } = v;
  const normal = story("live");
  await go(normal);
  await openFilters();
  await noneSelected(v, "state", "1.2");
  await closeFilters();
  await go(normal, true);
  assert.match(await title.innerText(), /v6\s*Sandbox resets/);
  assert.equal(await cards.count(), 7);
  await record("2.1", normal);
  if (mobile) await record("5.4", normal);
  await openFilters();
  assert.deepEqual(await filters.locator(".mx-filter-title").allTextContents(), ["Authors", "Written", "Last change"]);
  await toggle(PEOPLE.anna.name);
  await toggle(PEOPLE.ilya.name);
  await cards.nth(1).waitFor();
  assert.equal(await cards.count(), 2);
  assert.ok((await cards.allInnerTexts()).every(note => note.includes(PEOPLE.olga.name)));
  await closeFilters();
  await record("2.2", normal);
  await openFilters();
  await toggle(PEOPLE.anna.name);
  await toggle(PEOPLE.ilya.name);
  await noneSelected(v, "author", "2.2");
  for (const field of ["written", "changed"]) {
    const section = filters.locator('[data-filter="' + field + '"]');
    const reveal = async () => {
      await openFilters();
      const button = section.locator(".mx-filter-title");
      if ((await button.getAttribute("aria-expanded")) === "false") await activate(button);
    };
    await reveal();
    await activate(section.locator('[data-bound="to"]'));
    const picker = f.getByRole("dialog", { name: "Choose dates" });
    const to = picker.getByLabel("To", { exact: true });
    await to.fill("2000-01-01");
    await to.press("Enter");
    await activate(button(picker, "Apply"));
    await page.waitForURL(url => url.searchParams.get(field) === "..2000-01-01");
    await f.locator(".mx-empty-state", { hasText: "Nothing to show" }).waitFor();
    assert.equal(await cards.count(), 0);
    await reveal();
    await activate(section.locator(".mx-filter-clear"));
    await cards.nth(6).waitFor();
    await page.waitForURL(url => !url.searchParams.has(field));
  }
  await closeFilters();
}

async function deletion(v) {
  const { story, go, tool, record, card, activate, f } = v;
  const item = story("delete");
  await go(item, true);
  await tool(item, "p6", "Delete", true);
  const mark = card(item, "p6").locator(".nt-mark", { hasText: "In your draft: deleted" });
  await mark.waitFor();
  await record("2.4", item);
  await activate(mark);
  await f.locator(".nt-revision", { hasText: "Your draft" }).waitFor();
  await card(item, "p6").locator(".nt-kind", { hasText: "Deleted" }).waitFor();
}

async function empty(v) {
  const { env, go, record, dialog, action, activate, f } = v;
  const item = env.maps.empty;
  await go(item);
  await f.locator(".mx-empty-state", { hasText: "Your draft is empty" }).waitFor();
  await record("1.8", item);
  await action("Publish");
  await dialog.locator(".nt-sec", { hasText: "0 changes" }).waitFor();
  assert.ok(await button(dialog, "Publish v7").isDisabled());
  await dialog.getByLabel("Title").fill("Another revision");
  await dialog.getByLabel("Comment").fill("No new changes");
  await activate(button(dialog, "Publish v7"));
  await dialog.locator(".nt-said", { hasText: "nothing to publish" }).waitFor();
  await activate(button(dialog, "Cancel"));
}

async function past(v) {
  const { page, story, go, title, cards, card, record, f, activate } = v;
  const item = story("live");
  for (const [sample, published] of [
    ["4.1", true],
    ["4.1a", false],
  ]) {
    await go(item, published);
    await activate(page.locator(".mx-pill-main"));
    await page.locator(".mx-modes [role=radio]", { hasText: "Diff" }).waitFor();
    await page.locator(".mx-modes [role=radio]", { hasText: "Side by side" }).waitFor();
    await page.locator(".mx-card .mx-point-ref", { hasText: "v6" }).first().waitFor();
    await record(sample, item);
    await page.keyboard.press("Escape");
    await page.locator(".mx-modes").waitFor({ state: "hidden" });
  }
  for (const [id, published, at, count] of [
    ["4.2", false, item.times.afterTwo, 2],
    ["4.3", true, item.times.beforeV6, 6],
    ["4.4", false, item.times.beforeV6, 1],
  ]) {
    await go(item, published, { at });
    assert.equal(await cards.count(), count, id);
    if (id === "4.3") assert.match(await title.innerText(), /v5\s*Partial refunds/);
    if (id === "4.4") await card(item, "p6").waitFor();
    assert.equal(await f.locator(".nt-tools,.mx-actions button").count(), 0, id + " remains read-only");
    await record(id, item);
  }
}

async function listAndSelect(v, item, published) {
  const { f, activate, record, page } = v;
  const stepper = f.locator(".mx-stepper-middle");
  const list = f.locator(".mx-stepper-list");
  const detail = f.locator(".mx-diff-card");
  assert.equal(await f.getByRole("button", { name: /^New note$|^Publish$/ }).count(), 0);
  await stepper.waitFor();
  assert.equal((await stepper.innerText()).trim(), "3 changes");
  await activate(stepper);
  const changes = list.locator(".mx-stepper-row");
  await changes.nth(2).waitFor();
  assert.equal(await changes.count(), 3);
  const titles = await list.locator(".mx-stepper-title").allTextContents();
  expectState(
    v,
    "4.12 internal status must not appear in change labels",
    titles.every(t => !/^(new|changed|deleted)\|/.test(t)),
  );
  await record(published ? "4.6" : "4.12", item);
  await page.keyboard.press("Escape");
  await list.waitFor({ state: "hidden" });
  expectState(v, (published ? "4.6" : "4.12") + " Escape returns focus to stepper", await focused(stepper));
  await activate(stepper);
  const camera = () => f.locator(".mx-canvas-scene").evaluate(el => getComputedStyle(el).transform);
  const before = await camera();
  await activate(changes.nth(1));
  await detail.waitFor();
  await f.locator(".mx-stepper-middle b", { hasText: "2 of 3" }).waitFor();
  await list.waitFor({ state: "hidden" });
  for (let i = 0; i < 30 && before === (await camera()); i++) await delay(60);
  expectState(v, (published ? "4.7" : "4.11") + " camera locates the chosen card", before !== (await camera()));
  await record(published ? "4.7" : "4.11", item);
  await page.keyboard.press("Escape");
  await detail.waitFor({ state: "hidden" });
  await page.keyboard.press("Shift+ArrowDown");
  await f.locator(".mx-stepper-middle b", { hasText: "1 of 3" }).waitFor();
  await detail.waitFor();
  await page.keyboard.press("Escape");
  await detail.waitFor({ state: "hidden" });
}

async function compareDraft(v) {
  const { page, story, go, record, activate, f } = v;
  const item = story("live");
  await go(item, false, { mode: "diff", from: item.times.afterTwo });
  await f.locator(".mx-stepper").waitFor();
  await activate(page.locator(".mx-pill-main"));
  await page.locator(".mx-modes [role=radio][aria-checked=true]", { hasText: "Diff" }).waitFor();
  await record("4.9", item);
  await page.keyboard.press("Escape");
  await page.locator(".mx-modes").waitFor({ state: "hidden" });
  await record("4.10", item);
  await listAndSelect(v, item, false);
}
async function comparePublished(v) {
  const { page, story, go, record, activate, f, filters, cards, openFilters, closeFilters, toggle } = v;
  const item = story("collision");
  await go(item, true, { mode: "diff", from: item.times.v6 });
  await f.locator(".mx-stepper").waitFor();
  await record("4.5", item);
  await openFilters();
  assert.deepEqual(await filters.locator(".mx-filter-title").allTextContents(), ["Changes", "Authors", "Written", "Last change"]);
  await expectStatusDisks(f, "change", ["+", "~", "−", "="]);
  await filters.locator('.absent [data-sign="+"]').waitFor();
  await toggle("Unchanged");
  await cards.nth(3).waitFor({ state: "detached" });
  assert.equal(await cards.count(), 3);
  await toggle("Unchanged");
  await noneSelected(v, "change", "4.5");
  await closeFilters();
  await listAndSelect(v, item, true);
  await go(item, true, { mode: "side_by_side", from: item.times.v6 });
  const halves = page.locator(".mx-half");
  const a = halves.first().frameLocator(panel),
    b = halves.last().frameLocator(panel);
  await a.locator(".nt-revision", { hasText: "Sandbox resets" }).waitFor({ state: "attached" });
  await b.locator(".nt-revision", { hasText: V7.title }).waitFor();
  assert.equal(await halves.count(), 2);
  // Each panel loads its publication before the other revision arrives. The hidden
  // phone half must also finish comparing before either side is measured.
  await Promise.all([a, b].map(side => side.locator(".mx-stepper").waitFor({ state: "attached" })));
  if (v.mobile) {
    await activate(page.locator(".phone-shown .mx-flip .a"));
    await a.locator(".nt-revision").waitFor();
    assert.ok(!(await b.locator(".nt-revision").isVisible()));
    await activate(page.locator(".phone-shown .mx-flip .b"));
    await b.locator(".nt-revision").waitFor();
  }
  await record("4.8", item);
}

// Keep the actual edit and race paths live. The first pair of items remains immutable evidence.
async function publication(v, item, race) {
  const { env, page, activate, dialog, record, f, action, fillAndRedraw } = v;
  const revision = annaRevision(race ? 8 : 7, race ? ["p5"] : []);
  await action("Publish");
  const submit = button(dialog, "Publish v" + revision.n);
  await fillAndRedraw(dialog.getByLabel("Title"), revision.title);
  await dialog.getByLabel("Comment").fill("Review and publish the handbook.");
  assert.equal(await dialog.getByLabel("Title").inputValue(), revision.title);
  if (race) {
    await dialog.locator(".nt-conflict").nth(2).waitFor();
    assert.equal(await dialog.locator(".nt-conflict").count(), 3);
    await record("3.3", item);
    const names = { p2: "Overwrite with mine", p4: "Restore it with mine", p5: "Keep theirs" };
    for (const key of Object.keys(RACE_CHOICE)) {
      assert.ok(await submit.isDisabled());
      await activate(button(dialog, names[key]));
      if (key === "p2" && v.mobile) await record("5.3", item);
    }
    assert.equal(await dialog.locator(".nt-conflict.overwrite").count(), 2);
    assert.equal(await dialog.locator(".nt-conflict.give_up").count(), 1);
    await record("3.4", item);
  } else {
    assert.equal(await dialog.locator(".nt-list > div").count(), 5);
    await record("3.1", item);
  }
  assert.ok(await submit.isEnabled());
  await activate(submit);
  await page.waitForURL(url => url.pathname.endsWith("/published"), { waitUntil: "commit", timeout: 30000 });
  await f.locator(".nt-revision", { hasText: revision.title }).waitFor();
  const actual = await current(env, item, "published");
  assert.equal(actual.revision.number, revision.n);
  assert.equal(actual.revision.publisher_name, PEOPLE.anna.name);
  const reference = env.maps[race ? "race" : "direct"];
  assert.deepEqual(actual.notes.map(n => n.body).sort(), Object.values(reference.published).sort());
  assert.equal((await current(env, item, "draft")).changes.length, 0);
  item.revisions.push({ n: revision.n, who: "anna", source: "Now", at: actual.revision.at });
  item.times[race ? "resolvedV8" : "directV7"] = actual.revision.at;
  item.published = { ...reference.published };
  save(env);
  await record(race ? "3.5" : "3.2", item);
}

async function activeEdit(v) {
  const { page, story, go, record, tool, card, activate, f } = v;
  const item = story("live");
  await go(item, true);
  await tool(item, "p3", "Edit", true);
  await page.waitForURL(url => url.searchParams.get("edit") === item.keys.p3);
  const note = card(item, "p3");
  const editor = note.getByLabel("The note's text");
  await editor.waitFor();
  assert.equal(await editor.inputValue(), T.n3);
  await record("2.3", item);
  await activate(button(note, "Cancel"));
  await page.waitForURL(url => !url.searchParams.has("edit"));
  await f.locator(".nt-edit").waitFor({ state: "detached" });
  await publication(v, item, false);
}
async function collide(v) {
  const { env, story, go, f } = v;
  const item = story("collision");
  await go(item);
  assert.equal(await f.locator(".nt-meet").count(), 0);
  await conflicts(env, item);
  await go(item);
  await f.locator(".nt-race").waitFor();
  assert.equal(await f.locator(".nt-meet").count(), 3);
  await v.record("1.7", item);
}
async function resolveRace(v) {
  const item = v.story("collision");
  await v.go(item);
  await publication(v, item, true);
}

// Withhold the first page response, then return an unavailable page. Retry reaches the real running frontend.
async function recover(v) {
  const { env, page, f, activate, size } = v;
  const item = env.maps.empty;
  const route = env.origin + "/p/notes/" + env.code + "/items/" + item.id + "*";
  const gate = Promise.withResolvers();
  await page.route(
    route,
    async request => {
      await gate.promise;
      await request.fulfill({ status: 503, contentType: "text/plain", body: "This sample page is not available." });
    },
    { times: 1 },
  );
  await page.goto(v.address(item), { waitUntil: "domcontentloaded" });
  try {
    await page.locator(panel + ".waiting").waitFor({ state: "attached" });
    if (out) await page.screenshot({ path: join(out, "pending-" + size + ".png") });
  } finally {
    gate.resolve();
  }
  const notice = page.locator(".mx-panel-note");
  await notice.waitFor({ timeout: 26000 });
  if (out) await page.screenshot({ path: join(out, "retry-" + size + ".png") });
  await activate(button(notice, "Try again"));
  await f.locator(".nt-revision").waitFor();
  await notice.waitFor({ state: "hidden" });
  await page.locator(panel + ":not(.waiting)").waitFor();
  const visitor = await env.browser.newContext({ baseURL: env.origin, viewport: v.mobile ? phone : desktop });
  try {
    const response = await visitor.request.get(env.api + "/items/" + item.id + "/published", { maxRedirects: 0 });
    assert.equal(response.status(), 401, "guest cannot read Notes");
    const guest = await visitor.newPage();
    await guest.goto(v.address(item), { waitUntil: "domcontentloaded" });
    await guest.waitForURL(url => url.pathname === "/" && url.searchParams.get("next") === "/w/" + env.code, { timeout: 10000 });
    await guest.getByLabel("Email").waitFor();
    assert.equal(await guest.locator(panel).count(), 0);
    if (out) await guest.screenshot({ path: join(out, "notes-denied-" + size + ".png") });
  } finally {
    await visitor.close();
  }
  console.log("RECOVERED", size);
}

async function longInput(v) {
  const { story, go, fillAndRedraw, dialog, f, page, action, activate, mobile } = v;
  const item = story("revert");
  await go(item);
  await action("New note");
  const content = "Check duplicate payments. ".repeat(32).trim();
  const editor = dialog.getByLabel("The note's text");
  await fillAndRedraw(editor, content);
  if (out) await page.screenshot({ path: join(out, "notes-long-" + v.size + ".png") });
  await activate(button(dialog, "Write"));
  const added = f.locator(".nt-state-new");
  await added.waitFor();
  assert.equal(await added.locator(".nt-body").textContent(), content);
  if (mobile) {
    await activate(button(added, "Change actions"));
    await activate(button(dialog, "Edit"));
  } else await activate(button(added, "Edit"));
  const edit = added.getByLabel("The note's text");
  await fillAndRedraw(edit, "Check duplicate payments before settlement.");
  await activate(button(added, "Save"));
  await added.locator(".nt-body", { hasText: "before settlement" }).waitFor();
  console.log("RETAINED", v.size);
}

// Match Draft 1.3 in the same catalog entry a reviewer opens from the guide.
async function catalogDraft(v) {
  const { page, activate, mobile } = v;
  await page.goto("/design-system/examples/panel.note-heading?sample=default", { waitUntil: "domcontentloaded" });
  await activate(page.locator(".nt-revision button"));
  const cards = page.locator(".nt-card");
  const section = page.locator('[data-filter="state"]');
  await cards.nth(3).waitFor();
  assert.equal(await cards.count(), 4);
  if (mobile) await activate(page.locator(".mx-filters-button"));
  await expectStatusDisks(page, "state", ["+", "~", "−"]);
  await section.locator('.absent [data-sign="+"]').waitFor();
  for (const name of ["Deleted", "Changed"]) {
    await activate(section.getByRole("checkbox", { name }));
    await section.getByRole("checkbox", { name, checked: false }).waitFor();
  }
  if (mobile) await activate(button(page, "Done"));
  await page.locator(".mx-empty-state", { hasText: "Nothing to show" }).waitFor();
  assert.equal(await cards.count(), 0);
  if (out) await page.screenshot({ path: join(out, "only-new-catalog-" + v.size + ".png") });
  await activate(button(page, "Clear filters"));
  await cards.nth(3).waitFor();
  assert.equal(await cards.count(), 4);
}

async function viewport(env, size) {
  for (const item of ["live", "collision", "revert", "delete"]) await fixture(env, size + "-" + item);
  const v = await view(env, size);
  try {
    await draft(v);
    await revert(v);
    await empty(v);
    await published(v);
    await deletion(v);
    await past(v);
    await compareDraft(v);
    await activeEdit(v);
    await collide(v);
    await comparePublished(v);
    await resolveRace(v);
    await longInput(v);
    await recover(v);
    try {
      await catalogDraft(v);
    } catch (error) {
      expectState(v, "1.3 catalog State filter: " + error.message.split("\n")[0], false);
    }
    assert.deepEqual(v.errors, [], size + " page errors");
  } finally {
    await v.context.close();
  }
}

function verifyCoverage(env) {
  assert.equal(scenarios.length, 36);
  assert.equal(expectedPairs.length, 66);
  assert.deepEqual(Object.keys(env.seen).sort(), [...expectedPairs].sort(), "Missing live Notes scenarios");
  assert.deepEqual(env.failures ?? [], [], "Notes regressions");
}

export async function checkDesignNotes(browser, base, codeFor) {
  if (out) mkdirSync(out, { recursive: true });
  const env = await setup(browser, base, codeFor);
  try {
    await histories(env);
    await fixture(env, "empty", false);
    for (const size of ["desktop", "phone"]) await viewport(env, size);
    verifyCoverage(env);
    console.log("OK   Notes · " + expectedPairs.length + " screen and viewport pairs, publication, conflict and recovery");
  } finally {
    await Promise.all(Object.values(env.people).map(person => person.context.close()));
  }
}
