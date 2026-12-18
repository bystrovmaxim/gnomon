/** The same gestures run in a single viewer and through a real Maxitor room. */
import { strict as assert } from "node:assert";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Browser, Page } from "playwright";
import { playwrightTab } from "../../../packages/maxitor/maxitor-web/client/scripts/browserTab.ts";
import { followEveryDiagram, followFits } from "../../../packages/maxitor/maxitor-web/client/scripts/check-layout-determinism.ts";
import { filterClick, panMap, zoomMap } from "../../../packages/maxitor/maxitor-web/client/scripts/measure-map.ts";
import { hoverTable, panErd, zoomErd } from "../../../packages/maxitor/maxitor-web/client/scripts/measure-erd.ts";
import { observeOpening, opened, observe, intervals, type Action } from "./frames.ts";
import { layouts, settings, screens, type Input } from "./reference.ts";

const options = { ...settings, viewport: screens[0] };
const domain = "maxitor.core.domains.OrganizationDomain";
const host = "maxitor.core.entities.InvitationCoreEntity";
const targets: { label: string; query: Record<string, string> }[] = [
  { label: "map", query: { view: "full-graph" } },
  { label: "erd", query: { view: "domain-erd" } },
  { label: "domain", query: { view: "domain-erd", domain } },
  { label: "roles", query: { view: "use-case", domain } },
  { label: "status", query: { view: "lifecycle-fsm", node: host + ":lifecycle:status", host } },
  { label: "events", query: { view: "events", domain } },
];

export const conditions = ["map", ...layouts, "no-frames", "follow", "follow-1000"];

type Numbers = Record<string, number>;
type Sample = { values: Numbers; raw: Record<string, unknown> };
const longest = (tasks: number[][]) => Math.max(0, ...tasks.map(([, duration]) => duration));

async function gestures(leader: Page, viewer: Page, sample: Sample, map: boolean, frames: boolean | null) {
  const stage = await leader.locator("[data-layout-hash]").first().boundingBox();
  assert(stage);
  await leader.mouse.move(stage.x + stage.width * 0.6, stage.y + stage.height * 0.5);
  await leader.waitForTimeout(500);
  const act = async (key: Action, perform: () => Promise<void>) => {
    const result = await observe(leader, viewer, key, perform);
    sample.raw[key] = result;
    sample.values[key + ".shown"] = result.delay;
    if (result.settle !== undefined) sample.values[key + ".settled"] = result.settle;
    if (result.worst !== undefined) sample.values[key + ".frame"] = result.worst;
    if (map && viewer === leader && result.worst !== undefined) {
      const times = intervals(result.raw.frames.filter(t => t >= result.start.input && t <= result.raw.motion.at(-1)!));
      sample.values[key + ".mean"] = times.reduce((a, b) => a + b, 0) / times.length;
    }
    await leader.waitForTimeout(800);
  };
  await act("zoom", () => (map ? zoomMap : zoomErd)(leader));
  await act("pan", () => (map ? panMap : panErd)(leader));
  if (frames === null) return;
  const button = (label: string) => leader.locator('[aria-label="' + label + '"]').first().evaluate((el: HTMLElement) => el.click());
  await act("paint", () => button("Paint by Kinds"));
  if (frames && leader !== viewer) {
    // Exercise one named boundary, including its folded representation, in a real room.
    const id = "dc:s0." + domain;
    const toggle = (unfold: boolean) => leader.evaluate(({id, unfold}) => {
      const el = unfold ? [...document.querySelectorAll("g.node")].find(n => n.querySelector("title")?.textContent === id)
        : document.getElementById(id)?.querySelector("path.erd-hit");
      if (!el) throw new Error("Missing boundary " + id);
      el.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
      el.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    }, {id, unfold});
    await act("fold", () => toggle(false));
    for (const tab of [leader, viewer]) {
      await tab.waitForFunction(id => [...document.querySelectorAll("g.node > title")].some(t => t.textContent === id), id);
    }
    await act("unfold", () => toggle(true));
    await viewer.locator('g.cluster[id="' + id + '"]').waitFor({state: "attached"});
  } else if (frames) {
    await act("fold", () => button("Collapse all boundaries"));
    await act("unfold", () => button("Expand all boundaries"));
  }
  const panel = leader.getByTestId("erd-filter-panel");
  const label = "Enumeration";
  await panel.getByRole("button", { name: label, exact: true }).waitFor();
  await leader.waitForTimeout(350);
  sample.raw.filterLabel = label;
  await act("filter", () => button(label));
}

async function filters(page: Page, sample: Sample, distance: string, names: string[]) {
  await page.getByTestId("erd-filter-panel").getByRole("button", { name: "Node types", exact: true }).first().click();
  await page.waitForTimeout(300);
  for (const [i, name] of names.entries()) {
    const button = page.getByTestId("erd-filter-panel").getByRole("button", { name, exact: true }).first();
    assert(await button.isEnabled());
    sample.values[[distance, name, i % 2 ? "on" : "off"].join(".")] = await filterClick(page, name);
    await page.waitForTimeout(600);
  }
}

async function single(browser: Browser, input: Input, condition: string) {
  const page = await browser.newPage(options);
  const map = condition === "map";
  const source = input.data + "/" + (map ? "a" : "tables-1000") + ".json";
  const query: Record<string, string> = map ? { source, view: "full-graph" } : {
    source, view: "domain-erd", layout: layouts.includes(condition) ? condition : layouts[0],
    boundary: condition === "no-frames" ? "0" : "1",
  };
  const address = input.front + "/?" + new URLSearchParams(query);
  const sample: Sample = { raw: {}, values: {} };
  const { raw, values } = sample;
  try {
    await observeOpening(page);
    const first = await opened(page, address);
    raw.initial = first;
    const cached = await opened(page, address);
    raw.cached = cached;
    values.picture = cached.first;
    values.openPause = longest(cached.pauses);
    if (map) {
      values.prepare = first.first;
      values.coldPause = longest(first.pauses);
      const overview = cached.reads.filter(r => r.path.endsWith("/map/overview"));
      assert.equal(overview.length, 1, "cached map must not run layout again");
      assert(overview[0].bytes);
      values.overviewBytes = overview[0].bytes;
      await gestures(page, page, sample, true, null);
      const reads = await page.evaluate(() => (performance.getEntriesByType("resource") as PerformanceResourceTiming[])
        .filter(r => r.name.includes("/api/v1/map/area")).map(r => {
          const params = new URL(r.name).searchParams;
          return { area: params.get("id") ?? params.get("area"), level: params.get("level"), start: r.startTime, end: r.responseEnd, duration: r.duration };
        }));
      assert(reads.length, "No progressive area reads");
      raw.details = reads;
      values.detail = Math.max(...reads.map(r => r.duration));
      await filters(page, sample, "near", ["Entity", "Entity", "Action", "Action"]);
      raw.return = await opened(page, address);
      await filters(page, sample, "far", ["Entity", "Entity"]);
    } else {
      for (const result of [first, cached]) {
        assert.equal(result.tables, 1020, "incomplete drawing");
        assert.equal(result.frames > 0, condition !== "no-frames", "boundary");
      }
      values.hover = await hoverTable(page);
      await gestures(page, page, sample, false, condition !== "no-frames");
      const pauses = await page.evaluate(() => window.sample.longTasks);
      raw.pauses = pauses;
      values.interactionPause = longest(pauses);
    }
    return sample;
  } finally {
    await page.close();
  }
}

async function follow(browser: Browser, input: Input, stress: boolean) {
  const leader = await browser.newPage(options);
  const follower = await browser.newPage(options);
  const source = input.data + (stress ? "/tables-1000.json" : "/viewer.json");
  const tab = (page: Page) => async () => playwrightTab("chromium", page, () => page.close());
  const pages = stress ? [targets[1]] : targets;
  const combined: Sample = { values: {}, raw: {} };
  const final = await followEveryDiagram(tab(leader), tab(follower), input.front, source, pages, async ({label}) => {
    console.log("Follow", label);
    // A small lifecycle can open at maximum zoom. Give the gesture room to move.
    if (label === "status" || label === "events") {
      for (let step = 0; step < 6; step++) {
        await leader.getByLabel("Zoom out", { exact: true }).first().click();
        await leader.waitForTimeout(240);
      }
      await leader.waitForTimeout(1500);
    }
    if (stress) {
      combined.raw.tables = await Promise.all([leader, follower].map(tab =>
        tab.locator('g.graph g[id^="a_hd"]').count()));
      assert.deepEqual(combined.raw.tables, [1020, 1020], "Incomplete ERD in Follow");
    }
    const sample: Sample = { values: {}, raw: {} };
    await gestures(leader, follower, sample, label === "map", stress ? true : null);
    for (const [key, value] of Object.entries(sample.values)) combined.values[label + "." + key] = value;
    combined.raw[label] = sample.raw;
    await leader.getByLabel("Fit to window", { exact: true }).first().click();
    await leader.waitForTimeout(1500);
  });
  combined.raw.final = final.map(result => ({ ...result, fits: followFits(result) }));
  return combined;
}

export async function measure(browser: Browser, input: Input, condition: string) {
  assert(conditions.includes(condition));
  const result = condition.startsWith("follow") ? await follow(browser, input, condition === "follow-1000")
    : await single(browser, input, condition);
  for (const value of Object.values(result.values)) assert(Number.isFinite(value) && value >= 0);
  writeFileSync(join(input.out, condition + ".json"), JSON.stringify(result));
}
