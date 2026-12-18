import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { chromium, firefox, webkit } from "playwright";
import { conditions, measure } from "./measure.ts";
import { cases, journey, screens, settings, type Input } from "./reference.ts";

const engines = { chromium, firefox, webkit };
type Engine = keyof typeof engines;
const flags = ["--use-angle=metal", "--ignore-gpu-blocklist"];
const launch = (name: Engine) => engines[name].launch({headless: true, args: name === "chromium" ? flags : []});
const input: Input = JSON.parse(readFileSync(0, "utf8"));

async function environment() {
  const versions: Record<string, unknown> = {};
  for (const name of Object.keys(engines) as Engine[]) {
    const browser = await launch(name);
    try {
      const page = await browser.newPage({ ...settings, viewport: screens[0] });
      const rendering = await page.evaluate(async () => {
        await document.fonts.ready;
        const canvas = document.createElement("canvas");
        const ctx = canvas.getContext("2d")!;
        for (const [index, font] of ["Arial", "Roboto", "system-ui", "monospace"].entries()) {
          ctx.font = "16px " + font;
          ctx.fillText("Invitation №42 +−~", 0, 22 * (index + 1));
        }
        const gl = document.createElement("canvas").getContext("webgl");
        const ext = gl?.getExtension("WEBGL_debug_renderer_info");
        return { fonts: canvas.toDataURL(), gpu: ext ? gl!.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl?.getParameter(gl.RENDERER) ?? null };
      });
      versions[name] = { version: browser.version(), gpu: rendering.gpu,
        fontSha256: createHash("sha256").update(rendering.fonts).digest("hex") };
    } finally { await browser.close(); }
  }
  console.log(JSON.stringify({ versions, node: process.version, headless: true, flags, settings, screens, cases, conditions }));
}

const [command, id, ...selected] = process.argv.slice(2);
if (command === "environment") await environment();
else if (command === "viewer") {
  const engine = id as Engine;
  const browser = await launch(engine);
  try {
    for (const viewport of screens) {
      const results = [];
      for (const { name, mode } of cases) {
        const key = [engine, viewport.width, name, mode].join("/");
        if (selected.length && !selected.includes(name) && !selected.includes([viewport.width, name, mode].join("/"))) continue;
        try {
          results.push(await journey(browser, input, engine, viewport, name, mode));
        } catch (error) {
          console.error(key, String(error).slice(0, 280));
          process.exitCode = 1;
        }
      }
      console.log(engine, viewport.width, results.length, "cases");
      if (results.length) writeFileSync(join(input.out, engine, viewport.width + ".json"), JSON.stringify(results));
    }
  } finally { await browser.close(); }
} else if (command === "measure") {
  const browser = await launch("chromium");
  try { await measure(browser, input, id); }
  finally { await browser.close(); }
} else throw new Error("Expected environment, viewer or measure");
