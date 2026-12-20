// Render the production components for a static preview. Run with --write after installing core web dependencies.
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { productionMockupIcon } from "../../../scripts/sync-mockup-icons.mjs";
import { sharedDisks } from "../../../scripts/sync-status-disks.mjs";

const web = new URL("../../../packages/maxitor/maxitor-core/web/", import.meta.url);
const panel = new URL("../../../packages/maxitor-panel/src/content/", import.meta.url);
const load = createRequire(new URL("package.json", web));
const ts = load("typescript");
const { createElement } = load("react");
const { renderToStaticMarkup } = load("react-dom/server");
const render = (component, props) => renderToStaticMarkup(createElement(component, props));

function components(path, base = web) {
  const code = ts.transpileModule(readFileSync(new URL(path, base), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const exports = {};
  new Function("require", "exports", code)(id => id.endsWith(".css") ? {} : load(id), exports);
  return exports;
}

const { Icon } = components("components/marks.tsx");
const { Pill } = components("components/scale/Pill.tsx");
const { Button } = components("Button.tsx", panel);
const { Pills } = components("Pills.tsx", panel);
const icons = ["panel", "back", "note", "gear", "plugins", "chev"].map(name =>
  `  ${name}: ${productionMockupIcon(name, `'<svg class="mx-pict"></svg>'`, "index.html")},`);
const markup = {
  ...Object.fromEntries(["search", "menu", "alert", "info", "check", "x", "lock", "chevron", "left", "plus", "down"]
    .map(name => [name, render(Icon[name])])),
  button: render(Button, { variant: "secondary", children: "@content" }),
};
for (const value of ["installed", "market"]) {
  markup[value] = render(Pills, {
    value, role: "radiogroup", label: "Plugin views", className: "mx-layer-pill with-labels", "data-shell": "layers",
    options: [{ value: "installed", label: "Installed", count: "@installed" },
      { value: "market", label: "Marketplace", count: "@market" }],
  });
}
for (const live of [true, false]) {
  markup[live ? "now" : "past"] = render(Pill, {
    live, label: live ? "Now" : "17 Dec, 14:00", open: false,
    canStep: { older: live, newer: !live }, onNow: live ? null : () => {},
  });
}
const index = new URL("index.html", import.meta.url);
const source = readFileSync(index, "utf8");
const block = ["  // begin shared markup", "const I = {", ...icons, "};",
  "const UI = " + JSON.stringify(markup, null, 2) + ";", sharedDisks(), "  // end shared markup"].join("\n");
const updated = source.replace(/  \/\/ begin shared markup[\s\S]*?  \/\/ end shared markup/, () => block);
if (source !== updated) {
  if (!process.argv.includes("--write")) throw Error("Refresh production markup with node " + process.argv[1] + " --write");
  writeFileSync(index, updated);
}
