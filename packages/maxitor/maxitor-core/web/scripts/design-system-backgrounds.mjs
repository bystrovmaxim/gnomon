import assert from "node:assert/strict";

const example = (id, state = "default") => "/design-system/examples/" + id + "?sample=" + state;
const surfaces = [
  ["panel.canvas", "default", ".mx-catalog-scene"],
  ["diagram.map", "map", "[data-map-edge]"],
  ["diagram.erd", "erd", "g.node[data-room-anchor]"],
  ["diagram.use-cases", "use-cases", "g.node[data-room-anchor]"],
  ["diagram.lifecycles", "lifecycles", "g.node"],
  ["diagram.events", "events", "[data-box]"],
];

// Compare actual pixels, including transparent backgrounds above an opaque diagram.
// Removing a covered layer changes no dots. Count only the layers that reach the screen.
async function dots(root, { before, without, step }) {
  const pixels = async data => {
    const image = new Image();
    image.src = "data:image/png;base64," + data;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = image.width;
    canvas.height = image.height;
    const context = canvas.getContext("2d");
    context.drawImage(image, 0, 0);
    return context.getImageData(0, 0, image.width, image.height);
  };
  const { data, width, height } = await pixels(before);
  const clean = await pixels(without);
  const columns = new Uint32Array(width), rows = new Uint32Array(height);
  let count = 0;
  for (let i = 0; i < data.length; i += 4) {
    // Exclude unrelated paint changes such as labels and hover marks.
    const delta = clean.data[i] - data[i];
    if (clean.data[i] < 232 || delta < 5 || delta > 65 || data[i + 2] < data[i]) continue;
    columns[(i / 4) % width]++;
    rows[Math.floor(i / (4 * width))]++;
    count++;
  }
  if (count < 16) return null;
  // Fold painted columns and rows into one repeat. Chromium can round a fractional tile
  // to a device pixel, so use the pitch giving the sharpest concentration of dots.
  const axis = values => {
    const measure = pitch => {
      let x = 0, y = 0;
      values.forEach((value, i) => {
        const angle = 2 * Math.PI * (i + 0.5) / pitch;
        x += Math.cos(angle) * value;
        y += Math.sin(angle) * value;
      });
      return { pitch, offset: Math.atan2(y, x) * pitch / (2 * Math.PI), strength: Math.hypot(x, y) / count };
    };
    return [step, Math.round(step)].map(measure).sort((a, b) => b.strength - a.strength)[0];
  };
  const x = axis(columns), y = axis(rows);
  if (Math.min(x.strength, y.strength) < 0.28) return null;
  return { step: x.pitch, x: x.offset, y: y.offset };
}

async function fields(root) {
  const layers = await root.evaluate(element => {
    const result = [];
    const area = element.getBoundingClientRect();
    for (const node of [element, ...element.querySelectorAll("*")]) {
      const box = node.getBoundingClientRect();
      if (box.width < area.width / 2 || box.height < area.height / 2) continue;
      for (const pseudo of ["", "::before", "::after"]) {
        const css = getComputedStyle(node, pseudo || null);
        const count = css.backgroundImage.match(/radial-gradient\(/g)?.length;
        if (!count || css.visibility !== "visible") continue;
        const id = "data-dot-probe-" + result.length;
        node.setAttribute(id, "");
        result.push({ id, pseudo, count, step: Number.parseFloat(css.backgroundSize) });
      }
    }
    return result;
  });
  const image = async style => (await root.screenshot({ scale: "css", animations: "disabled", style })).toString("base64");
  const visible = [];
  try {
    const before = await image();
    for (const { id, pseudo, step, count } of layers) {
      assert(step > 0, "Dots need a measurable repeat");
      const without = await image("[" + id + "]" + pseudo + " { background-image: none !important }");
      const field = await root.evaluate(dots, { before, without, step });
      if (field) for (let i = 0; i < count; i++) visible.push(field);
    }
    return visible;
  } finally {
    await root.evaluate((el, ids) => {
      for (const id of ids) (el.hasAttribute(id) ? el : el.querySelector("[" + id + "]"))?.removeAttribute(id);
    }, layers.map(layer => layer.id));
  }
}

async function field(root) {
  const visible = await fields(root);
  assert.equal(visible.length, 1, "Expected one visible dot field, found " + visible.length);
  return visible[0];
}

function residual(delta, step) {
  return Math.abs(delta - Math.round(delta / step) * step);
}

function followsPan(before, moved, drag) {
  const distance = delta => residual(delta, before.step);
  const dx = moved.x - before.x, dy = moved.y - before.y;
  assert(Math.max(distance(dx), distance(dy)) > 1, "Stationary dots after pan");
  assert(distance(dx - drag.x) < 2 && distance(dy - drag.y) < 2, "Dot field moved separately from the content");
}

async function pan(page, canvas, step) {
  const box = await canvas.boundingBox();
  const point = await canvas.evaluate(root => {
    const { width, height, x, y } = root.getBoundingClientRect();
    for (const fx of [0.83, 0.62, 0.92, 0.48]) for (const fy of [0.66, 0.43, 0.8, 0.26]) {
      const px = Math.round(width * fx), py = Math.round(height * fy);
      const hit = document.elementFromPoint(x + px, y + py);
      if (root.contains(hit) && !hit.closest("button, a, input, [data-box], g.node, .mx-filter, [data-shell]")) return { px, py };
    }
  });
  assert(point, "The canvas has no exposed drag target");
  const x = box.x + point.px, y = box.y + point.py;
  // A translation of a whole number of tiles would look stationary.
  const drag = { x: -83, y: -111 };
  if (Math.max(residual(83, step), residual(111, step)) < 2) drag.y = -Math.round((Math.floor(111 / step) + 0.5) * step);
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + drag.x, y + drag.y, { steps: 5 });
  await page.mouse.up();
  await page.mouse.move(1, 1);
  return drag;
}

async function zoom(frame) {
  const value = Number(await frame.locator(".mx-canvas").getAttribute("data-zoom"));
  await frame.getByRole("button", { name: "Zoom out", exact: true }).click();
  await frame.waitForFunction(target => Number(document.querySelector(".mx-canvas")?.dataset.zoom) < target,
    value * (frame.url().includes("diagram.map") ? 0.68 : 0.85));
}

async function move(page, frame, selector, name, checkNeighbour = async () => {}) {
  const canvas = frame.locator(".mx-canvas");
  const marker = frame.locator(selector).first();
  await marker.waitFor({ state: "attached" });
  await frame.getByRole("button", { name: "Zoom out", exact: true }).waitFor();
  const origin = await marker.boundingBox();
  const before = await field(canvas);
  const drag = await pan(page, canvas, before.step);
  const moved = await field(canvas);
  const target = await marker.boundingBox();
  await checkNeighbour();
  await zoom(frame);
  const scaled = await field(canvas);
  await checkNeighbour();
  const describe = ({ x, y, step }) => "(" + x.toFixed(1) + ", " + y.toFixed(1) + ") every " + step.toFixed(2) + "px";
  console.log(name, [before, moved, scaled].map(describe).join(" → "));
  assert(Math.abs(target.x - origin.x - drag.x) < 2 && Math.abs(target.y - origin.y - drag.y) < 2, "Drag did not move content");
  const faults = [];
  try { followsPan(before, moved, drag); } catch (error) { faults.push(error.message); }
  if (Math.abs(moved.step - scaled.step) <= 0.1) faults.push("Stationary dot spacing after zoom");
  assert(!faults.length, faults.join(", "));
}

async function neighbours(page) {
  await page.goto(example("core.comparison", "side"));
  const frames = page.locator(".mx-panel iframe");
  const other = frames.nth(1).contentFrame().locator(".mx-canvas");
  await other.waitFor();
  await frames.first().contentFrame().locator(".mx-canvas").waitFor();
  const graph = await (await frames.first().elementHandle()).contentFrame();
  await graph.goto(example("diagram.erd", "erd"));
  await graph.locator("g.node[data-room-anchor]").first().waitFor({ state: "attached" });
  const surroundings = async () => ({
    camera: await other.locator(".mx-canvas-scene").evaluate(el => getComputedStyle(el).transform),
    bar: await frames.nth(1).contentFrame().locator(".mx-bar").boundingBox(),
    panels: await frames.evaluateAll(nodes => nodes.map(n => n.getBoundingClientRect().toJSON())),
    tree: await page.locator(".mx-tree").boundingBox(),
  });
  const before = await surroundings();
  const dots = await field(other);
  await move(page, graph, "g.node[data-room-anchor]", "ERD beside a page", async () => {
    assert.deepEqual(await surroundings(), before, "A second camera or its frame moved");
    assert.deepEqual(await field(other), dots, "The neighbouring field moved");
  });
}

async function fallback(page) {
  await page.goto(example("core.panel-background"));
  const panel = page.locator(".mx-panel");
  const frame = panel.locator("iframe");
  await frame.contentFrame().locator(".mx-canvas").waitFor();
  await panel.locator("iframe:not(.waiting)").waitFor();
  assert.deepEqual(await fields(panel), [], "The fallback shows through the mounted surface");
  await frame.evaluate(child => child.classList.add("waiting"));
  const waiting = await field(panel);
  await frame.evaluate(child => child.remove());
  assert.deepEqual(await field(panel), waiting, "Hidden and unmounted frames must show the same fallback");

  await page.goto(example("diagram.workspace", "viewer-map"));
  await field(page.getByLabel("Diagram workspace", { exact: true }));

  await page.goto(example("core.chooser"));
  const chooser = page.locator(".pick");
  await chooser.waitFor();
  assert.equal(await page.locator(".mx-canvas").count(), 0);
  assert.deepEqual(await fields(chooser), [], "A non-canvas page gained dots");
  assert.equal(await chooser.evaluate(el => getComputedStyle(el).backgroundColor), "rgb(246, 248, 250)");
}

async function controls(page) {
  await page.goto(example("panel.canvas"));
  const root = page.locator(".mx-canvas");
  await root.waitFor();
  const image = await root.evaluate(el => getComputedStyle(el).backgroundImage);
  const duplicate = await page.addStyleTag({ content: ".mx-canvas { background-image: " + image + ", " + image
    + " !important; background-position: 0 0, 5px 5px !important; }" });
  await assert.rejects(field(root), /one visible dot field, found 2/);
  await duplicate.evaluate(tag => tag.remove());
  await field(root);
  const fixed = await page.addStyleTag({ content: ".mx-canvas { background-position: 0 0 !important; background-size: 20px 20px !important }" });
  const before = await field(root);
  const drag = await pan(page, root, before.step);
  const moved = await field(root);
  assert.throws(() => followsPan(before, moved, drag), /Stationary dots/);
  await fixed.evaluate(tag => tag.remove());
  await field(root);
}

export async function checkDesignBackgrounds(browser, base) {
  const failures = [];
  for (const width of [1360, 375]) {
    const phone = width === 375;
    const page = await browser.newPage({ baseURL: base, viewport: { width, height: phone ? 812 : 840 },
      hasTouch: phone, isMobile: phone });
    page.on("pageerror", error => failures.push(page.url() + " " + error.message));
    async function check(id, test) {
      const name = id + " at " + width;
      try {
        await test(name);
        console.log("OK   " + name);
      } catch (error) {
        failures.push(name + " " + error.message);
      }
    }
    try {
      await check("Frame fallback", () => fallback(page));
      if (!phone) {
        await check("Doubled and stationary field controls", () => controls(page));
        await check("Separate regions", () => neighbours(page));
      }
      for (const [id, state, marker] of surfaces) {
        await check(id, async name => {
          await page.goto(example(id, state));
          await move(page, page, marker, name);
        });
      }
    } finally {
      await page.close();
    }
  }
  assert.deepEqual(failures, []);
}
