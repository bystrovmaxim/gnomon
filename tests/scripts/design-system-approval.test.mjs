// Only disposable data carries simulated decisions. The checker must leave every input untouched.
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";

import { checkApproval } from "../../scripts/design-system/approval.mjs";
import { reviewedRevisions, testedRevision } from "../../scripts/design-system/revision.mjs";

const catalog = "packages/maxitor/maxitor-core/web/components/design-system";
const feature = "specs/owner";
const guide = "docs/design-system/page-controls.md";
const suite = "packages/maxitor-panel/tests/range.test.ts";
const command = "node --experimental-strip-types --test " + suite;
const componentId = "panel.range";
const approved = pair => ({...pair, decision: "approved", date: "2026-02-28"});
const section = (name, rows) => "## " + name + "\n\n```json\n" + JSON.stringify(rows) + "\n```\n";

function checkout(t, folder = feature) {
  const root = mkdtempSync(join(tmpdir(), "design-approval-"));
  t.after(() => rmSync(root, {recursive: true, force: true}));
  const read = path => readFileSync(join(root, path), "utf8");
  function write(path, data) {
    mkdirSync(dirname(join(root, path)), {recursive: true});
    writeFileSync(join(root, path), typeof data === "string" ? data : JSON.stringify(data));
  }

  const component = {
    id: "range", kind: "component", provides: [{entry: componentId}], entries: [], usage: [guide],
    preview: ["candidate.html", "shared.css"], scenarios: "cases.json",
    implementation: ["packages/maxitor-panel/src/Range.tsx"], bindings: [catalog + "/RangeExample.tsx"],
    fixtures: [catalog + "/people.json"], tests: [{command, paths: [suite]}],
  };
  const screen = id => ({
    id, kind: "screen", entries: [componentId], variants: {[componentId]: ["fill"]}, proposals: ["range"],
    preview: [id + ".html", "shared.css"], scenarios: "cases.json", implementation: [id + ".tsx"],
  });
  const queue = screen("queue"), roster = screen("roster");
  const design = {subjects: [component, queue, roster]};
  const cases = design.subjects.map(({id}) => ({subject: id, id: "open", viewports: ["desktop", "phone"]}));
  write("cases.json", cases);
  write("shared.css", "button { color: blue }");
  for (const subject of design.subjects) {
    write(subject.preview[0], "<main>" + subject.id + "</main>");
    write(subject.implementation[0], "export const Range = () => <button>Fill</button>");
  }
  write(component.bindings[0], 'import { Range } from "@maxitor/panel"; export const Example = () => <Range/>;');
  write(component.fixtures[0], {person: "Mina"});
  write(suite, 'import {test} from "node:test"; test("fill", () => {});');
  write(guide, "### [Range](http://localhost:3000/design-system#page-controls/range) · `panel.range`\n\nFill selected rows.");
  write(catalog + "/catalog/panel.json", {entries: [{
    id: componentId, name: "Range", group: "page-controls", sources: [{path: component.implementation[0], symbols: ["Range"]}],
    variants: ["fill", "undo"], states: ["open"],
  }]});

  const spec = folder + "/spec.md", evidence = folder + "/verification.md";
  const pairs = () => reviewedRevisions(root, design);
  const decisions = rows => write(spec, section("Design approval", rows));
  const results = rows => write(evidence, section("Test evidence", rows));
  const passed = (subject = component, cmd = command) => ({
    subject: subject.id, command: cmd, result: "passed", testedRevision: testedRevision(root, subject, cmd),
  });
  const check = (affected = design.subjects.map(s => s.id), regression = []) =>
    checkApproval(root, {path: folder + "/design.json", design, baseDesign: null, affected, regression});
  decisions(pairs().map(approved));
  results([passed()]);
  return {root, read, write, spec, evidence, component, queue, roster, design, cases, pairs, decisions, results, passed, check};
}

function rejects(result, ...terms) {
  const report = result.problems.join("\n");
  assert.ok(result.problems.length, "invalid review passed");
  for (const term of terms) assert.match(report, term);
}

test("two consuming screens have independent decisions and share one verified producer", t => {
  const {check, pairs, read, spec, evidence, decisions} = checkout(t);
  const before = [read(spec), read(evidence)];
  assert.deepEqual(check(), {problems: [], pairs: pairs()});
  assert.deepEqual([read(spec), read(evidence)], before);
  decisions(pairs().filter(p => p.subject !== "roster").map(approved));
  assert.deepEqual(check(["queue"]).problems, []);
  rejects(check(["roster"]), /roster/, /phone/, /desktop/);
  decisions(pairs().filter(p => p.stage === "screen").map(approved));
  rejects(check(["queue"]), /range/, /component/);
});

test("current decision requires complete, unique approval at the exact revision", t => {
  const {pairs, decisions, check} = checkout(t);
  const [first, ...others] = pairs().map(approved);
  const bad = (...records) => {
    decisions([...others, ...records]);
    rejects(check(), /spec\.md/, /queue/, /open/, /desktop/);
  };
  bad();
  for (const decision of ["declined", "pending", "superseded"]) bad({...first, decision});
  for (const date of ["2026-02-30", "yesterday", undefined]) bad({...first, date});
  bad({...first, revision: "0".repeat(64)});
  bad(first, first);
  bad(first, {...first, decision: "declined"});
  for (const [field, value] of Object.entries({stage: "running", viewport: "tablet", stateId: "unused", subject: "erased"})) {
    decisions([first, ...others, {...first, [field]: value}]);
    rejects(check(), /spec\.md/, new RegExp(value));
  }
});

test("an earlier review, an invalid section or a ready flag cannot supply current decisions", t => {
  const {check, read, write, spec, component} = checkout(t);
  component.ready = true;
  const current = read(spec);
  const old = current.replace("## Design approval", "## Superseded decisions");
  write(spec, old + "\n" + current + "\n## Notes\n\nOther prose");
  assert.deepEqual(check().problems, []);
  for (const broken of [old, current + current, current.replace("[{", "[!"), section("Design approval", {})]) {
    write(spec, broken);
    rejects(check(), /spec\.md/);
  }
  write(spec, section("Design approval", []) + old);
  rejects(check(), /range/, /component/);
});

test("phone-only additions preserve desktop approval, shared inputs reopen each dependent pair", t => {
  const {pairs, check, cases, write, decisions} = checkout(t);
  const original = pairs();
  cases.push({subject: "roster", id: "drawer", viewports: ["phone"]});
  write("cases.json", cases);
  const result = check();
  assert.equal(result.problems.length, 1);
  rejects(result, /roster/, /drawer/, /phone/);
  assert.deepEqual(result.pairs.filter(p => p.stateId === "open"), original);
  decisions(result.pairs.map(approved));
  assert.deepEqual(check().problems, []);
  write("shared.css", "button { color: green }");
  const changed = check();
  assert.equal(changed.problems.length, changed.pairs.length);
  rejects(changed, /range/, /queue/, /roster/, /drawer/);
});

test("the catalog needs running acceptance as well as a mockup decision", t => {
  const {root, design, pairs, check, decisions, write} = checkout(t, "specs/097-maxitor-design-system");
  const mockup = pairs(), running = reviewedRevisions(root, design, "running");
  rejects(check(), /running/, /queue/, /roster/);
  decisions([...mockup, ...running].map(approved));
  assert.deepEqual(check().problems, []);
  write("queue.tsx", "export const Queue = () => <main/>;");
  const stale = check(["queue"]);
  rejects(stale, /running/, /queue/);
  assert.equal(stale.problems.length, 2);
  assert.deepEqual(pairs(), mockup);
});

test("first use checks actual entry and variant dependencies, including viewport-specific uses", t => {
  const {check, component, queue, cases, write, pairs, decisions} = checkout(t);
  queue.proposals = [];
  rejects(check(["queue"]), /queue/, /range/, /proposal/i);
  component.provides[0].variants = ["undo"];
  assert.deepEqual(check(["queue"]).problems, []);
  cases[1].byViewport = {phone: {variants: {[componentId]: ["undo"]}}};
  write("cases.json", cases);
  decisions(pairs().map(approved));
  rejects(check(["queue"]), /queue/, /range/, /proposal/i);
  queue.proposals = ["missing"];
  rejects(check(["queue"]), /missing/);
  queue.proposals = ["roster"];
  rejects(check(["queue"]), /roster/, /component/);
  queue.proposals = ["range"];
  assert.deepEqual(check(["queue"]).problems, []);
});

test("approval alone cannot admit missing production code, a dead example, usage or suite", t => {
  const {root, check, component, read, write} = checkout(t);
  component.ready = true;
  for (const field of ["provides", "bindings", "implementation", "tests", "usage"]) {
    const saved = component[field];
    component[field] = [];
    rejects(check(["range"]), /range/, new RegExp(field, "i"));
    component[field] = saved;
  }
  for (const file of [guide, component.bindings[0], component.implementation[0], component.fixtures[0], suite]) {
    const saved = read(file);
    rmSync(join(root, file));
    rejects(check(["range"]), new RegExp(file));
    write(file, saved);
  }
  const example = component.bindings[0], saved = read(example);
  write(example, "export const Example = () => null;");
  rejects(check(["range"]), /binding/i, /panel\.range/);
  write(example, saved);
  write(guide, "A different control");
  rejects(check(["range"]), /usage|guide/i, /panel\.range/);
});

test("source, example, fixture and test changes invalidate evidence independently of the preview", t => {
  const {check, component, pairs, read, write, passed, results} = checkout(t);
  const original = pairs().filter(p => p.stage === "component");
  for (const file of [...component.implementation, ...component.bindings, ...component.fixtures, suite]) {
    write(file, read(file) + "\n");
    const result = check(["range"]);
    assert.deepEqual(result.pairs, original);
    rejects(result, /verification\.md/, /range/, /range\.test\.ts/, new RegExp(passed().testedRevision));
    results([passed()]);
    assert.deepEqual(check(["range"]).problems, []);
  }
});

test("each required command needs one passing current result from the producer suite", t => {
  const {check, component, results, passed, write} = checkout(t);
  const path = "packages/maxitor-panel/tests/undo.test.ts";
  const second = "node --test " + path;
  component.tests.push({command: second, paths: [path]});
  write(path, 'import "./undo.css"');
  write("packages/maxitor-panel/tests/undo.css", "button {}");
  const success = passed(component, second), failed = {...success, result: "failed"};
  for (const records of [[], [failed], [success, failed], [success, success], [{...success, command}]]) {
    results([passed(), ...records]);
    rejects(check(["queue"]), /verification\.md/, /undo\.test\.ts/);
  }
  results([passed(), success]);
  assert.deepEqual(check().problems, []);
  write("packages/maxitor-panel/tests/undo.css", "button { color: red }");
  const stale = check(["queue"]);
  assert.equal(stale.problems.length, 1);
  rejects(stale, /undo\.test\.ts/);
  for (const cmd of ["echo " + path, "node --test bogus.test.ts"]) {
    component.tests[1].command = cmd;
    results([passed(), passed(component, cmd)]);
    rejects(check(), /command|suite/i, /undo\.test\.ts/);
  }
});

test("an implementation-only screen change needs fresh evidence for that screen", t => {
  const {check, queue, component, results, passed, write} = checkout(t);
  const entrypoint = "packages/maxitor/maxitor-core/web/scripts/check-core.mjs";
  const cmd = "node " + entrypoint + " --design-system";
  queue.bindings = component.bindings;
  queue.fixtures = component.fixtures;
  queue.tests = [{command: cmd, paths: [entrypoint]}];
  write(entrypoint, 'import "./design-system-placement.mjs";');
  write(dirname(entrypoint) + "/design-system-placement.mjs", "export {};");
  const run = () => check(["queue"], ["queue"]);
  rejects(run(), /verification\.md/, /queue/, /check-core/);
  results([passed(), passed(queue, cmd)]);
  assert.deepEqual(run().problems, []);
  write("queue.tsx", "export const Queue = () => <main/>;");
  rejects(run(), /verification\.md/, /queue/, /check-core/);
  assert.deepEqual(check(["roster"]).problems, []);
});

test("erased subjects and evidence cannot disappear behind unaffected records", t => {
  const {root, check, design, read, write, evidence, pairs, decisions} = checkout(t);
  const old = read(evidence);
  rmSync(join(root, evidence));
  rejects(check(["queue"]), /verification\.md/);
  write(evidence, old + old);
  rejects(check(["queue"]), /verification\.md/);
  write(evidence, old);
  const baseDesign = structuredClone(design);
  design.subjects.pop();
  rejects(check(["roster"]), /unclaimed case roster\/open/);
  write("cases.json", JSON.parse(read("cases.json")).filter(row => row.subject !== "roster"));
  decisions(pairs().map(approved));
  rejects(checkApproval(root, {
    path: feature + "/design.json", design, baseDesign, affected: ["roster"], regression: [],
  }), /roster/, /subject/);
});

test("producer commands can target a test glob or a package script, never an arbitrary success", t => {
  const {component, write, check, results, passed} = checkout(t);
  const pkg = "packages/maxitor-panel/package.json";
  write(pkg, {scripts: {test: "vitest run"}});
  for (const cmd of ["node --test packages/maxitor-panel/tests/*.test.ts", "npm --prefix packages/maxitor-panel test"]) {
    component.tests[0].command = cmd;
    results([passed(component, cmd)]);
    assert.deepEqual(check().problems, []);
  }
  write(pkg, {scripts: {test: "echo test"}});
  rejects(check(), /command|suite/i);
});

test("a phone override cannot reactivate a retired entry after the desktop has migrated", t => {
  const {check, read, write, cases, pairs, decisions} = checkout(t);
  const path = catalog + "/catalog/panel.json";
  const {entries} = JSON.parse(read(path));
  const retired = "panel.legacy";
  write(path, {entries: [{...entries[0], replaces: [retired]}, {...entries[0], id: retired}]});
  cases[1].byViewport = {phone: {entries: [retired]}};
  write("cases.json", cases);
  decisions(pairs().map(approved));
  assert.deepEqual(check(["roster"]).problems, []);
  rejects(check(["queue"]), /queue/, /panel\.legacy/, /panel\.range/);
});
