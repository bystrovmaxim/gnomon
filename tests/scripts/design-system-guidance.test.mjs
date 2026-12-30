import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync, statSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { catalog, groups } from "../../packages/maxitor/maxitor-core/web/components/design-system/catalog.ts";
import { statesFor } from "../../packages/maxitor/maxitor-core/web/components/design-system/scenarios.ts";

const root = fileURLToPath(new URL("../../", import.meta.url));
const read = path => readFileSync(join(root, path), "utf8");
const guide = "docs/design-system/review.md";
const folder = dirname(guide);
const home = join(folder, "README.md");
const integrations = [".claude", ".cursor", ".dsh"];
const skills = ["maxitor-ui-author", "maxitor-ui-review"];

function links(path, text = read(path)) {
  return [...text.matchAll(/\]\(((?:[^()\n]|\([^()\n]*\))+)\)/g)].map(([, target]) => {
    if (/^https?:/.test(target)) return target;
    const [file] = decodeURIComponent(target).split("#");
    const full = file ? resolve(root, dirname(path), file) : join(root, path);
    const info = statSync(full, {throwIfNoEntry: false});
    assert.ok(info?.isFile() || info?.isDirectory(), path + " links to " + target);
    return relative(root, full);
  });
}

test("contributors and plugin authors can reach both catalog origins and the shared review guide", () => {
  const destinations = links(home);
  for (const port of [3000, 3123]) assert.ok(destinations.includes("http://localhost:" + port + "/design-system"));
  assert.match(read(home), /account menu|avatar/i);
  assert.ok(destinations.includes(guide));
  for (const path of ["docs/README.md", "docs/plugins/tutorial/index.md"]) {
    assert.ok(links(path).includes(home), path);
  }
  for (const path of ["docs/plugins/tutorial/08-the-page.md", "docs/plugins/tutorial/13-tests.md"]) {
    assert.ok(links(path).some(target => target.startsWith(folder + "/")), path);
  }
});

test("each catalog entry links its live example, supported starting states and production sources", () => {
  for (const group of Object.keys(groups)) {
    const path = join(folder, group + ".md");
    assert.ok(links(home).includes(path), path);
    const sections = read(path).split(/^### /m).slice(1);
    const entries = catalog.filter(entry => entry.group === group);
    for (const entry of entries) {
      const blocks = sections.filter(block => block.split("\n")[0].includes("`" + entry.id + "`"));
      assert.equal(blocks.length, 1, entry.id);
      const urls = links(path, blocks[0]);
      assert.ok(urls.includes("http://localhost:3000/design-system" + entry.anchor), entry.id + " example");
      for (const {path: source} of entry.sources) assert.ok(urls.includes(source), entry.id + " → " + source);
      for (const state of statesFor(entry)) assert.ok(blocks[0].includes("`" + state + "`"), entry.id + " → " + state);
    }
  }
});

test("all project skill loaders discover the same design, implementation and review routes", () => {
  for (const name of skills) {
    const copies = integrations.map(integration => {
      const path = integration + "/skills/" + name + "/SKILL.md";
      const text = read(path);
      const header = text.match(/^---\n([\s\S]+?)\n---\n/)[1];
      assert.equal(header.match(/^name: (.*)$/m)[1], name);
      assert.doesNotMatch(header, /disable-model-invocation:\s*true/);
      const description = header.match(/^description: (.*)$/m)[1];
      for (const intent of name.endsWith("author") ? [/design/i, /mockup/i, /implement/i] : [/review/i, /screen/i, /code/i]) {
        assert.match(description, intent, path);
      }
      const targets = links(path);
      assert.ok(targets.includes(guide) && targets.includes(home), path);
      assert.match(text, /approval/i);
      return text;
    });
    assert.equal(new Set(copies).size, 1, name + " guidance diverged");
  }
  for (const path of ["AGENTS.md", ".cursor/rules/spec-kit.mdc"]) {
    const text = read(path);
    for (const pointer of [guide, ...skills]) assert.ok(text.includes(pointer), path + " needs " + pointer);
    if (path.endsWith(".mdc")) assert.match(text, /^alwaysApply: true$/m);
  }
});

test("the guide covers the full workflow and future plugin reviews with the current shared principle", () => {
  const text = read(guide);
  links(guide);
  for (const stage of ["specify","clarify","plan","tasks","checklist","analyze","implement","converge"]) {
    assert.ok(text.includes("/speckit-" + stage), stage);
  }
  for (const issue of [144, 22, 77, 148]) assert.ok(text.includes("#" + issue), "#" + issue);
  assert.match(read(".specify/memory/constitution.md"), /^72\. \*\*Reuse a shared control/m);
  assert.match(text, /(?:rule|principle) 72/i);
});

test("Spec Kit resolves the UI additions and removing them recovers the stock non-UI path", () => {
  for (const phase of ["spec","plan","tasks"]) {
    const id = phase + "-template";
    const template = JSON.parse(execFileSync("bash", [".specify/scripts/bash/resolve-template.sh", id, "--json"],
      {cwd:root, encoding:"utf8"})).TEMPLATE_CONTENT;
    const block = /<!-- UI work only\n[\s\S]*?-->\n\n/;
    const addition = template.match(block)?.[0];
    assert.ok(addition?.includes(guide), phase + " missing guidance");
    assert.equal(template.replace(block, ""), read(".specify/templates/" + id + ".md"), phase);
  }
});
