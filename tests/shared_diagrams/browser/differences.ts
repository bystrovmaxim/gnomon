import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "playwright";
import { decodePng } from "../../../packages/maxitor/maxitor-web/client/scripts/pngInk.ts";

const [reference, out] = process.argv.slice(2);
const images: string[] = JSON.parse(readFileSync(join(out, "comparison.json"), "utf8")).images;
if (images.length) {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    for (const file of images) {
      const a = decodePng(readFileSync(join(reference, file)));
      const b = decodePng(readFileSync(join(out, file)));
      if (a.width !== b.width || a.height !== b.height) throw new Error("Changed image size: " + file);
      const delta = Buffer.alloc(a.rgba.length);
      for (let i = 0; i < delta.length; i += 4) {
        const alpha = Math.abs(a.rgba[i + 3] - b.rgba[i + 3]);
        for (let j = i; j < i + 3; j++) delta[j] = Math.max(alpha, Math.abs(a.rgba[j] - b.rgba[j]));
        delta[i + 3] = 255;
      }
      const png = await page.evaluate(({ width, height, pixels }) => {
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const bytes = Uint8ClampedArray.from(atob(pixels), c => c.charCodeAt(0));
        canvas.getContext("2d")!.putImageData(new ImageData(bytes, width, height), 0, 0);
        return canvas.toDataURL().split(",")[1];
      }, { width: a.width, height: a.height, pixels: delta.toString("base64") });
      writeFileSync(join(out, file + ".diff.png"), Buffer.from(png, "base64"));
    }
  } finally { await browser.close(); }
}
