// packages/maxitor/maxitor-core/web/tests/plugin-requirements.test.ts
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { requirementText, requirementRefusal } from "../lib/pluginRequirements.ts";

const base = { extension: "probe", version: ">=1.0,<2" };

test("each active version and missing release is named", () => {
  assert.equal(requirementText({...base, installed_version: null,status:"extension_missing"}),"Requires probe >=1.0,<2, missing");
  assert.equal(requirementText({...base, installed_version:"2.0.0",status:"extension_range"}),"Requires probe >=1.0,<2, installed 2.0.0");
  assert.equal(requirementText({...base, installed_version:"1.1.0",status:"compatible"}),"Requires probe >=1.0,<2, installed 1.1.0");
  assert.equal(requirementRefusal({extension:"probe", range:null, inventory:"selected"}),"Cannot verify the selected release of probe.");
  assert.equal(requirementRefusal({extension:"probe", range:base.version, installed_version:"2.0.0", inventory:"selected"}),"Requires probe >=1.0,<2, selected 2.0.0");
});

test("cards, details and confirmation share a read-only requirement list", () => {
  const source = readFileSync(new URL("../components/PluginsPage.tsx",import.meta.url),"utf8");
  assert.match(source, /<ExtensionRequirements requirements=\{c\.extension_requirements\}/);
  assert.match(source, /<ExtensionRequirements requirements=\{row\.extension_requirements\}/);
  for (const name of ["d", "details"]) assert.ok(source.includes(`<PluginOverview details={${name}}`));
  const overview = source.split("function PluginOverview(")[1].split("function DetailsPanel(")[0];
  assert.match(overview, /<ExtensionRequirements requirements=\{d\.extension_requirements\}/);
  assert.doesNotMatch(source,/installExtension|setupExtension|Install extension|\/extensions\//);
  assert.match(source,/if \(!requirements.length\) return null/);
});
