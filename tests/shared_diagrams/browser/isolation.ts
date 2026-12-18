/** Two overlapping graph IDs in one real panel. No second shell, second history or private UI. */
import assert from "node:assert/strict";
import { setTimeout as wait } from "node:timers/promises";
import { account, code, frame, install, start, url } from "./demo.ts";

export async function isolation(cycles: number) {
  assert(Number.isInteger(cycles) && cycles > 0);
  const browser = await start();
  try {
    const page = await account(browser, "Anna");
    await install(page,"both");
    const errors: string[] = [];
    page.on("pageerror",error => errors.push(error.message));
    await page.addInitScript(() => {
      const live = new Set<Worker>();
      const watchers = new Set<ResizeObserver>();
      window.Worker = class extends Worker {
        constructor(...args: ConstructorParameters<typeof Worker>) { super(...args); live.add(this); }
        terminate() { live.delete(this); super.terminate(); }
      };
      window.ResizeObserver = class extends ResizeObserver {
        observe(...args: Parameters<ResizeObserver["observe"]>) { watchers.add(this); super.observe(...args); }
        disconnect() { watchers.delete(this); super.disconnect(); }
      };
      Object.defineProperty(window,"drawingCounts",{get:() => [live.size,watchers.size]});
    });
    const pane = frame(page);
    const active = pane.locator('.mx-canvas[data-active-projection="true"]');
    const path = url + "/w/" + code("both") + "/diagram_a";
    await page.goto(path);
    const counts = () => pane.locator("body").evaluate(() => Reflect.get(window,"drawingCounts") as number[]);
    const show = async (diagram: string, two: boolean) => {
      await page.locator("iframe.mx-panel-frame").first().evaluate((el, query) => {
        (el as HTMLIFrameElement).contentWindow!.postMessage({type:"panel.location",path:"/",query,
          at:null,against:null,side:null,milestone:null},location.origin);
      },two ? {diagram,regions:"two"} : {diagram});
    };
    await active.locator("g.node[data-room-anchor]").first().waitFor();
    await wait(150);
    const baseline = await counts();
    // Hold an actual read until after its entire region has been replaced.
    let resume!: () => void;
    let started!: () => void;
    const gated = new Promise<void>(resolve => { resume = resolve; });
    const captured = new Promise<void>(resolve => { started = resolve; });
    await page.route("**/p/diagram_a/api/**/diagram?op=events**", async route => {
      const result = await route.fetch();
      assert.equal(result.status(), 200);
      started();
      await gated;
      await route.fulfill({response:result}).catch(() => {}); // The old fetch may already be aborted.
    }, {times:1});
    await show("events", false);
    await Promise.race([captured, wait(8000).then(() => assert.fail("No events read to delay"))]);
    await show("status", false);
    await active.locator("g.node[data-room-anchor]").first().waitFor();
    resume();
    await wait(180);
    assert.equal(await pane.locator("[data-box]").count(), 0);
    const main = pane.locator('section[aria-label="main"]');
    const second = pane.locator('section[aria-label="second"]');
    const zoom = (region: typeof main) => region.locator(".mx-canvas").getAttribute("data-zoom");
    for (let i=0;i<cycles;i++) {
      const family = i % 5 === 4 ? "domain" : "status";
      await show(family,true);
      const first = main.locator("g.node[data-room-anchor]").first();
      const other = second.locator("g.node[data-room-anchor]").first();
      await first.waitFor(); await other.waitFor();
      assert.notEqual(await first.getAttribute("data-room-anchor"),await other.getAttribute("data-room-anchor"));
      assert.equal(await pane.locator(".mx-shell").count(),1);
      assert.equal(await pane.locator('[data-shell="bar"]').count(),1);
      assert.equal(await active.count(),1);
      if (family === "domain") {
        const clips = await pane.locator("clipPath[id]").evaluateAll(nodes => nodes.map(el => el.id));
        assert(clips.length > 1);
        assert.equal(new Set(clips).size, clips.length);
      }
      const initial = await zoom(main);
      const canvas = second.locator(".mx-canvas");
      await canvas.focus();
      await second.locator('[data-active-projection="true"]').waitFor();
      const previous = await zoom(second);
      await canvas.press("-");
      for (let tick=0;tick<20 && await zoom(second) === previous;tick++) await wait(40);
      assert.notEqual(await zoom(second),previous);
      assert.equal(await zoom(main),initial);
      if (i === 0) {
        const editable = await canvas.evaluateHandle(el => {
          const input = document.createElement("input");
          el.appendChild(input);
          return input;
        });
        const before = await zoom(second);
        await editable.asElement()!.press("-");
        assert.equal(await zoom(second),before);
        await editable.evaluate(el => el.remove());
        await main.evaluate(el => {el.style.display = "none";});
        await first.waitFor({state:"detached"});
        await main.evaluate(el => {el.style.display = "";});
        await first.waitFor();
        assert.equal(await zoom(second),before);
      }
      await show("status",false);
      await second.waitFor({state:"detached"});
      await active.locator("g.node[data-room-anchor]").first().waitFor();
      for (let tick=0;tick<30 && String(await counts()) !== String(baseline);tick++) await wait(40);
      assert.deepEqual(await counts(),baseline,"Unreleased drawing resources after cycle " + (i+1));
    }
    assert.deepEqual(errors,[]);
    console.log("Passed",cycles,"cycles. Active workers and observers",baseline);
  } finally { await browser.close(); }
}
