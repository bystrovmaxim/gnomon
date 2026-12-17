/** Open the actual standalone page with only its own packaged, single-revision reads. */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { setTimeout as wait } from "node:timers/promises";
import { gunzipSync } from "node:zlib";
import { chromium, type Browser } from "playwright";

const [name, port, output, first, second] = process.argv.slice(2);
const origin = "http://127.0.0.1:" + port;
const base = "/p/diagram_" + name;
const api = base + "/api/demo/";
const { graphs, sha256 } = JSON.parse(readFileSync(name + "/manifest.json", "utf8"));
const fixture = readFileSync(name + "/diagrams.json.gz");
const digest = (bytes: Buffer) => createHash("sha256").update(bytes).digest("hex");
assert.equal(digest(fixture), sha256);
const { points, reads } = JSON.parse(gunzipSync(fixture).toString());

assert.deepEqual(points, { A: first, B: second });

async function observe(browser: Browser, revision: string, graph: string) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, serviceWorkers: "block" });
  const errors: string[] = [];
  let entities = false;
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    const q = url.searchParams;
    if (url.origin === origin && url.pathname.startsWith(base + "/") && !url.pathname.startsWith(api)) {
      return route.continue();
    }
    if (url.origin === origin && url.pathname === api + "history/list_diagram_milestones") {
      return route.fulfill({ json: { milestones: Object.values(points).map(at => ({ at })) } });
    }
    const op = q.get("op") ?? "";
    const value = reads[revision][op]?.[q.get("key") ?? ""];
    if (url.origin === origin && url.pathname === api + "diagram" && q.get("mode") === "one" &&
        q.get("family") === "erd" && q.get("at") === points[revision] && q.get("side") === "b" &&
        !q.has("against") && ["entities", "domains", "kinds", "sidebar"].includes(op) && value !== undefined) {
      if (op === "entities") entities = true;
      return route.fulfill({ json: { revisions: revision, value } });
    }
    errors.push(url.href);
    return route.abort();
  });
  const address = origin + base + "/demo?diagram=domain&at=" + encodeURIComponent(points[revision]);
  try {
    const response = await page.goto(address, { waitUntil: "domcontentloaded" });
    assert.equal(response?.status(), 200);
    const canvas = page.locator(".mx-canvas .erd-svg-viewport");
    const edges = canvas.locator('g.edge[data-erd-edge^="maxitor.core.entities.InvitationCoreEntity|"]')
      .filter({ hasText: "InvitationCoreEntity->maxitor.core.entities.UserCoreEntity" });
    await edges.first().waitFor({ state: "visible", timeout: 15000 });
    await page.evaluate(() => document.fonts.ready);
    const links = await edges.evaluateAll(elements => elements.map(el => ({
      port: el.getAttribute("data-erd-edge")!.split("|").at(-1),
      target: el.getAttribute("data-erd-target"),
      anchor: el.getAttribute("data-room-anchor"),
    })));
    assert(links.every(link => link.anchor) && new Set(links.map(link => link.anchor)).size === 3);
    const release = page.locator("[data-renderer]");
    const png = await canvas.screenshot({ path: output + "-" + revision + ".png", animations: "disabled" });
    assert(entities);
    assert.deepEqual(errors, []);
    return {
      version: await release.getAttribute("data-renderer"),
      digest: await release.getAttribute("data-sha256"),
      graph,
      eventsTable: await canvas.locator('g.node [data-tooltip="EventInstallationCoreEntity"]').count() > 0,
      ports: links.map(link => link.port).sort(),
      targets: links.map(link => link.target),
      png: digest(png),
    };
  } catch (error) {
    console.error(revision, errors, (await page.locator("body").innerText()).slice(0, 400));
    throw error;
  } finally {
    await page.close();
  }
}

const browser = await chromium.launch();
try {
  for (let i = 0; i < 60; i++) {
    if (await fetch(origin + base + "/demo").then(response => response.ok, () => false)) break;
    await wait(200);
  }
  const pages = [await observe(browser, "A", graphs[0]), await observe(browser, "B", graphs[1])];
  console.log(JSON.stringify(pages));
} finally {
  await browser.close();
}
