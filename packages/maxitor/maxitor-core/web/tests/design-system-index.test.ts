// Exercise the same inventory and binding functions the catalog uses, without a Next server.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  catalog, families, findEntry, groups, isExampleId, lookup, matches, validateCatalog,
} from "../components/design-system/catalog.ts";
import { bindingFor, scenariosFor, statesFor, validState } from "../components/design-system/scenarios.ts";

const root = new URL("../../../../../", import.meta.url);

test("one entry per producer, with a working fragment, implementation and source evidence", () => {
  validateCatalog(catalog);
  assert.deepEqual(new Set(catalog.map(e => e.group)), new Set(Object.keys(groups)));
  const inventory = ["core", "panel", "diagrams"].flatMap(name =>
    JSON.parse(readFileSync(new URL("../components/design-system/catalog/" + name + ".json", import.meta.url), "utf8")).entries);
  assert.deepEqual(catalog.map(e => e.id), inventory.map(e => e.id));
  const sources = new Map<string, string>();
  for (const entry of catalog) {
    assert.equal(lookup(entry.anchor), entry);
    assert.ok(matches(entry, entry.name));
    assert.ok(matches(entry, entry.id.toUpperCase()));
    assert.equal(isExampleId(entry.exampleId), true);
    for (const source of entry.sources) {
      assert.match(source.path, /^packages\//);
      if (!sources.has(source.path)) sources.set(source.path, readFileSync(new URL(source.path, root), "utf8"));
      assert.ok(sources.get(source.path)!.length && source.symbols.length, source.path);
      for (const symbol of source.symbols) {
        assert.ok(sources.get(source.path)!.includes(symbol), `${entry.id} · ${source.path} has no ${symbol}`);
      }
    }
  }
  assert.equal(lookup("#page-controls/choice-filter"), findEntry("panel.choice-filter"));
  assert.equal(lookup("#placement")?.group, "placement");
  assert.equal(lookup("#missing"), undefined);
  for (const id of ["", "map", "panel.choice-filter/foo", "../core.tree", "panel%2echoice-filter", "toString"]) {
    assert.equal(isExampleId(id), false, id);
  }
});

test("inconsistent addresses, owners, variants and reference graphs are rejected", () => {
  const [a, b] = catalog;
  const add = (extra: object) => validateCatalog([...catalog, {...a, ...extra}]);
  assert.throws(() => add({}), /duplicate/i);
  assert.throws(() => add({id:"core.extra", anchor:"#frame/extra", exampleId:"core.extra", owner:"private"}), /owner/i);
  const replace = (extra: object) => validateCatalog([{...a,...extra}, ...catalog.slice(1)]);
  assert.throws(() => replace({variants:[]}), /variant/i);
  assert.throws(() => replace({sources:[]}), /source/i);
  assert.throws(() => replace({related:["missing"]}), /reference/i);
  assert.throws(() => replace({replaces:["missing"]}), /reference/i);
  assert.throws(() => validateCatalog([{...a,related:[b.id]},{...b,related:[a.id]},...catalog.slice(2)]), /cycle/i);
});

test("each declared example has a renderer and explicit usable states at both sizes", () => {
  for (const entry of catalog) {
    const binding = bindingFor(entry);
    assert.equal(binding.exampleId, entry.id);
    assert.ok(["frame","page","diagram","foundation"].includes(binding.renderer));
    assert.deepEqual(binding.variants, entry.variants);
    const cases = scenariosFor(entry);
    assert.deepEqual(cases.map(s => s.id), statesFor(entry));
    for (const size of ["desktop", "phone"]) assert.ok(cases.some(s => s.viewports.includes(size)), entry.id);
    for (const scenario of cases) {
      assert.ok(scenario.start && scenario.action && scenario.result);
      assert.ok(validState(entry, scenario.id));
    }
    assert.equal(validState(entry, "https://example.com/"), false);
  }
  assert.deepEqual(scenariosFor(findEntry("core.drawer")!).find(s => s.id === "drawer")?.viewports, ["phone"]);
  assert.ok(statesFor(findEntry("panel.choice-filter")!).includes("empty"));
});

test("the five panel families cannot hide a missing viewer-only variant", () => {
  assert.deepEqual(families.map(f => f.id), ["map","erd","use-cases","lifecycles","events"]);
  for (const family of families) {
    const entry = findEntry(family.entry)!;
    assert.ok(statesFor(entry).includes(family.id));
    for (const id of [family.entry,...family.controls, ...family.viewer ?? []]) {
      assert.equal(bindingFor(findEntry(id)!).renderer, "diagram");
    }
  }
  const viewer = findEntry("diagram.hidden-mark")!;
  assert.ok(statesFor(viewer).includes("viewer-map"));
  assert.ok(statesFor(viewer).includes("map"));
  assert.throws(() => validateCatalog(catalog.filter(e => e.id !== viewer.id)), /hidden-mark/);
  assert.throws(() => validateCatalog(catalog.map(e => e === viewer ? {...e,hosts:["panel"]} : e)), /viewer/);
});
