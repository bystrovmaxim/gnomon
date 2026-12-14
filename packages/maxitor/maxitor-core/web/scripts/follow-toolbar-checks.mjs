import assert from "node:assert/strict";

// A button can be centred while its font puts the painted symbol too low.
// A solid background isolates the strokes from the canvas and its records.
async function checkZoomSymbols(bar) {
  const zoom = await bar.locator(":scope > button").all();
  assert.equal(zoom.length, 3);
  for (const control of zoom) {
    const png = await control.screenshot({style:'[data-shell="bar"] > button { background: white !important; border-radius: 0 !important; color: black !important; }'});
    const offset = await control.evaluate(async (_, data) => {
      const image = new Image();
      image.src = "data:image/png;base64," + data;
      await image.decode();
      const canvas = document.createElement("canvas");
      canvas.width = image.width;
      canvas.height = image.height;
      const ctx = canvas.getContext("2d");
      ctx.drawImage(image, 0, 0);
      const {data: pixels, width, height} = ctx.getImageData(0, 0, image.width, image.height);
      // Only solid ink counts. Rounded corners and antialiasing are not strokes.
      const rows = [];
      for (let i = 0; i < pixels.length; i += 4) {
        if (pixels[i] === 0) rows.push(Math.floor(i / (4 * width)));
      }
      if (!rows.length || rows[0] === 0 || rows.at(-1) === height - 1) throw new Error("Cannot isolate zoom symbol");
      return (rows[0] + rows.at(-1) + 1 - height) / 2;
    }, png.toString("base64"));
    assert.equal(offset, 0, `${await control.getAttribute("aria-label")} glyph offset in device pixels`);
  }
}

// Playwright reports the panel's controls in the same viewport as the core's return button.
export async function checkToolbar(page, target, resize) {
  const initial = page.viewportSize();
  const widths = resize ? [initial.width, 1400, 955, 775, 715, 521, 390, 320, initial.width] : [initial.width];
  for (const width of widths) {
    if (page.viewportSize().width !== width) await page.setViewportSize({...initial, width});
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
    const [button, icon] = await Promise.all([target.boundingBox(), target.locator("svg").boundingBox()]);
    const center = box => box.y + box.height / 2;
    const where = `at ${width}px`;
    assert.deepEqual([icon.width, icon.height], [16, 16], `Return icon ${where}`);
    assert.equal(center(icon), center(button));
    assert.equal(width - button.x - button.width, 12, `Right inset ${where}`);
    const frames = await page.locator("iframe.mx-panel-frame:visible").all();
    assert(frames.length > 0);
    for (const frame of frames) {
      const panel = frame.contentFrame();
      const bar = panel.getByRole("toolbar", {name:"View controls"});
      if (resize && frames.length === 1 && (width === 955 || width === 390)) await checkZoomSymbols(bar);
      const row = await bar.boundingBox();
      assert(row.x + row.width <= button.x, `Return covers view controls ${where}`);
      const controls = await bar.locator("button:visible").all();
      assert(controls.length >= 3);
      for (const control of controls) {
        const box = await control.boundingBox();
        assert.equal(center(button), center(box), `Return and view controls must share the same centre line ${where}`);
        assert.deepEqual([button.width, button.height], [box.width, box.height], `Return hit area ${where}`);
      }
      for (const action of await panel.locator('[data-shell="actions"] button:visible').all()) {
        const box = await action.boundingBox();
        assert(box.y + box.height <= button.y || box.x + box.width <= button.x, `Return covers a page action ${where}`);
      }
    }
  }
  console.log(`Return and zoom aligned, no overlap, 0px tolerance at widths ${widths.join(", ")}`);
}
