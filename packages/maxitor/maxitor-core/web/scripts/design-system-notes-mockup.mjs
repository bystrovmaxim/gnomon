// Walk the historical example as a standalone document, including its two nested browsing contexts.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const mockup = new URL("../../../../../specs/084-notes-draft-published/mockup/index.html", import.meta.url);
const scenarios = new URL("../../../../../specs/097-maxitor-design-system/notes-scenarios.json", import.meta.url);

export async function checkNotesMockup(browser, url = mockup.href, evidence) {
  const cases = JSON.parse(readFileSync(scenarios, "utf8"));
  const errors = [];
  const covered = new Set();
  for (const phone of [false, true]) {
    const size = phone ? "phone" : "desktop";
    const viewport = phone ? { width: 375, height: 812 } : { width: 1360, height: 840 };
    const page = await browser.newPage({ viewport, hasTouch: phone });
    page.setDefaultTimeout(2500);
    const frame = page.frameLocator("#dev");
    const panel = frame.frameLocator("#pf");
    let current;
    const record = e => errors.push(current + " " + size + " · " + e.message.split("\n")[0]);
    page.on("pageerror", record);
    const activate = el => phone ? el.tap() : el.click();
    const button = name => panel.getByRole("button", { name, exact: true });
    const check = async (label, action) => {
      current = label;
      try { await action(); } catch (error) { record(error); }
    };
    const open = async id => {
      // Only a new document consumes the link fragment. A hash change alone keeps the old screen.
      await page.goto("about:blank");
      await page.goto(url + "#" + id + (phone ? "-phone" : "") + "-bare");
      await panel.locator(".mx-canvas-scene").waitFor({ state: "attached" });
      assert.equal(await page.evaluate(() => CUR), id);
    };
    const filters = async () => {
      if (phone) await activate(panel.locator(".mx-filters-button"));
      await panel.locator(".mx-filters-body").waitFor({ state: "visible" });
    };
    const done = async () => {
      if (!phone) return;
      await activate(button("Done"));
      assert.ok(await panel.locator(".mx-filters-button").evaluate(el => el === document.activeElement));
    };
    try {
      await open("1.1");
      const ids = await page.evaluate(() => SCREENS.flatMap(([, items]) => items.map(([id]) => id)));
      assert.deepEqual(cases.map(row => row.id), ids, "All named Notes screens need a comparison");
      for (const row of cases.filter(row => row.viewports.includes(size))) {
        await check(row.id, async () => {
          await open(row.id);
          const surface = await panel.locator(".mx-shell").evaluate(shell => ({
            active: [...shell.querySelectorAll(".mx-actions .mx-action")].map(el => el.textContent.trim()),
            filters: [...shell.querySelectorAll("[data-filter]")].map(el => el.dataset.filter),
            comparison: !!shell.querySelector("[data-stepper]"),
            cards: shell.querySelectorAll("[data-note]").length,
            dialogs: document.querySelectorAll(".mx-dialog").length,
            revision: shell.querySelector(".nt-ref")?.textContent,
          }));
          if (evidence) await evidence({ id: row.id, size, surface, page });
          assert.equal(await frame.locator("#pf").getAttribute("title"), row.page);
          assert.deepEqual(surface.filters, row.filters);
          assert.equal(surface.comparison, row.compare ?? false);
          assert.equal(surface.active.length, row.actions, "Page actions");
          if (row.dialog) assert.equal(surface.dialogs, 1);
          if (row.cards !== undefined) assert.equal(surface.cards, row.cards);
          if (row.revision) assert.equal(surface.revision, row.revision);
          if (row.sides) {
            const halves = frame.locator(".mx-half");
            assert.equal(await halves.count(), 2);
            for (const [index, expected] of row.sides.entries()) {
              const half = halves.nth(index);
              const content = half.frameLocator("iframe");
              assert.equal(await content.locator(".nt-card").count(), expected.cards);
              assert.equal(await content.locator(".nt-ref").first().textContent(), expected.revision);
              assert.equal(await content.locator(".mx-stepper-middle b").textContent(), expected.steps);
            }
            if (phone) {
              for (const side of ["a", "b"]) {
                await activate(frame.locator(".phone-shown [role=radio]." + side));
                assert.equal(await frame.locator(".phone-shown iframe").getAttribute("id"), side === "a" ? "pf-a" : "pf");
              }
            }
          }
          if (row.picker) assert.ok(await frame.locator(".mx-scale").isVisible());
          if (row.list) assert.ok(await panel.locator(".mx-stepper-list").isVisible());
          if (row.selection) assert.ok(await panel.locator("[data-note].fresh").first().isVisible());
          if (row.id === "5.5") assert.ok(await panel.locator(".mx-filters-body").isVisible());
          if (row.id === "5.6") assert.ok(await frame.locator(".mx-tree.drawer").isVisible());
          if (["3.3", "3.4", "5.3"].includes(row.id)) assert.equal(await panel.locator(".nt-conflict").count(), 3);
          covered.add(row.id + "/" + size);
        });
      }
      for (const [id, selector, name] of [
        ["1.4", ".mx-dialog textarea", "new note"],
        ["1.5", ".nt-edit textarea", "edit"],
        ["3.1", ".mx-dialog input", "publication title"],
      ]) {
        await check(id + " " + name, async () => {
          await open(id);
          const input = panel.locator(selector).first();
          const text = "Review · " + name + " <sample> & markup";
          await input.fill(text);
          await input.press("Tab");
          await page.evaluate(() => render());
          assert.equal(await input.inputValue(), text, "Redraw lost input");
        });
      }
      await check("1.3 absent New", async () => {
        await open("1.3");
        await filters();
        const section = panel.locator('[data-filter="state"]');
        const absent = section.locator(".absent", { hasText: "New" });
        assert.match(decodeURIComponent(await absent.locator("img").getAttribute("src")), /data-sign="\+"/);
        for (const name of ["Deleted", "Changed"]) await activate(section.getByRole("checkbox", { name }));
        assert.equal(await panel.locator("[data-note]").count(), 0);
        assert.match(await panel.locator(".mx-empty-state").innerText(), /Nothing to show/);
        for (const name of ["Changed", "Deleted"]) await activate(section.getByRole("checkbox", { name }));
        assert.equal(await panel.locator("[data-note]").count(), 4);
        await done();
      });
      await check("2.1 filters", async () => {
        await open("2.1");
        await filters();
        for (const key of ["written", "changed"]) {
          const section = panel.locator('[data-filter="' + key + '"]');
          await activate(section.locator(".mx-filter-title"));
          assert.ok(await section.locator('[data-bound="from"]').isVisible());
        }
        await done();
      });
      const describe = async () => {
        await panel.getByLabel("Title", { exact: true }).fill("Refund approvals");
        await panel.getByLabel("Comment", { exact: true }).fill("Review refunds and approvals.");
      };
      await check("3.1 direct", async () => {
        await open("3.1");
        await describe();
        await activate(button("Publish v7"));
        assert.equal(await panel.locator(".nt-ref").textContent(), "v7");
      });
      await check("3.3 resolve", async () => {
        await open("3.3");
        await describe();
        for (const [i, choice] of [0, 0, 1].entries()) {
          await activate(panel.locator(".nt-conflict").nth(i).locator(".nt-choice button").nth(choice));
        }
        assert.deepEqual(await page.evaluate(() => S.choice), { p2: "over", p4: "over", p5: "give" });
        await activate(button("Publish v8"));
        assert.equal(await panel.locator(".nt-ref").textContent(), "v8");
      });
      for (const id of ["4.6", "4.12"]) await check(id + " stepper", async () => {
        await open(id);
        const change = panel.locator(".mx-stepper-row").nth(1);
        await activate(change);
        assert.equal(await page.evaluate(() => S.stepIdx), 1);
        assert.ok(await panel.locator("[data-note].fresh").first().isVisible());
        const toggle = panel.locator(".mx-stepper-middle");
        await activate(toggle);
        await page.keyboard.press("Escape");
        assert.ok(await toggle.evaluate(el => el === document.activeElement && !document.querySelector(".mx-stepper-list")));
      });
      await check("1.8 empty", async () => {
        await open("1.8");
        await activate(button("Publish"));
        assert.match(await panel.locator(".mx-dialog").innerText(), /0 changes/i);
        assert.ok(await button("Publish v7").isDisabled());
        await describe();
        await activate(button("Publish v7"));
        assert.match(await panel.getByRole("alert").innerText(), /nothing to publish/i);
      });
      if (phone) await check("5.6 drawer", async () => {
        await open("5.6");
        await activate(frame.locator(".mx-tree.drawer").getByText("Published", { exact: true }));
        assert.equal(await frame.locator("#pf").getAttribute("title"), "Published");
        assert.equal(await frame.locator(".mx-tree.drawer").count(), 0);
      });
    } finally {
      await page.close();
    }
  }
  assert.deepEqual(errors, [], "Notes preview failures\n" + errors.join("\n"));
  assert.equal(covered.size, cases.reduce((n, row) => n + row.viewports.length, 0));
  console.log("OK   Notes mockup · " + covered.size + " screen and viewport pairs, edits, filters, publications and keyboard");
}
