import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { checkMockupIcons, productionMockupIcon } from "../../../scripts/sync-mockup-icons.mjs";

test("all standalone mockups use the production tree icons, without old redraws", () => {
  assert.deepEqual(checkMockupIcons(), []);
});

test("the nested Notes tree renders the generated icons, including in its phone drawer", () => {
  const file = new URL("../../../specs/084-notes-draft-published/mockup/index.html", import.meta.url);
  const html = readFileSync(file, "utf8");
  const tree = html.slice(html.indexOf("function node("), html.indexOf("function filterSections("));
  for (const [name, alias] of Object.entries({ chevron: "chevron", page: "note", sidebar: "panel", gear: "gear" })) {
    const icon = html.match(new RegExp(`^  ${alias}: ('<svg[^']*</svg>')`, "m"))?.[1];
    assert.ok(icon, `Missing generated ${alias} icon`);
    assert.equal(icon, productionMockupIcon(alias, icon, file.pathname));
    assert.ok(tree.includes(`I.${alias}`), `The nested tree still draws its own ${name} icon`);
  }
});

test("sync preserves SVG dimensions without mistaking stroke width or child geometry for icon size", () => {
  const old = '\'<svg class="ico" stroke-width="1.4"><rect width="12" height="10"/></svg>\'';
  assert.doesNotMatch(productionMockupIcon("note", old, "mockup.html"), /\s(?:width|height)=/);
  const sized = old.replace('class="ico"', 'class="ico" width="24" height="24"');
  assert.match(productionMockupIcon("note", sized, "mockup.html"), /width="24" height="24"/);
});
