// Exercise the real inventory and renderers in a disposable tree. The check itself never writes.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { after, before, test } from "node:test";
import { copyDesignSources } from "./fixtures/design-sources.mjs";
import { checkSources } from "../../scripts/design-system/sources.mjs";

const root = mkdtempSync(join(tmpdir(), "design-sources-"));
const web = "packages/maxitor/maxitor-core/web";
const catalog = web + "/components/design-system";
const panel = "packages/maxitor-panel/src";
const inventory = catalog + "/catalog/panel.json";
const button = panel + "/content/Button.tsx";
const guide = "docs/design-system/page-controls.md";
const binding = catalog + "/examples.tsx";
const mockup = "specs/084-notes-draft-published/mockup/index.html";
const git = (...args) => execFileSync("git", args, {cwd: root, encoding: "utf8"}).trim();
const read = path => readFileSync(join(root, path), "utf8");
let base;

before(() => {
  copyDesignSources(root);
  git("init", "--quiet");
  git("add", ".");
  base = git("write-tree");
  assert.deepEqual(checkSources(root, {base}), []);
});
after(() => rmSync(root, {recursive: true, force: true}));

// Pass the exact current and changed paths the CLI obtains. Restore each fault before the next assertion.
function check(edits, registrations = []) {
  const original = Object.keys(edits).map(path => [path, existsSync(join(root, path)) ? read(path) : null]);
  try {
    for (const [path, content] of Object.entries(edits)) {
      mkdirSync(dirname(join(root, path)), {recursive:true});
      if (content === null) rmSync(join(root, path));
      else writeFileSync(join(root, path), content);
    }
    const files = git("ls-files", "--cached", "--others", "--exclude-standard").split("\n").filter(p => edits[p] !== null);
    const problems = checkSources(root, {files, changed:Object.keys(edits), base, registrations});
    for (const [path, content] of Object.entries(edits)) if (content !== null) assert.equal(read(path), content);
    return problems;
  } finally {
    for (const [path, content] of original) {
      if (content === null) rmSync(join(root, path), {force:true});
      else writeFileSync(join(root, path), content);
    }
  }
}

function rejects(edits, pattern, registrations) {
  const problems = check(edits, registrations);
  assert.ok(problems.some(problem => Object.keys(edits).some(path => problem.includes(path)) && pattern.test(problem)), problems.join("\n"));
}

function modify(path, old, next) {
  const source = read(path);
  const updated = source.replace(old, next);
  assert.notEqual(updated, source);
  return updated;
}

test("generated blocks and production tree marks are checked without regenerating the file", () => {
  rejects({[mockup]: modify(mockup, "function statusDiskSvg(", "function staleDisk(")}, /sync-status-disks/);
  rejects({[mockup]: modify(mockup, /chevron: '<svg[^']+'/, "chevron: '<svg/>'")}, /sync-mockup-icons/);
});

test("known private icons and text disks fail even outside the catalog", () => {
  const path = "packages/maxitor-panel/src/Local.tsx";
  rejects({[path]: 'function TreeIcon() { return <svg><path d="M1 1"/></svg>; }'}, /treeMarks|core.tree-marks/);
  rejects({[path]: 'const sign = <span className="mx-disk sign">+</span>'}, /StatusDisk|panel.status/);
});

test("producer discovery catches new files, public aliases, token names and unregistered controls", () => {
  const index = panel + "/index.ts";
  rejects({[index]: read(index) + '\nexport { Button as PrivateButton } from "./content/Button";'}, /PrivateButton/);
  for (const folder of [panel, web + "/components/frame", web + "/components/scale",
    "packages/gnomon-graph-viewer/src", "packages/maxitor/maxitor-web/client/src"]) {
    rejects({[folder + "/New.tsx"]: "export function NewControl() { return <button/>; }"}, /NewControl/);
  }
  const items = "packages/maxitor-tokens/groups.css";
  rejects({[items]: ":root { --mx-new-entry: var(--mx-ink); }"}, /--mx-new-entry/);
  const path = panel + "/New.tsx";
  const data = JSON.parse(read(inventory));
  data.exclusions.push({path, symbols:["NewControl"], reason:"helper"});
  rejects({[path]: "export const NewControl = () => <button/>;", [inventory]: JSON.stringify(data)}, /NewControl/);
  const tokens = "packages/maxitor-tokens/tokens.css";
  rejects({[tokens]: read(tokens) + "\n:root { --mx-new-pigment: var(--mx-ink); }"}, /--mx-new-pigment/);
});

test("a missing producer or binding, missing usage and stale guide link each identify the owner", () => {
  rejects({[button]: null}, /panel.button/);
  rejects({[binding]: modify(binding, /  page: dynamic.*\n/, "")}, /PageExamples|page renderer/);
  rejects({[guide]: modify(guide, "#page-controls/button)", "#page-controls/broken)")}, /panel.button/);
  const renderer = catalog + "/PageExamples.tsx";
  rejects({[renderer]: modify(renderer, 'case "panel.button": ', "")}, /panel.button/);
  const data = JSON.parse(read(inventory));
  data.entries.find(e => e.id === "panel.button").purpose = "";
  rejects({[inventory]: JSON.stringify(data)}, /panel.button/);
});

test("a new variant needs independent discovery, a component declaration, live binding and producer tests", () => {
  const changed = modify(button, ' | "icon";', ' | "icon" | "quiet";');
  rejects({[button]: changed}, /quiet/);
  const data = JSON.parse(read(inventory));
  data.entries.find(e => e.id === "panel.button").variants.push("quiet");
  const example = catalog + "/PageExamples.tsx";
  const edits = {[button]: changed, [inventory]: JSON.stringify(data),
    [example]: modify(example, '<Button variant="danger"', '<Button variant="quiet">Save</Button><Button variant="danger"')};
  rejects(edits, /component|provides/);
  const candidate = {kind:"component", id:"quiet-button", provides:[{entry:"panel.button", variants:["quiet"]}],
    implementation:[button], bindings:[example], usage:[guide], tests:[]};
  const declarations = [{path:"specs/sample/design.json", design:{subjects:[candidate]}}];
  assert.match(check(edits, declarations).join("\n"), /test/i);
  const path = "packages/maxitor-panel/tests/button.test.ts";
  candidate.tests.push({command:"node --experimental-strip-types --test " + path, paths:[path]});
  assert.deepEqual(check(edits, declarations), []);
  rejects({...edits, [example]: read(example)}, /quiet/, declarations);
});

test("variant coverage follows declarations in the core, tokens, viewer and diagram modules", () => {
  for (const [path, name, value] of [
    [web + "/components/scale/bridge.ts", "core.mode", "side_by_side"],
    ["packages/maxitor/maxitor-web/client/src/components/history/VersionPicker/VersionPicker.tsx", "diagram.picker", "split"],
    ["packages/gnomon-graph-viewer/src/lib/eventsExplorer.ts", "diagram.start", "actions"],
  ]) {
    rejects({[path]: modify(path, ' | "' + value + '";', ' | "' + value + '" | "future";')}, new RegExp("future.*" + name));
  }
  const protocol = panel + "/protocol.ts";
  rejects({[protocol]: modify(protocol, '"hollow", "dashed"', '"hollow", "dashed", "warning"')}, /warning.*core.milestone/);
  const tokens = "packages/maxitor-tokens/index.ts";
  rejects({[tokens]: modify(tokens, '"pink"]', '"pink", "indigo"]')}, /indigo.*tokens.palette/);
  const marks = web + "/components/frame/treeMarks.tsx";
  rejects({[marks]: modify(marks, "  graph:", "  extra: () => null,\n  graph:")}, /extra.*core.tree-marks/);
});

test("unrelated labels, local page composition and unchanged historical mockups keep their existing controls", () => {
  const path = "packages/maxitor-plugin-template/web/app/example/LocalPage.tsx";
  const page = 'import {Button, Card} from "@maxitor/panel"; export function Page() { return <Card><Button>Owner</Button></Card>; }';
  assert.deepEqual(check({[path]: page}), []);
  rejects({[path]: page.replace("<Button>", '<Button variant="unknown">')}, /panel.button.*|unknown/);
  assert.deepEqual(read(mockup), readFileSync(new URL("../../" + mockup, import.meta.url), "utf8"));
});

test("a planned replacement retains a resolvable predecessor without live consumers or a second renderer", () => {
  const path = catalog + "/catalog/core.json";
  const core = JSON.parse(read(path));
  const owner = core.entries.find(e => e.id === "core.tree");
  const retired = "core.tree-foot";
  owner.replaces = ["core.unknown"];
  rejects({[path]: JSON.stringify(core)}, /core.unknown/);
  owner.replaces = [retired];
  assert.deepEqual(check({[path]: JSON.stringify(core)}), []);
  const registration = {path:"specs/sample/design.json", design:{subjects:[{kind:"screen", id:"sample", entries:[retired]}]}};
  assert.match(check({[path]: JSON.stringify(core)}, [registration]).join("\n"), /core.tree-foot.*core.tree/);
  core.references.push({from:"core.drawer", to:retired});
  rejects({[path]: JSON.stringify(core)}, /core.tree-foot.*core.tree/);
  core.references.pop();
  core.entries = core.entries.filter(entry => entry.id !== retired);
  delete owner.replaces;
  rejects({[path]: JSON.stringify(core)}, /core.tree-foot/);
  const old = JSON.parse(read(inventory));
  old.entries.find(e => e.id === "panel.button").replaces = ["panel.dialog"];
  rejects({[inventory]: JSON.stringify(old)}, /panel.dialog/);
});
