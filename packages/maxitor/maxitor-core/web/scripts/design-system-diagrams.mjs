// The production build measures cold loads. The stand reuses only the functional journey.
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { chromium } from "playwright";
import { account, button, post } from "./check-optional-plugins.mjs";
import { standCode } from "./stand-code.mjs";

const desktop = { width: 1360, height: 840 };
const phone = { width: 375, height: 812 };
const example = (id, sample = id) => "/design-system/examples/diagram." + id + "?sample=" + sample;
const wait = locator => locator.first().waitFor({ state: "attached" });
const choose = (page, name) => page.getByRole("radio", { name }).click();

async function open(page, id, sample = id) {
  const response = await page.goto(example(id, sample));
  assert.equal(response.status(), 200, example(id, sample));
  await wait(page.locator("[data-diagram-region]"));
  if (sample !== "viewer-map") {
    await wait(page.locator("[data-shell=filters]"));
    assert.equal(await page.locator(".mx-canvas").count(), 1);
  }
}

async function toggle(page, title, label) {
  const section = page.locator(".mx-filter-title").filter({ hasText: title });
  if (await section.getAttribute("aria-expanded") !== "true") await section.click();
  const row = page.getByRole("checkbox", { name: label, exact: true });
  const checked = await row.getAttribute("aria-checked");
  await row.click();
  await page.getByRole("checkbox", { name: label, exact: true, checked: checked !== "true" }).waitFor();
}

async function map(page) {
  await open(page, "map");
  await wait(page.locator(".ix-interchange-viewport[data-layout-hash]"));
  await page.getByTitle("Paint by Node types").click();
  await toggle(page, "Node types", "Entity");
  assert.equal(await page.getByRole("checkbox", { name: "EntityField", exact: true }).isChecked(), true);
  assert.equal(await page.getByTestId("erd-filter-hidden-mark").count(), 0, "Panel uses ordinary choice rows");
  await toggle(page, "Node types", "Entity");
  await page.getByTitle("Paint by Domains").click();
  for (let i = 0; i < 5 && !await page.locator("[data-map-node][data-room-anchor]").count(); i++) {
    // Each click animates a 1.5× step. A click on the first frame interrupts the
    // previous step before the map reaches its level of individual nodes.
    const previous = Number.parseInt(await page.locator(".mx-bar-value").textContent(), 10);
    await button(page, "Zoom in").click();
    await page.waitForFunction(target =>
      Number.parseInt(document.querySelector(".mx-bar-value")?.textContent, 10) >= target,
    Math.floor(previous * 1.5) - 1);
  }
  const visible = await page.waitForFunction(() => [...document.querySelectorAll("[data-map-node][data-room-anchor]")].find(node => {
    const r = node.getBoundingClientRect();
    return document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2) === node;
  }));
  const hit = visible.asElement();
  await hit.hover();
  await page.getByTestId("element-card").waitFor();
  await hit.click();
  await wait(page.locator("[data-map-node][data-selected]"));
  await button(page, "Fit to window").click();
  await open(page, "map", "compare");
  const count = page.locator("[data-stepper]");
  await count.waitFor();
  const total = await count.innerText();
  await toggle(page, "Changes", "Added");
  await page.waitForFunction(before => {
    const steps = document.querySelector("[data-stepper]");
    return steps && steps.innerText !== before;
  }, total);
  await toggle(page, "Changes", "Added");
  await page.waitForFunction(before => document.querySelector("[data-stepper]")?.innerText === before, total);
  await button(page, "Next change").click();
  await wait(page.locator("[data-testid=diff-card], [data-testid=element-card]"));
}

async function reveal(page) {
  for (const viewport of [desktop, phone]) {
    await page.setViewportSize(viewport);
    await open(page, "hidden-mark", "viewer-map");
    if (viewport === phone) await button(page, "Show filter").click();
    await button(page, "Entity").click();
    const why = button(page, "What hides EntityField");
    await why.press("Enter");
    await page.getByTestId("erd-filter-hidden-card").waitFor();
    assert.equal(await page.getByTestId("erd-filter-reveal").innerText(), "Show Entity");
    await page.getByTestId("erd-filter-reveal").click();
    await why.waitFor({ state: "detached" });
    for (const name of ["Entity", "EntityField"]) assert.equal(await button(page, name).getAttribute("aria-pressed"), "true");
  }
  await page.setViewportSize(desktop);
}

async function erd(page) {
  await open(page, "erd");
  await wait(page.locator("g.node[data-room-anchor]"));
  await wait(page.locator("[data-erd-edge]"));
  await wait(page.locator("[data-erd-field]"));
  await page.locator("g.node[data-room-anchor] text").first().hover();
  await page.getByTestId("card-fields-toggle").click();
  await page.getByTestId("card-field").first().waitFor();
  assert.equal(await page.getByTestId("card-unread").count(), 0);
  await page.mouse.move(2, 2);
  await page.getByRole("checkbox", { name: "1-hop", exact: true }).click();
  await button(page, "Dot — top to bottom").click();
  await page.getByTestId("erd-model-physical").click();
  await page.locator(".mx-filter-title").filter({ hasText: "Resources" }).click();
  await button(page, "Collapse all tables").click();
  await button(page, "Expand all tables").click();
  await page.getByTestId("erd-model-logical").click();
  await page.getByRole("checkbox", { name: "Boundary", exact: true }).waitFor();
}

async function useCases(page) {
  await open(page, "use-cases");
  await wait(page.locator("g.node[data-room-anchor]"));
  await wait(page.locator("g.edge[data-room-anchor]"));
  await button(page, "Collapse all boundaries").click();
  await button(page, "Expand all boundaries").click();
  await page.getByRole("checkbox", { name: "1-hop", exact: true }).click();
  await page.getByRole("checkbox", { name: "Boundary", exact: true }).click();
  for (const name of ["Neato (spring)", "FDP (force)", "Dot — top to bottom", "Dot — left to right"]) {
    await button(page, name).click();
    assert.equal(await button(page, name).getAttribute("aria-pressed"), "true");
  }
  await open(page, "use-cases", "compare");
  await button(page, "Next change").click();
  await page.locator("[data-stepper]").getByText(/1 of /).waitFor();
}

async function lifecycles(page) {
  await open(page, "lifecycles");
  await wait(page.locator("g.node").filter({ hasText: "Sent" }));
  await toggle(page, "Elements", "Initial");
  await toggle(page, "Elements", "Initial");
  await choose(page, "User");
  await wait(page.locator("g.node").filter({ hasText: "Blocked" }));
  await wait(page.locator("g.edge"));
  await button(page, "Dot — top to bottom").click();
  await button(page, "Dot — left to right").click();
  await open(page, "lifecycles", "compare");
  await wait(page.locator("g.edge"));
  assert.equal(await page.locator("[data-stepper]").count(), 0, "Both captured lifecycle definitions are equal");
}

async function events(page) {
  await open(page, "events");
  await page.locator("[data-port=events]:enabled").first().click();
  await wait(page.locator("[data-box^='event:']"));
  await wait(page.locator("[data-link]"));
  await button(page, "Close every port").click();
  await page.locator("[data-box^='event:']").first().waitFor({ state: "detached" });
  await choose(page, "Events");
  await wait(page.locator("[data-box^='event:']"));
  await choose(page, "Actions");
  await wait(page.locator("[data-box^='action:']"));
  await button(page, "Dot — top to bottom").click();
  await page.getByTestId("explorer-mode-domains").click();
  await wait(page.locator("[data-box^='domain:']"));
  await button(page, "Dot — left to right").click();
  for (const name of ["Domains", "Emitted by"]) {
    await open(page, "events");
    const region = await page.locator("[data-diagram-region]").first().elementHandle();
    await page.locator("[data-port=events]:enabled").first().click();
    await page.locator("[data-box^='event:']").first().hover();
    await page.getByTestId("card-links").filter({ hasText: name }).getByTestId("card-link").first().click();
    await region.waitForElementState("hidden");
    if (name === "Domains") await wait(page.locator("[data-box^='event:']"));
    else await wait(page.locator("g.node[data-room-anchor]"));
  }
}

async function mapFallback(base) {
  const browser = await chromium.launch({ args: ["--disable-webgl"] });
  try {
    const page = await browser.newPage({ baseURL: base, viewport: desktop });
    for (const sample of ["map", "viewer-map"]) {
      await page.goto(example("map-fallback", sample));
      await page.getByText("This browser cannot draw the map: WebGL is off.").waitFor();
      await button(page, "Open the ERD").click();
      await wait(page.locator("g.node text").filter({ hasText: "BoundaryCoreEntity" }));
      await wait(page.locator("g.edge"));
    }
    console.log("OK   catalog diagram WebGL fallback");
  } finally {
    await browser.close();
  }
}

async function coldLoads(context, codeFor) {
  const page = await context.newPage();
  const scripts = [];
  const workers = new Set();
  const before = new Set();
  const note = request => before.add(request.url());
  page.on("request", note);
  let created = 0;
  page.on("worker", worker => {
    created++;
    workers.add(worker);
    worker.once("close", () => workers.delete(worker));
  });
  // Read each cold script before Chromium can discard the document on the next navigation.
  await page.route(/\.m?js(?:\?.*)?$/, async route => {
    const response = await route.fetch();
    scripts.push((await response.body()).includes("maxitor-diagram-sample-v1"));
    await route.fulfill({ response });
  });
  async function noDrawing() {
    await page.waitForLoadState("networkidle");
    assert.equal(created, 0, "Unexpected worker on " + page.url());
    assert.equal(scripts.some(Boolean), false, "Unexpected drawing fixture on " + page.url());
  }
  await page.goto("/");
  await page.getByLabel("Email").waitFor();
  await noDrawing();
  const code = "drawing-" + randomUUID().slice(0, 10);
  await account(context, code, codeFor);
  await post(context, "/api/v1/organizations", { name: code, code });
  await page.goto("/w/" + code + "/core/settings/plugins");
  await page.locator(".mx-avatar").waitFor();
  await noDrawing();
  await page.goto("/design-system");
  await page.locator("iframe[title='Live example']").waitFor();
  await noDrawing();

  page.off("request", note);
  const started = page.waitForEvent("worker");
  await page.evaluate(() => { location.hash = "content/diagram.erd"; });
  const frame = page.frameLocator("iframe[title='Live example']");
  await wait(frame.locator("[data-erd-field]"));
  assert(scripts.some(Boolean), "The selected drawing must load its own fixture");
  const worker = await started;
  assert(!before.has(worker.url()), "Layout worker downloaded before a drawing opened");
  assert(workers.has(worker), "The layout worker failed before the drawing was ready");
  const owner = page.frames().find(item => new URL(item.url()).pathname.endsWith("/diagram.erd"));
  assert(owner);
  const closed = worker.waitForEvent("close");
  const detached = page.waitForEvent("framedetached", item => item === owner);
  const realm = await owner.evaluateHandle(() => window);
  await page.evaluate(() => { location.hash = ""; });
  await Promise.all([closed, detached]);
  // A detached document discards its complete event target and timer environment.
  assert(owner.isDetached());
  await assert.rejects(realm.evaluate(w => w.document.URL));
  assert.equal(workers.size, 0);
  await page.close();
}

export async function checkDesignDiagrams(browser, base, codeFor, measure = false) {
  const context = await browser.newContext({ baseURL: base, viewport: desktop, extraHTTPHeaders: { Origin: base } });
  context.setDefaultTimeout(30_000);
  try {
    if (measure) await coldLoads(context, codeFor);
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    page.on("websocket", socket => {
      if (!socket.url().includes("/_next/")) errors.push(socket.url());
    });
    page.on("request", request => {
      const url = new URL(request.url());
      if (url.pathname.startsWith("/api/") || (url.protocol.startsWith("http") && url.origin !== base)) errors.push(url.pathname);
    });
    for (const test of [erd, useCases, lifecycles, events, map, reveal]) {
      await test(page);
      assert.deepEqual(errors, [], test.name);
      console.log("OK   catalog diagram " + test.name);
    }
    await mapFallback(base);
  } finally {
    await context.close();
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const base = process.env.MAXITOR_STAND_URL ?? "http://localhost:3000";
  assert.match(base, /^http:\/\/localhost:\d+$/);
  const outbox = resolve(process.env.MAXITOR_STAND_OUTBOX ?? fileURLToPath(new URL("../../../../../.core-stand/outbox", import.meta.url)));
  const browser = await chromium.launch({ args: ["--enable-unsafe-swiftshader"] });
  try {
    await checkDesignDiagrams(browser, base, standCode.bind(null, outbox), !process.argv.includes("--functional"));
  } finally {
    await browser.close();
  }
}
