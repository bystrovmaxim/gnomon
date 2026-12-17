/** Record the current viewer through its public URL and visible drawing. */
import { strict as assert } from "node:assert";
import { createHash } from "node:crypto";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";
import type { Browser, Page, Request } from "playwright";

const domain = "maxitor.core.domains.OrganizationDomain";
const host = "maxitor.core.entities.InvitationCoreEntity";
const event = "event:maxitor.core.events.InvitationAcceptedEvent";
export const layouts = ["gv-dot-lr", "gv-dot-tb", "gv-neato", "gv-fdp", "gv-circo"];
export const screens = [{ width: 1600, height: 900 }, { width: 375, height: 812 }];
export const settings = { locale: "en-US", timezoneId: "UTC", deviceScaleFactor: 1, colorScheme: "light" as const };
export type Input = { front: string; history: string; a: string; b: string; out: string; data: string; verifyWorker?: boolean };
const queries: Record<string, Record<string, string>> = {
  map: { view: "full-graph" },
  domain: { view: "domain-erd", domain },
  roles: { view: "use-case", domain },
  system: { view: "use-case-all" },
  status: { view: "lifecycle-fsm", node: host + ":lifecycle:status", host },
  events: { view: "events", domain },
  catalog: { view: "events-all" },
  byEvent: { view: "events-all", start: "events" },
  actions: { view: "events-all", start: "actions" },
};
for (const layout of layouts) {
  queries["logical-" + layout] = { view: "domain-erd", layout };
  queries["physical-" + layout] = { view: "domain-erd", model: "physical", physical_layout: layout };
}
export const cases = Object.keys(queries).flatMap(name => ["a", "b", "diff", "split"].map(mode => ({ name, mode })));

function record(file: string, data: unknown) {
  writeFileSync(file + ".json.gz", gzipSync(JSON.stringify(data), { level: 3 }));
}

/** Persist public graph reads by digest. Only the history address and public revision IDs identify the session. */
function recordReads(page: Page, out: string) {
  let organization: [number, number] | undefined;
  const reads = new Map<Request, { path: string; method: string; status?: number; body?: string }>();
  const pending: Promise<void>[] = [];
  page.on("request", request => {
    const url = new URL(request.url());
    if (!url.pathname.startsWith("/api/")) return;
    for (const key of [...url.searchParams.keys()]) {
      if (/token|session|key|auth|secret/i.test(key)) url.searchParams.delete(key);
    }
    reads.set(request, { path: url.pathname + url.search.replaceAll(/127\.0\.0\.1%3A\d+/gi, "loopback"), method: request.method() });
  });
  page.on("response", response => {
    const read = reads.get(response.request());
    if (!read) return;
    read.status = response.status();
    if (!read.path.startsWith("/api/v1/") || !response.ok()) return;
    pending.push(response.body().then(body => {
      if (read.path.startsWith("/api/v1/map/overview")) {
        const area = JSON.parse(body.toString()).areas?.find((a: { id: string }) => a.id === domain);
        if (area) organization = [area.x, area.y];
      }
      const digest = createHash("sha256").update(body).digest("hex");
      read.body = digest;
      const file = join(out, "reads", digest + ".gz");
      writeFileSync(file, gzipSync(body, { level: 2 }));
    }, () => { read.body = "cancelled"; }));
  });
  return async () => {
    await Promise.all(pending);
    return { sequence: [...reads.values()], organization };
  };
}

const readySelector = '[data-layout-hash]:not([data-layout-hash=""])';
async function closeSidebar(page: Page) {
  const sidebar = page.getByRole("button", { name: "Collapse sidebar", exact: true }).first();
  if (page.viewportSize()!.width < 500 && await sidebar.isVisible()) {
    await sidebar.click();
    await page.waitForTimeout(300);
  }
}

async function ready(page: Page, panes = 1) {
  await page.waitForFunction(([selector, count]) =>
    [...document.querySelectorAll(selector)].filter(e => e.getBoundingClientRect().width > 0).length >= count,
    [readySelector, panes] as const, { timeout: 30000 });
  await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  });
  await page.waitForTimeout(300);
}

/** Preserve SVG coordinates, titles, port IDs, copies and labels as well as rendered controls and cards. */
function visibleState() {
  const all = (selector: string, root: ParentNode = document) => [...root.querySelectorAll<HTMLElement>(selector)];
  const rect = (e: Element) => {
    const { x, y, width, height } = e.getBoundingClientRect();
    return [x, y, width, height];
  };
  const text = (e: Element) => e.textContent?.trim().replace(/\s+/g, " ");
  const panes = all("[data-layout-hash]").map(pane => ({
    hash: pane.dataset.layoutHash, input: pane.dataset.layoutInput, bounds: rect(pane),
    objects: all("g.node,g.edge,g.cluster,[data-box],[data-link],[data-port],canvas", pane).map(e => ({
      kind: e.getAttribute("class"), id: e.id, key: e.querySelector("title")?.textContent ?? e.dataset.box ?? e.dataset.link ?? e.dataset.port,
      bounds: rect(e), label: text(e), svg: e.matches("g") ? e.outerHTML : undefined,
      icon: e.querySelector("img")?.getAttribute("src"), path: e.getAttribute("d"),
    })),
  }));
  return {
    link: location.search, panes,
    tools: all("button,[role=radio],label").map(e => [e.ariaLabel, text(e), e.getAttribute("aria-checked"), e.hasAttribute("disabled")]),
    signs: all('[data-testid="diff-counts"],[data-testid="change-stepper"],[data-testid="erd-filter-panel"],[data-testid="status-icon"]').map(e => e.outerHTML),
    details: all('[data-testid="element-card"],[data-testid="diff-body"],[role=dialog]').map(e => ({ text: text(e), bounds: rect(e) })),
  };
}

/** Walk the actual virtual list, including its group rows, in presentation order. */
async function stepOrder(page: Page) {
  const button = page.locator('[aria-label^="Changes:"]').first();
  if (!await button.isVisible() || !await button.isEnabled()) return [];
  await button.evaluate((el: HTMLElement) => el.click());
  const rows = await page.getByTestId("change-list").evaluate(async list => {
    const entries = new Map<number, string[]>();
    for (let y = 0; y < list.scrollHeight; y += Math.max(1, list.clientHeight)) {
      list.scrollTop = y;
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      for (const row of list.querySelectorAll<HTMLElement>(":scope > div > *")) {
        entries.set(row.offsetTop, [...row.children].map(e => e.textContent ?? ""));
      }
      if (list.scrollTop + list.clientHeight >= list.scrollHeight - 1) break;
    }
    return [...entries].sort(([a], [b]) => a - b);
  }, undefined, { timeout: 4000 });
  await page.keyboard.press("Escape");
  if (await page.getByTestId("change-list").isVisible()) await button.evaluate((el: HTMLElement) => el.click());
  return rows;
}

type Shot = (name: string) => Promise<ReturnType<typeof visibleState>>;
async function connections(page: Page, shot: Shot) {
  const table = page.locator("g.node").filter({ has: page.locator("title").filter({ hasText: host }) }).first();
  await table.dispatchEvent("mouseenter");
  await shot("invitation");
  await table.dispatchEvent("mouseleave");
  const ids = new Set<string>();
  for (const key of ["invited_by", "accepted_user", "decided_by"]) {
    const edge = page.locator("g.edge").filter({ hasText: key }).filter({ hasText: host + "->maxitor.core.entities.UserCoreEntity" });
    assert.equal(await edge.count(), 1, key);
    ids.add((await edge.getAttribute("id"))!);
    await edge.dispatchEvent("mouseenter");
    for (const type of ["pointerdown", "pointerup"]) {
      await edge.locator(".erd-hit").first().dispatchEvent(type, { pointerType: "touch", bubbles: true });
    }
    await page.waitForTimeout(320);
    const shown = await shot(key);
    assert(shown.details.some(card => card.text?.includes(key)), key);
    assert(shown.panes[0].objects.some(o => o.label?.includes(key) && o.kind?.includes("is-hovered")), key);
    await edge.dispatchEvent("mouseleave");
    await page.keyboard.press("Escape");
  }
  assert.equal(ids.size, 3);
  for (const label of ["Collapse all boundaries", "Expand all boundaries"]) {
    const before = await page.locator(readySelector).first().getAttribute("data-layout-hash");
    await page.locator('[aria-label="' + label + '"]').first().evaluate((el: HTMLElement) => el.click());
    await page.waitForFunction(old => [...document.querySelectorAll("[data-layout-hash]")].some(
      el => el.getAttribute("data-layout-hash") !== old), before);
    await shot(label.split(" ")[0]);
  }
}

async function exercise(page: Page, name: string, mode: string, shot: Shot, organization?: number[]) {
  if ((name === "actions" || name === "byEvent") && mode === "b") {
    const action = "action:maxitor.core.actions.invitation_choice.AcceptInvitationAction";
    const key = name === "actions" ? action : event;
    const port = name === "actions" ? "events" : "actions";
    const button = page.locator('[data-box="' + key + '"] [data-port="' + port + '"]');
    await button.evaluate((el: HTMLElement) => el.click());
    await page.locator('[data-link*="AcceptInvitationAction"][data-link*="InvitationAcceptedEvent"]').first().waitFor({state: "attached"});
    await shot("expanded");
    await button.evaluate((el: HTMLElement) => el.click());
    await shot("closed");
  }
  if (name === "events") {
    const box = page.locator('[data-box="' + event + '"]').first();
    if (mode === "diff") {
      const icon = decodeURIComponent(await box.locator("img").first().getAttribute("src") ?? "");
      assert.match(icon, /#d97706/i, "changed invitation event");
    }
    if (mode === "b") {
      await box.locator("[data-port]:enabled").first().evaluate((el: HTMLElement) => el.click());
      await page.waitForFunction(() => !!document.querySelector('[data-box*="AcceptInvitationAction"]'));
      await shot("expanded");
      await box.locator("[data-node]").first().evaluate((el: HTMLElement) => el.click());
      await shot("detail");
    }
  }
  if (mode === "b" && ["roles", "system", "status"].includes(name)) {
    const item = name === "status" ? "sent->accepted" : "AcceptInvitationAction";
    const selector = name === "status" ? "g.edge" : "g.node";
    const element = page.locator(selector).filter({ hasText: item }).first();
    await element.dispatchEvent("mouseenter");
    await shot("focus");
    await element.dispatchEvent("mouseleave");
    await page.locator('[aria-label="Dot — top to bottom"]').first().evaluate((el: HTMLElement) => el.click());
    await shot("vertical");
  }
  if (name === "logical-gv-dot-lr" && mode === "b") await connections(page, shot);
  if (name === "map" && mode === "b") {
    const url = new URL(page.url());
    assert(organization);
    url.searchParams.set("at", organization.join(","));
    url.searchParams.set("zoom", "32");
    await page.goto(url.toString());
    await shot("organization");
    for (let i = 0; i < 5; i++) {
      await page.getByLabel("Zoom in", { exact: true }).first().click();
      await page.waitForTimeout(240);
    }
    await shot("near");
    await page.waitForFunction(() => performance.getEntriesByType("resource").some(r => r.name.includes("/map/area")));
    const panel = page.getByTestId("erd-filter-panel");
    if (!await panel.isVisible()) await page.getByLabel("Show filter", { exact: true }).first().click();
    await panel.getByRole("button", {name: "Node types", exact: true}).first().click();
    await panel.getByRole("button", {name: "Entity", exact: true}).first().click();
    await shot("filtered");
  }
  if (mode === "diff") {
    const next = page.getByLabel("Next change", {exact: true}).first();
    if (await next.isVisible() && await next.isEnabled()) {
      await next.evaluate((el: HTMLElement) => el.click());
      await page.waitForTimeout(400);
      await shot("next");
    }
  }
}

export async function journey(browser: Browser, input: Input, engine: string, viewport: typeof screens[number], name: string, mode: string) {
  const folder = join(input.out, engine, String(viewport.width), name, mode);
  mkdirSync(folder, { recursive: true });
  mkdirSync(join(input.out, "reads"), { recursive: true });
  const page = await browser.newPage({ ...settings, viewport });
  page.setDefaultTimeout(6500);
  const workers = new Set<string>();
  if (input.verifyWorker) page.on("worker", worker => workers.add(worker.url()));
  const reads = recordReads(page, input.out);
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  const split = mode === "split";
  const panes = split && viewport.width > 500 ? 2 : 1;
  const shot: Shot = async label => {
    await ready(page, panes);
    await closeSidebar(page);
    const state = await page.evaluate(visibleState);
    record(join(folder, label), state);
    await page.screenshot({ path: join(folder, label + ".png"), animations: "disabled" });
    return state;
  };
  try {
    const params = new URLSearchParams({ history: input.history, b: (mode === "a" ? input.a : input.b).slice(0, 12), ...queries[name] });
    if (mode === "diff" || split) {
      params.set("mode", mode);
      params.set("a", input.a.slice(0, 12));
      const layout = name.startsWith("physical") ? "physical_layout" : "layout";
      if (split && params.has(layout)) {
        for (const side of ["_a", "_b"]) params.set(layout + side, params.get(layout)!);
      }
    }
    await page.goto(input.front + "/?" + params, { timeout: 30000 });
    const first = await shot("original");
    assert.equal(first.panes.length, panes);
    if (input.verifyWorker && (name === "domain" || /^(logical|physical)-/.test(name))) {
      assert([...workers].some(url => /\/erdLayout\.worker-[^/]+\.js$/.test(url)), "ERD did not start the packaged layout worker");
    }
    if (name === "roles" || name === "system") {
      assert(first.panes.every(p => p.objects.some(o => /AccountRole->.*AcceptInvitationAction/.test(o.key ?? ""))));
    }
    if (name === "status") assert(first.panes.every(p => p.objects.some(o => o.key === "sent->accepted")));
    if (name === "roles" || name === "system") for (const label of ["AccountRole", "AcceptInvitationAction"]) {
      assert(first.panes.every(p => p.objects.some(o => o.label?.includes(label))));
    }
    const order = await stepOrder(page);
    if (mode === "diff" && name === "logical-gv-dot-lr") {
      const filter = page.getByLabel("Show filter", { exact: true }).first();
      if (await filter.isVisible()) await filter.click();
      await page.locator('[aria-label="Added"]').first().evaluate((el: HTMLElement) => el.click());
      await shot("filtered");
      const filtered = await stepOrder(page);
      assert(filtered.length && filtered.length < order.length);
      record(join(folder, "filtered-order"), filtered);
    }
    if (split && panes === 1) {
      const side = page.getByRole("radiogroup", { name: "Version shown" }).getByRole("radio", {name: "A", exact: true});
      await side.evaluate((el: HTMLElement) => el.click());
      await page.waitForFunction(() => document.querySelector('[aria-label="Version shown"] [aria-checked="true"]')?.textContent === "A");
      await shot("older");
    }
    record(join(folder, "order"), order);
    await exercise(page, name, mode, shot, (await reads()).organization);
    if (mode === "b") {
      const saved = new URL(page.url()).search;
      await page.reload();
      const reloaded = await shot("restored");
      record(join(folder, "restore"), { saved, restored: reloaded.link });
    }
    assert.deepEqual(errors, []);
    return { name, mode, engine, width: viewport.width, steps: order.length, hashes: first.panes.map(p => p.hash) };
  } finally {
    record(join(folder, "trace"), { reads: await reads(), errors });
    await page.close();
  }
}
