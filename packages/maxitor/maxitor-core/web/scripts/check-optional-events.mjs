// End-to-end exercise against the local events stand. Each private wheel has exactly one owner.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { assertIcons } from "./audit-icons.mjs";
import { account, button, frame, installed, post, waitForRunner, workspace } from "./check-optional-plugins.mjs";

const project = fileURLToPath(new URL("../../../../../", import.meta.url));
const build = fileURLToPath(new URL("../../tests/events_host/browser_releases.py", import.meta.url));
const notes = { title: "Notes", id: "io.github.bystrovmaxim.notes", shortName: "notes" };
const market = panel => panel.getByRole("radio", { name: /Marketplace/ });
const api = org => "/api/v1/organizations/" + org.code + "/plugins";

export async function upload(org, plugin, throughDialog) {
  const { panel, owner, code, headers } = org;
  if (throughDialog) {
    await button(panel, "Add a private plugin").press("Enter");
    await button(panel, "Upload a wheel").click();
    await panel.getByLabel("Choose a wheel").setInputFiles(plugin.path);
    await panel.getByText(plugin.sha256, { exact: true }).waitFor();
    await button(panel, "Add and check").click();
  } else {
    const added = await post(owner, "/api/v1/plugins/private/upload", {
      code, file_name: plugin.path.split("/").pop(), content_base64: readFileSync(plugin.path).toString("base64"),
    }, headers);
    assert.equal(added.sha256, plugin.sha256);
    plugin.versionId = added.version_id;
    await org.admin.reload();
  }
  await market(panel).click();
  const checked = button(panel, plugin.title);
  await checked.or(panel.locator(".mcard .pnote.bad")).first().waitFor({timeout: 90_000});
  assert.ok(await checked.isVisible(), (await panel.locator(".mcard .pnote.bad").allTextContents()).join(" "));
  const details = await owner.request.get(api(org) + "/" + plugin.id);
  assert.equal(details.status(), 200);
  const release = await details.json();
  assert.equal(release.private, true);
  assert.equal(release.sha256, plugin.sha256);
  assert.equal(release.name, plugin.shortName);
}

export async function install(org, plugin, review = false) {
  const { panel, owner, code } = org;
  await market(panel).click();
  const card = panel.locator(".mcard").filter({ has: button(panel, plugin.title) });
  const start = button(card, "Install");
  await start.press("Enter");
  const confirm = button(panel, "Install " + plugin.title);
  if (review) {
    const changes = panel.locator(".plugin-effects.plugin-access");
    await changes.getByText("Notes → Optional observer", { exact: true }).waitFor();
    for (const event of ["ItemAddedEvent", "ItemRenamedEvent"]) {
      await changes.getByRole("rowheader", { name: new RegExp(event) }).waitFor();
    }
    await button(panel, "Cancel").press("Enter");
    const listing = await (await owner.request.get(api(org))).json();
    assert.deepEqual(listing.installed.map(row => row.title), ["Optional observer"]);
    await start.press("Enter");
  }
  await confirm.click();
  const row = installed(panel, plugin.title);
  await row.locator(".stt.enabled, .stt.failed").waitFor({timeout: 300_000});
  assert.equal(await row.locator(".stt.failed").count(), 0, await row.innerText());
  console.log(code, "enabled", plugin.title);
}

export async function installMixed(org, releases) {
  const { writer, mixed: observer } = releases;
  for (const release of [writer, observer]) {
    await upload(org, release, false);
    await install(org, release);
  }
  await install(org, notes);
  await waitForRunner(org.owner, "/p/notes/api/" + org.code + "/lists/list_items");
  await waitForRunner(org.owner, "/p/" + observer.shortName + "/api/" + org.code + "/result");
  return { writer, observer };
}

export async function submitNote(org, title) {
  const item = await post(org.owner, "/p/notes/api/" + org.code + "/items", { title }, org.headers);
  return item.item_id;
}

export async function resultCount(org, observer) {
  const response = await org.owner.request.get("/p/" + observer.shortName + "/api/" + org.code + "/result");
  assert.equal(response.status(), 200);
  const { count } = await response.json();
  assert.ok(Number.isSafeInteger(count));
  return count;
}


async function inspect(org, observer, active) {
  const { admin, panel } = org;
  const opener = button(installed(panel, observer.title), "Details");
  await opener.press("Enter");
  const rules = panel.locator(".plugin-rule");
  await rules.nth(1).waitFor();
  assert.deepEqual(await rules.locator("strong").allTextContents(), ["ItemAddedEvent", "ItemRenamedEvent"]);
  assert.equal(await rules.getByText(active ? "Active" : "Inactive", { exact: true }).count(), 2);
  if (!active) assert.match(await rules.first().innerText(), /[Ss]ource .*installed|Install the source/);
  await assertIcons(admin);
  const desktop = admin.viewportSize();
  await admin.setViewportSize({width: 375, height: 790});
  const dialog = panel.locator(".plugin-overview");
  await dialog.waitFor();
  assert.ok(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth + 1), "Long package data overflowed");
  await admin.setViewportSize(desktop);
  await button(panel, "Close").last().press("Enter");
  await dialog.waitFor({ state: "detached" });
}

async function standalone(org, observer) {
  await upload(org, observer, true);
  await install(org, observer);
  await inspect(org, observer, false);
  const { code, owner, root, headers } = org;
  const api = "/p/notes/api/" + code;
  // The gateway publishes the frontend and the API independently on a cold install.
  await Promise.all([
    waitForRunner(owner, "/p/" + observer.shortName + "/api/" + code + "/result"),
    waitForRunner(owner, "/p/" + observer.shortName + "/" + code),
  ]);
  const page = await owner.newPage();
  await page.goto(root + "/" + observer.shortName);
  const count = frame(page).locator("output");
  const expectCount = async n => {
    await count.filter({hasText: new RegExp("^" + n + "$")}).waitFor({timeout: 65_000});
    assert.equal(await resultCount(org, observer), n);
  };
  await expectCount(0);
  await install(org, notes, true);
  await inspect(org, observer, true);
  await waitForRunner(owner, api + "/lists/list_items");
  const item = await post(owner, api + "/items", { title: "First title" }, headers);
  await expectCount(1);
  const rename = await owner.request.patch(api + "/items", {
    headers, data: { item_id: item.item_id, title: "Second title", base_moment: item.changed_at },
  });
  assert.equal(rename.status(), 200);
  await expectCount(2);
  await assertIcons(page);
  console.log("OK   Independent install, inactive coverage, cancelled preview, two active rules and counts 0 → 1 → 2");
}

export async function checkOptionalEvents(browser, base, codeFor) {
  const url = new URL(base);
  assert.equal(url.hostname, "localhost", "Use the isolated events stand with file outbox");
  const temp = mkdtempSync(join(tmpdir(), "optional-events-"));
  const contexts = [];
  try {
    const releases = JSON.parse(execFileSync("uv", ["run", "--frozen", "--extra", "dev", "python", build, temp],
      {cwd: project, encoding: "utf8"}));
    for (let index = 0; index < 2; index++) {
      const ctx = await browser.newContext({baseURL: base, extraHTTPHeaders: {Origin: url.origin}, viewport: {width: 1366, height: 925}});
      contexts.push(ctx);
      ctx.setDefaultTimeout(25_000);
      await ctx.addInitScript(() => localStorage.setItem("maxitor_cookie_consent", "1"));
    }
    const [owner, member] = contexts;
    const run = Date.now().toString(36);
    await account(owner, "events-owner-" + run, codeFor);
    const email = await account(member, "events-reader-" + run, codeFor);
    const org = await workspace(owner, member, email, "events-" + run);
    await standalone(org, releases.standalone);
    const { checkEventRecovery } = await import("./check-event-recovery.mjs");
    await checkEventRecovery(browser, base, codeFor, releases);
  } finally {
    await Promise.all(contexts.map(ctx => ctx.close()));
    rmSync(temp, { recursive: true, force: true });
  }
}
