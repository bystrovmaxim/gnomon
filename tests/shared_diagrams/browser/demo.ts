/** Test users are disposable. Use a private, temporary directory and a loopback stand with local mail. */
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { randomUUID } from "node:crypto";
import { join } from "node:path";
import { setTimeout as wait } from "node:timers/promises";
import { chromium, type Browser, type Page } from "playwright";

export const url = process.env.MAXITOR_STAND_URL!;
assert(["localhost", "127.0.0.1"].includes(new URL(url).hostname));
const outbox = process.env.MAXITOR_STAND_OUTBOX!;
const directory = process.env.DEMO_PRIVATE!;
const key = join(directory, "run");
if (!existsSync(key)) writeFileSync(key, Date.now().toString(36), { mode: 0o600 });
const run = readFileSync(key, "utf8");
export const code = (suffix: string) => "draw-" + run + "-" + suffix;
export const frame = (page: Page, number = 0) => page.frameLocator("iframe.mx-panel-frame").nth(number);
export const start = () => chromium.launch({ args: ["--enable-unsafe-swiftshader"] });

async function confirm(email: string) {
  for (let i = 0; i < 80; i++) {
    for (const file of readdirSync(outbox).reverse()) {
      const raw = readFileSync(join(outbox, file), "utf8");
      const match = raw.includes("To: " + email) && raw.match(/^Subject: (\d{3}) (\d{3})/m);
      if (match) return match[1] + match[2];
    }
    await wait(200);
  }
  throw new Error("No confirmation letter in the local outbox");
}

export async function account(browser: Browser, name: string, width = 1440, invite?: Page) {
  const path = join(directory, name + ".json");
  const saved = existsSync(path);
  const page = await browser.newPage({ viewport: { width, height: 860 }, storageState: saved ? path : undefined });
  page.setDefaultTimeout(18000);
  if (saved) return page;
  const email = name.toLowerCase() + "-" + run + "@example.com";
  if (invite) {
    await invite.goto(url + "/w/" + code("both") + "/core/settings/users");
    const admin = frame(invite);
    await admin.getByRole("button", { name: "Invite", exact: true }).click();
    await admin.getByLabel("Email", { exact: true }).fill(email);
    await admin.getByRole("button", { name: "Send the invitation" }).click();
    await admin.locator(".drawer .admin-user-status").getByText("Sent", { exact: true }).waitFor();
  }
  await page.goto(url + "/sign-up");
  await page.getByLabel("Email").waitFor();
  const accept = page.getByRole("button", { name: "Accept", exact: true });
  if (await accept.isVisible()) await accept.click();
  await page.getByLabel("Email").fill(email);
  await page.locator("#pw-new-password").fill("Demo-" + randomUUID());
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("Six-digit code").fill(await confirm(email));
  await page.getByRole("button", { name: "Confirm" }).click();
  await page.waitForURL("**/sign-in/new-account");
  await page.getByLabel("Your name").fill(name);
  await page.locator(".check").click();
  await page.getByRole("button", { name: "Create account" }).click();
  if (invite) {
    await page.locator(".orow.inv").getByRole("button", { name: "Accept" }).click();
    await page.waitForURL("**/w/" + code("both"));
  } else await page.waitForURL("**/new");
  await page.context().storageState({ path });
  return page;
}

export async function install(page: Page, suffix: string) {
  const org = code(suffix);
  const base = url + "/w/" + org;
  const receipt = join(directory, org);
  if (!existsSync(receipt)) {
    await page.goto(url + "/new");
    await page.getByLabel("Organization’s name").fill(org);
    await page.getByText("free", { exact: true }).waitFor();
    await page.getByRole("button", { name: "Register and enter" }).click();
    await page.waitForURL("**/w/" + org);
    writeFileSync(receipt, "");
  }
  for (const name of (suffix === "both" ? ["a", "b"] : [suffix])) {
    const title = "Diagrams " + name.toUpperCase();
    const ready = receipt + "-" + name;
    if (existsSync(ready)) continue;
    await page.goto(base + "/core/settings/plugins");
    const admin = frame(page);
    await admin.getByRole("radio", { name: /Marketplace/ }).click();
    const card = admin.locator(".mcard").filter({ hasText: title });
    const add = card.getByRole("button", { name: "Install", exact: true });
    if (await add.isVisible() || await add.waitFor({timeout:3000}).then(() => true, () => false)) {
      await add.click();
      await admin.getByRole("button", { name: "Install " + title, exact: true }).click();
    } else await admin.getByRole("radio", { name: /Installed/ }).click();
    const row = admin.locator(".prow", { hasText: title });
    console.log("Waiting for", title, suffix);
    await row.locator(".stt.enabled, .stt.failed").waitFor({ timeout: 600000 });
    assert.equal(await row.locator(".stt.failed").count(), 0, await row.innerText());
    await page.goto(base);
    await page.locator(".mx-node", { hasText: title }).first().waitFor();
    // The installation row is enabled before the runner starts both images.
    const api = url + "/p/diagram_" + name + "/api/" + org + "/follow-contract";
    const deadline = Date.now() + 600000;
    for (;;) {
      const response = await page.request.get(api);
      if (response.ok()) {
        assert.deepEqual(await response.json(), { version: 1 });
        await response.dispose();
        break;
      }
      const status = response.status();
      await response.dispose();
      assert([502, 503].includes(status) && Date.now() < deadline, title + " backend returned " + status);
      await wait(1500);
    }
    writeFileSync(ready, "");
    console.log("Installed", title, suffix);
  }
  if (suffix !== "both") {
    await page.goto(base);
    await page.locator(".mx-tree").first().waitFor();
    assert.equal(await page.locator(".mx-node", { hasText: suffix === "a" ? "Diagrams B" : "Diagrams A" }).count(), 0);
  }
}
