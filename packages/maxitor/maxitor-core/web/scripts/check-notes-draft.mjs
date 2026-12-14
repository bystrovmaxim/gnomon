// Run against a local stand with Notes installed and an existing item.
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { chromium } from "playwright";

const origin = new URL(process.env.MAXITOR_STAND_URL ?? "http://localhost:3000").origin;
const code = process.env.MAXITOR_STAND_CODE ?? "demo";
const email = process.env.MAXITOR_STAND_EMAIL;
const password = process.env.MAXITOR_STAND_PASSWORD;
assert(email && password, "Set MAXITOR_STAND_EMAIL and MAXITOR_STAND_PASSWORD");
const api = origin + "/p/notes/api/" + encodeURIComponent(code);
const touch = process.argv.includes("--touch");
const keyboard = process.argv.includes("--keyboard");
const browser = await chromium.launch({ channel: process.env.MAXITOR_CHROME_CHANNEL });
try {
  const context = await browser.newContext({
    baseURL: origin,
    ...(touch ? { hasTouch: true, isMobile: true, viewport: { width: 390, height: 844 } } : {}),
  });
  const login = await context.request.post("/api/v1/sign-in/password", { data: { email, password }, headers: { origin } });
  assert(login.ok(), "Sign-in returned " + login.status());
  const token = (await login.json()).session_token;
  await context.addCookies([{ name: "__Host-maxitor_session", value: token, url: "https://" + new URL(origin).host + "/", secure: true, httpOnly: true }]);
  const apiContext = await browser.newContext({
    baseURL: origin,
    extraHTTPHeaders: { cookie: "__Host-maxitor_session=" + token },
  });
  const request = apiContext.request;
  const listing = await request.get(api + "/lists/list_items");
  assert(listing.ok(), "Item list returned " + listing.status());
  const { entries } = await listing.json();
  const item = process.env.MAXITOR_NOTES_ITEM ?? entries[0]?.key;
  assert(item, "Provide a Notes item or create a test item on the stand");
  const draftUrl = api + "/items/" + encodeURIComponent(item) + "/draft";
  const marker = "Notes browser check " + randomUUID();
  async function ownChange() {
    const result = await request.get(draftUrl);
    assert(result.ok(), "Draft returned " + result.status());
    return (await result.json()).changes.find(change => change.body === marker);
  }
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  const frame = page.frameLocator("iframe.mx-panel-frame").first();
  const notesPath = "/w/" + encodeURIComponent(code) + "/notes";
  if (process.argv.includes("--tree-only")) {
    assert(entries.length, "The tree check needs a populated Notes list");
    await page.goto(notesPath);
    const tree = page.getByRole("tree", { name: "Notes", exact: true });
    async function activate(locator) {
      if (touch) return locator.tap();
      if (keyboard) {
        await locator.focus();
        return page.keyboard.press("Enter", { delay: 200 });
      }
      // Allow a presence update between pointer-down and pointer-up, as in an ordinary press.
      return locator.click({ delay: 200 });
    }
    for (const entry of entries) {
      const row = page.getByRole("button", { name: entry.title, exact: true });
      const branch = tree.getByRole("treeitem").filter({ has: row });
      for (const title of ["Draft", "Published"]) {
        if (touch) await page.getByRole("button", { name: "The organization's tree" }).tap();
        await branch.waitFor();
        if (await branch.getAttribute("aria-expanded") !== "true") {
          await activate(branch.getByRole("button", { name: entry.title, exact: true }));
        }
        const link = branch.getByRole("link", { name: title, exact: true });
        const expected = notesPath + "/items/" + encodeURIComponent(entry.key) + (title === "Published" ? "/published" : "");
        assert.equal(await link.getAttribute("href"), expected);
        await activate(link);
        await page.waitForURL(url => url.pathname === expected);
        await frame.getByRole("application", { name: title, exact: true }).waitFor();
      }
    }
    console.log(origin, touch ? "touch" : keyboard ? "keyboard" : "mouse", "— opened Draft and Published for", entries.length, "item(s)");
  } else {
    await page.goto(notesPath + "/items/" + encodeURIComponent(item));
    await frame.getByRole("button", { name: "New note", exact: true }).click();
    await frame.getByRole("textbox", { name: "The note's text" }).fill(marker);
    try {
      const [saved] = await Promise.all([
        page.waitForResponse(res => res.url() === api + "/notes" && res.request().method() === "POST"),
        frame.getByRole("button", { name: "Write", exact: true }).click(),
      ]);
      const reply = await saved.json();
      assert(saved.ok(), "Write returned " + saved.status() + " " + (reply.error ?? ""));
      assert(await ownChange(), "The saved note must appear in this person's private draft");
      await page.reload();
      await frame.getByText(marker, { exact: true }).first().waitFor();
    } finally {
      const change = await ownChange();
      if (change) {
        const binding = await request.post("/api/v1/presence/bind", { data: { code }, headers: { origin } });
        assert(binding.ok(), "Could not bind the cleanup request");
        const result = await request.delete(api + "/draft/" + encodeURIComponent(change.note_id), {
          headers: { origin, "x-maxitor-tab": (await binding.json()).binding, "x-maxitor-tab-revision": "0" },
        });
        assert(result.ok(), "Test draft cleanup returned " + result.status());
        assert.equal(await ownChange(), undefined);
      }
    }
    console.log(origin + " — saved in an independent tab, visible after reload, test draft removed");
  }
} finally {
  await browser.close();
}
