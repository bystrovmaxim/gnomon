// Compare the same production controls in different documents on the disposable events stand.
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { account, post } from "./check-optional-plugins.mjs";
import { expectStatusDisks } from "./check-status-disks.mjs";

const desktop = { width: 1360, height: 840 };
const phone = { width: 375, height: 812 };
const longName = "Mina Park de la Cruz Richardson";
const fields = [".auth .inp", ".auth input", ".auth .btn"];
const searchControls = [".mx-filter-row.field", ".mx-filter-input", ".mx-filters-sheet-head button"];
const calendarControls = [".mx-cal", ".mx-cal .apply", ".mx-cal .mx-cal-day"];
const chrome = [".mx-top", ".mx-logo-mark", ".mx-pill-main", ".mx-pill-name"];
const timeline = ['.mx-card[aria-label="Pick a moment"]', ".mx-scale .mx-card-head", ".mx-scale .mx-card-title"];
const toolbar = ['[data-shell="bar"]', '[data-shell="bar"] button[aria-label="Zoom in"]', ".mx-filter-title", ".mx-filters-button"];

async function example(page, id, sample = "default", ready = ".mx-bar") {
  const response = await page.goto("/design-system/examples/" + id + "?sample=" + sample);
  assert.equal(response.status(), 200, id + " " + sample);
  await page.locator(ready).first().waitFor();
}

async function styles(root, selectors) {
  return root.locator("body").evaluate((body, selectors) => {
    const properties = ["position", "display", "boxSizing", "fontFamily", "fontSize", "fontWeight", "lineHeight",
      "color", "backgroundColor", "borderTopWidth", "borderRadius", "paddingLeft", "paddingTop", "boxShadow"];
    return Object.fromEntries(selectors.map(selector => {
      const node = body.querySelector(selector);
      if (!node) throw Error("Missing control " + selector);
      const style = getComputedStyle(node);
      return [selector, Object.fromEntries(properties.map(key => [key, style[key]]))];
    }));
  }, selectors);
}

async function sameStyles(root, reference, name) {
  const current = await styles(root, Object.keys(reference));
  for (const [selector, properties] of Object.entries(reference)) {
    for (const [key, expected] of Object.entries(properties)) {
      assert.equal(current[selector][key], expected, name + " " + selector + " changed " + key);
    }
  }
}

async function readable(locator, text, tooltip = false) {
  const label = await locator.evaluate(el => ({
    text: el.textContent, title: el.title, width: el.clientWidth, full: el.scrollWidth,
    height: el.clientHeight, lines: el.scrollHeight, ellipsis: getComputedStyle(el).textOverflow === "ellipsis",
  }));
  assert.equal(label.text, text);
  // A desktop filter can reveal its full name on hover. A phone has no hover.
  const accessible = tooltip && label.ellipsis && label.title === text;
  assert.ok(label.width && label.height && ((label.width >= label.full && label.height >= label.lines) || accessible),
    text + " clipped to " + label.width + " of " + label.full + " CSS pixels");
}

async function focused(locator) {
  const target = await locator.evaluate(async el => {
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const active = document.activeElement;
    return el === active ? null : active.tagName + (active.className ? "." + active.className : "");
  });
  assert.ok(!target, "Focus went to " + target + " instead of " + locator);
}

// Read the shell's own viewport. A phone panel inside the workspace is shorter than its outer page.
async function placement(root, mobile, mode) {
  const { width, height, edge, slots, actions, steps } = await root.locator(".mx-shell").evaluate(shell => {
    const slots = {};
    for (const node of shell.querySelectorAll("[data-shell]")) {
      if (node.closest(".mx-canvas")) throw Error("A shell control moves with the canvas");
      const { top, right, bottom, left, width, height } = node.getBoundingClientRect();
      if (width && height) slots[node.dataset.shell] = { top, right, bottom, left };
    }
    const edge = parseFloat(getComputedStyle(shell).getPropertyValue("--mx-space-5"));
    return { width: innerWidth, height: innerHeight, edge, slots,
      actions: shell.querySelectorAll("[data-shell=actions] .mx-action").length,
      steps: shell.querySelectorAll("[data-shell=actions] [data-stepper]").length };
  });
  assert.ok(!(actions && steps), "Actions and stepper share the same slot");
  const {filters, layers, bar, actions: corner} = slots;
  const near = (a, b) => Math.abs(a - b) <= 1;
  assert.ok(filters && near(filters.left, edge) && filters.top >= 0 && filters.top < height / 4, "Filters belong at upper left");
  assert.ok(bar && near(bar.left, edge) && near(bar.bottom, height - edge), "Toolbar belongs at lower left");
  for (const [name, box] of Object.entries(slots)) {
    assert.ok(box.left >= 0 && box.top >= 0 && box.right <= width && box.bottom <= height, name + " leaves the panel");
    for (const [other, rect] of Object.entries(slots)) {
      if (name >= other) continue;
      assert.ok(box.right <= rect.left || rect.right <= box.left || box.bottom <= rect.top || rect.bottom <= box.top,
        name + " overlaps " + other);
    }
  }
  if (mode === "map") return;
  assert.ok(layers && near((layers.left + layers.right) / 2, width / 2) && near(layers.top, edge), "Layer placement");
  assert.deepEqual([actions, steps], mode === "compare" ? [0, 1] : [1, 0], "Wrong contents of the action slot");
  assert.ok(corner && near(corner.right, width - edge) && (mobile ?
    corner.bottom <= bar.top && corner.bottom > height / 2 : near(corner.top, edge)), "Wrong action corner");
}

async function styleFault(page, content, check, pattern) {
  await check();
  const fault = await page.addStyleTag({content});
  try { await assert.rejects(check, pattern); }
  finally { await fault.evaluate(node => node.remove()); }
  await check();
}

async function ordinaryPanel(page, mobile) {
  await example(page, "panel.page", "default", ".mx-action");
  await page.locator(toolbar[1]).waitFor();
  await placement(page, mobile, "default");
  const shared = await styles(page, toolbar);
  const button = await styles(page, [".mx-action", ".mx-layer-pill"]);
  await example(page, "panel.page", "compare", "[data-stepper]");
  const compare = () => placement(page, mobile, "compare");
  await compare();
  // Insert the competing action in this disposable document only.
  const action = await page.locator("[data-shell=actions]").evaluateHandle(slot => {
    const button = document.createElement("button");
    button.className = "mx-action";
    button.textContent = "New note";
    button.style.cssText = "position:absolute;inset:0";
    slot.append(button);
    return button;
  });
  try { await assert.rejects(compare, /Actions and stepper share/); }
  finally { await action.evaluate(node => node.remove()); await action.dispose(); }
  await compare();

  await example(page, "diagram.map", "map", ".ix-interchange-viewport[data-layout-hash]");
  await placement(page, mobile, "map");
  await styleFault(page, ".mx-shell button {font-size: 4em !important}",
    () => sameStyles(page, shared, "Map"), /changed fontSize/);
  return {...shared, ...button};
}

async function accountAndFrame(page) {
  await page.goto("/");
  await page.getByRole("button", {name: "Sign in", exact: true}).waitFor();
  await page.locator(".auth input").first().focus();
  const login = await styles(page, fields);
  await example(page, "core.registration", "default", ".auth .btn");
  await page.locator(".auth input").first().focus();
  await sameStyles(page, login, "Sign-in and registration");
  await example(page, "core.top-row", "default", ".mx-pill-main");
  const frame = await styles(page, chrome);
  const pill = page.locator(".mx-pill-main");
  await pill.press("Enter");
  await page.locator(timeline[0]).waitFor();
  await sameStyles(page, frame, "Opening the scale");
  const scale = await styles(page, timeline);
  await page.keyboard.press("Escape");
  await page.locator(timeline[0]).waitFor({state: "hidden"});
  await focused(pill);
  return {frame, scale};
}

async function presence(page) {
  await page.goto("/design-system#frame/presence");
  const frame = page.frameLocator('iframe[title="Live example"]');
  await frame.locator(".mx-people-button:visible").waitFor();
  await readable(frame.locator(".mx-pill-name"), "Now");
}

async function stepper(page, check) {
  await example(page, "panel.stepper", "long", ".mx-stepper-middle");
  const middle = page.locator(".mx-stepper-middle");
  const list = page.locator(".mx-stepper-list");
  await middle.press("Enter");
  await list.waitFor();
  await readable(page.locator(".mx-stepper-title").first(), longName);
  await page.locator(".mx-stepper-row").first().focus();
  await page.keyboard.press("Escape");
  await list.waitFor({state: "hidden"});
  await check("Stepper Escape from a row", () => focused(middle));
  await middle.press("Enter");
  await page.locator(".mx-stepper-row").first().press("Enter");
  await list.waitFor({state: "hidden"});
  await check("Stepper after choosing a row", () => focused(middle));
}

async function labels(page, mobile) {
  await example(page, "panel.choice-filter", "long");
  if (mobile) await page.locator(".mx-filters-button").tap();
  const first = page.locator(".mx-filter-label").first();
  await readable(first, longName, !mobile);
  if (mobile) await styleFault(page, ".mx-filter-label {max-width: 1ch !important}",
    () => readable(first, longName), /clipped/);
}

async function textFilter(page, mobile, check) {
  const filters = page.locator(".mx-filters-button");
  const done = page.locator(".mx-filters-sheet-head button");
  await example(page, "panel.text-filter");
  if (mobile) await filters.tap();
  const field = page.getByRole("textbox", {name: "Note text"});
  await field.focus();
  const reference = await styles(page, searchControls);
  if (!mobile) return reference;
  await field.tap();
  // Emulate the usable viewport above the keyboard while the text control owns focus.
  try {
    await page.setViewportSize({width: phone.width, height: 432});
    await field.fill("handbook");
    await page.waitForURL(url => url.searchParams.get("text") === "handbook");
    await focused(field);
    for (const control of [field, done]) {
      const hit = await control.evaluate(el => {
        const r = el.getBoundingClientRect();
        return r.top >= 0 && r.bottom <= innerHeight && el.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
      });
      assert.ok(hit, "The phone keyboard covers " + control);
    }
    await done.tap();
    await done.waitFor({state: "hidden"});
    await check("Filters Done", () => focused(filters));
  } finally { await page.setViewportSize(phone); }
  await filters.tap();
  assert.equal(await field.inputValue(), "handbook");
  await field.press("Escape");
  await check("Filters Escape", async () => {
    assert.equal(await filters.getAttribute("aria-expanded"), "false", "Filters did not close");
    await focused(filters);
  });
  return reference;
}

async function phoneSheets(page, check) {
  const filters = page.locator(".mx-filters-button");
  const done = page.locator(".mx-filters-sheet-head button");
  await example(page, "panel.overlays");
  await filters.tap();
  const from = page.locator('[data-bound="from"]');
  const picker = page.locator(".mx-cal.sheet");
  await from.tap();
  await picker.waitFor();
  await picker.getByRole("button", {name: "Cancel"}).press("Escape");
  await picker.waitFor({state: "hidden"});
  assert.equal(await filters.getAttribute("aria-expanded"), "true", "Escape must dismiss only the nested sheet");
  await check("Nested range Escape", () => focused(from));
  await from.tap();
  await picker.getByText("April review", {exact: true}).tap();
  await picker.getByRole("button", {name: "Apply"}).tap();
  await picker.waitFor({state: "hidden"});
  await from.filter({hasText: "25 Apr 2026"}).waitFor();
  await check("Nested range Apply", () => focused(from));
  await done.press("Enter");
  await check("Filters keyboard Done", () => focused(filters));
  await filters.tap();
  assert.match(await from.innerText(), /25 Apr 2026/);
  assert.match(await page.locator('[data-bound="to"]').innerText(), /28 Apr 2026/);
}

async function chooseDate(root, trigger, preset, check) {
  const picker = root.locator(".mx-cal");
  const apply = picker.getByRole("button", {name: "Apply"});
  await trigger.press("Enter");
  await picker.waitFor();
  const appearance = await styles(root, calendarControls);
  await apply.press("Escape");
  await picker.waitFor({state: "hidden"});
  await check("Date Escape " + trigger, () => focused(trigger));
  await trigger.press("Enter");
  await picker.getByRole("button", {name: preset, exact: true}).click();
  await apply.press("Enter");
  await picker.waitFor({state: "hidden"});
  await check("Date Apply " + trigger, () => focused(trigger));
  return appearance;
}

async function liveList(page, code, mobile, reference, check) {
  await page.goto("/w/" + code + "/core/panel-test/list");
  const panel = page.frameLocator("iframe.mx-panel-frame:not(.waiting)");
  await check("Workspace date picker", async () => {
    const current = await chooseDate(panel, panel.getByTestId("review"), "Next release", check);
    if (reference.calendar) assert.deepEqual(current, reference.calendar, "Workspace date picker changed styles");
    assert.equal(await panel.getByTestId("reviewed").textContent(), "2026-12-01");
  });
  const button = panel.locator(".mx-filters-button");
  if (mobile) await button.tap();
  await panel.locator("[data-filter=q] .mx-filter-title").click();
  await panel.getByRole("textbox", {name: "Search"}).focus();
  if (reference.search) await sameStyles(panel, reference.search, "Workspace search");
  await panel.locator("[data-filter=created] .mx-filter-title").click();
  const to = panel.locator("[data-bound=to]");
  const picker = panel.locator(".mx-cal");
  const cancel = picker.getByRole("button", {name: "Cancel"});
  await to.press("Enter");
  await cancel.press("Escape");
  await picker.waitFor({state: "hidden"});
  await check("Workspace range Escape", () => focused(to));
  if (mobile) {
    await panel.locator(".mx-filters-sheet-head button").tap();
    await focused(button);
  } else {
    await to.press("Enter");
    await cancel.focus();
    const outside = panel.locator(toolbar[1]);
    await outside.click();
    await picker.waitFor({state: "hidden"});
    await focused(outside);
  }
}

async function liveControls(page, code, mobile, reference, check) {
  const url = "/w/" + code + "/core/panel-test/drawing";
  const panel = page.frameLocator("iframe.mx-panel-frame:not(.waiting)");
  await page.goto(url);
  await panel.locator(".mx-action").waitFor();
  await panel.locator(toolbar[1]).waitFor();
  if (reference.frame) await check("Workspace header", () => sameStyles(page, reference.frame, "Workspace header"));
  if (reference.controls) await check("Workspace drawing", () => sameStyles(panel, reference.controls, "Workspace drawing"));
  await check("Workspace drawing placement", () => placement(panel, mobile, "default"));
  if (reference.scale) await check("Workspace time scale", async () => {
    await page.locator(".mx-pill-main").press("Enter");
    await page.locator(timeline[0]).waitFor();
    await sameStyles(page, reference.scale, "Workspace time scale");
    await page.keyboard.press("Escape");
  });
  if (mobile) await check("Workspace drawer", async () => {
    const menu = page.locator(".mx-burger");
    const drawer = page.locator(".mx-tree.drawer");
    await menu.tap();
    await drawer.locator(".mx-node").first().press("Escape");
    await drawer.waitFor({state: "hidden", timeout: 1_500});
    await focused(menu);
  });
  await page.goto(url + "?mode=diff&from=2000-01-01T00:00:00Z");
  if (mobile) await panel.locator(".mx-filters-button").tap();
  await panel.locator('[data-filter=change] .mx-filter-title').click();
  await expectStatusDisks(panel, "change", ["+", "~", "−", "="]);
}

export async function checkTimeExamples(page, check) {
  await check("Smaller milestones", async () => {
    await example(page, "core.small-points", "default", ".mx-pill-main");
    const point = page.locator(".mx-scale").getByText("v2", {exact: true}).first();
    const toggle = page.getByRole("button", {name: "The smaller points", exact: true});
    await point.waitFor();
    await toggle.click();
    await point.waitFor({state: "hidden"});
    assert.equal(await toggle.getAttribute("aria-pressed"), "false");
    await toggle.press("Enter");
    await point.waitFor();
    assert.equal(await toggle.getAttribute("aria-pressed"), "true");
    await example(page, "core.scale", "scale", ".mx-scale .mx-card-title");
    assert.equal(await toggle.count(), 0, "regular publications have no smaller milestones");
  });
  await check("Move both comparison dates", async () => {
    await example(page, "core.comparison", "side", ".mx-pill-main");
    const pill = page.locator(".mx-pill-main");
    assert.match(await pill.innerText(), /14 Apr.*Now/s);
    await page.getByRole("button", {name: "The previous change", exact: true}).click();
    assert.match(await pill.innerText(), /12 Apr.*28 Apr/s, "a step back must preserve the 16 day interval");
    await page.keyboard.press("Shift+ArrowRight");
    await pill.filter({hasText: "Now"}).waitFor();
    assert.match(await pill.innerText(), /14 Apr.*Now/s);
  });
}

export async function checkDesignPlacement(browser, base, codeFor) {
  const failures = [];
  const code = "placement-" + randomUUID().slice(0, 8);
  const owner = await browser.newContext({baseURL: base, extraHTTPHeaders: {Origin: base}});
  try {
    await account(owner, code, codeFor);
    await post(owner, "/api/v1/organizations", {code, name: code});
    for (const viewport of [desktop, phone]) {
      const mobile = viewport === phone;
      const context = await browser.newContext({baseURL: base, viewport, isMobile: mobile, hasTouch: mobile});
      await context.addInitScript(() => localStorage.setItem("maxitor_cookie_consent", "1"));
      const page = await context.newPage();
      page.setDefaultTimeout(15_000);
      const record = (name, reason) => failures.push(viewport.width + " " + name + " · " + reason);
      const check = async (name, task) => {
        try { return await task(); }
        catch (error) { record(name, error.message); }
      };
      page.on("pageerror", error => record("Page error", error.message));
      try {
        const header = await check("Sign-in, frame and scale", () => accountAndFrame(page));
        await checkTimeExamples(page, check);
        await check("Presence in the catalog", () => presence(page));
        const controls = await check("Actions, comparison and map", () => ordinaryPanel(page, mobile));
        await check("Long filter label", () => labels(page, mobile));
        await check("Change list", () => stepper(page, check));
        const search = await check("Text filter", () => textFilter(page, mobile, check));
        if (mobile) await check("Nested filters", () => phoneSheets(page, check));
        const calendar = await check("Catalog date picker", async () => {
          await example(page, "panel.date", "default", ".nt-reference-actions");
          return chooseDate(page, page.getByRole("button", {name: "Choose date", exact: true}), "First publication", check);
        });
        await context.addCookies(await owner.cookies());
        await check("Panel test drawing", () => liveControls(page, code, mobile, {...header, controls}, check));
        await check("Panel test list", () => liveList(page, code, mobile, {search, calendar}, check));
      } finally { await context.close(); }
    }
  } finally { await owner.close(); }
  assert.equal(failures.length, 0, failures.join("\n"));
  console.log("OK   Design system styles, placement and focus at desktop and phone sizes");
}
