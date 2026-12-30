// Check the actual surfaces inside example documents, including a positive check for camera movement.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const { entries } = JSON.parse(readFileSync(new URL("../components/design-system/catalog/panel.json", import.meta.url), "utf8"));

export async function checkDesignCanvas(browser, base) {
  const cases = entries.map(({id}) => [id, "default"]);
  cases.push(["panel.choice-filter", "empty"], ["panel.card", "compare"], ["panel.empty", "loading"],
    ["panel.empty", "error"], ["panel.empty", "denied"], ["panel.empty", "readonly"], ["panel.table", "long"]);
  for (const width of [1360, 375]) {
    const page = await browser.newPage({baseURL: base, viewport: {width, height: width === 375 ? 812 : 840},
      hasTouch: width === 375, isMobile: width === 375});
    const failures = [];
    page.on("pageerror", error => failures.push(error.message));
    try {
      for (const [id, sample] of cases) {
        const name = id + " " + sample + " at " + width;
        const response = await page.goto("/design-system/examples/" + id + "?sample=" + sample);
        assert.equal(response.status(), 200, name);
        const scene = page.locator(".mx-shell-content.canvas .mx-canvas > .mx-canvas-scene");
        await scene.first().waitFor({state: "attached"});
        assert.equal(await page.locator(".mx-canvas").count(), 1, name);
        assert.equal(await scene.locator("[data-shell]").count(), 0, "A shell control moved with " + name);
        const zoom = page.getByRole("button", {name: "Zoom in", exact: true});
        await zoom.waitFor();
        if (id === "tokens.palette" || (id === "panel.choice-filter" && sample === "empty")) {
          const content = scene.locator(id === "tokens.palette" ? ".mx-catalog-token" : ".mx-empty-state").first();
          await content.waitFor();
          const control = await zoom.boundingBox();
          const before = await content.boundingBox();
          await zoom.click();
          await page.waitForFunction(([selector, width]) => document.querySelector(selector)?.getBoundingClientRect().width > width,
            [id === "tokens.palette" ? ".mx-catalog-token" : ".mx-empty-state", before.width]);
          assert.deepEqual(await zoom.boundingBox(), control, "Toolbar moved with " + name);
        }
      }
      assert.deepEqual(failures, []);
    } finally { await page.close(); }
  }
  console.log("OK   Design system canvas across " + cases.length + " examples at both sizes");
}
