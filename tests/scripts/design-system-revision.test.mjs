import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";

import { reviewedRevisions, testedRevision } from "../../scripts/design-system/revision.mjs";

function checkout(t) {
  const root = mkdtempSync(join(tmpdir(), "design-revision-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  function write(path, value) {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), typeof value === "string" || Buffer.isBuffer(value) ? value : JSON.stringify(value));
  }

  const subject = {
    id: "account", kind: "screen", preview: ["preview.html", "frame.css"], scenarios: "cases.json",
    entries: ["menu"], variants: { menu: ["member"] }, implementation: ["TopRow.tsx"],
  };
  const design = { subjects: [subject] };
  const open = { id: "open", subject: "account", title: "Ada’s workspace", viewports: ["desktop", "phone"] };
  write(subject.scenarios, [open]);
  write("preview.html", "<main>Menu</main>");
  write("frame.css", "main { display: grid }");
  write("TopRow.tsx", "export const TopRow = () => <nav/>");

  const catalog = "packages/maxitor/maxitor-core/web/components/design-system/catalog";
  const menu = {
    id: "menu", name: "Account menu", variants: ["member", "administrator"],
    sources: [{ path: "TopRow.tsx", symbols: ["TopRow"] }, { path: "menu.css", symbols: [".menu"] }],
  };
  const tokens = { id: "ink", variants: ["normal"], sources: [{ path: "tokens.css", symbols: ["--ink"] }] };
  write(catalog + "/core.json", { entries: [menu], references: [{ from: "menu", to: "ink" }] });
  write(catalog + "/panel.json", { entries: [tokens] });
  write("menu.css", ".menu { color: var(--ink) }");
  write("tokens.css", ":root { --ink: black }");

  const pairs = stage => reviewedRevisions(root, design, stage);
  const revisions = stage => pairs(stage).map(pair => pair.revision);
  return { root, write, subject, design, open, catalog, menu, pairs, revisions };
}

test("pair identities and SHA-256 digests are independent of checkout, object and set order", t => {
  const a = checkout(t);
  const b = checkout(t);
  a.open.person = { name: "Ada", team: "Orchard" };
  const closed = { ...a.open, id: "closed" };
  a.write("cases.json", [a.open, closed]);
  b.write("cases.json", [closed, {
    viewports: ["phone", "desktop"], person: { team: "Orchard", name: "Ada" }, title: b.open.title, id: "open", subject: "account",
  }]);
  b.subject.preview.reverse();
  b.menu.sources.reverse();
  b.write(b.catalog + "/core.json", { references: [{ to: "ink", from: "menu" }], entries: [b.menu] });
  a.subject.variants.menu.push("administrator");
  b.subject.variants.menu.unshift("administrator");
  const actual = a.pairs();
  assert.deepEqual(actual, b.pairs());
  assert.equal(new Set(actual.map(pair => pair.revision)).size, 4);
  b.subject.kind = "component";
  assert.notEqual(b.revisions()[0], actual[0].revision);
  for (const pair of actual) assert.match(pair.revision, /^[a-f0-9]{64}$/);
  assert.deepEqual(actual.map(({ revision, ...key }) => key), ["closed", "open"].flatMap(stateId =>
    ["desktop", "phone"].map(viewport => ({ subject: "account", stage: "screen", stateId, viewport }))));
});

test("adding a phone case in standalone HTML preserves the desktop approval and isolates phone overrides", t => {
  const { write, subject, open, pairs } = checkout(t);
  subject.scenarios = "preview.html";
  const render = (cases, heading = "Accounts") => write("preview.html",
    `<h1>${heading}</h1><script id="design-scenarios" type="application/json">${JSON.stringify(cases)}</script>`);
  render([{ ...open, viewports: ["desktop"] }]);
  const [desktop] = pairs();
  const drawer = { ...open, id: "drawer", viewports: ["phone"] };
  render([drawer, open]);
  const [added, same, phone] = pairs();
  assert.deepEqual(same, desktop);
  assert.deepEqual([added.stateId, added.viewport], ["drawer", "phone"]);
  open.byViewport = { phone: { title: "Account sheet" } };
  render([drawer, open]);
  const changed = pairs();
  assert.deepEqual(changed.slice(0, 2), [added, desktop]);
  assert.notEqual(changed[2].revision, phone.revision);
  render([drawer, open], "Organizations");
  pairs().forEach((pair, index) => assert.notEqual(pair.revision, changed[index].revision));
});

test("shared visual changes reach every dependent pair through imports and declared asset dependencies", t => {
  const { write, design, revisions } = checkout(t);
  write("frame.css", '@import "./shared/theme.css";');
  write("shared/theme.css", '@import "../frame.css";');
  design.dependencies = { "shared/theme.css": ["assets/icon.svg"], "assets/icon.svg": ["assets/pixel.png"] };
  write("assets/icon.svg", "<svg/>");
  write("assets/pixel.png", Buffer.from([255]));
  const before = revisions();
  write("assets/pixel.png", Buffer.from([254]));
  revisions().forEach((value, index) => assert.notEqual(value, before[index]));
});

test("a viewport's own preview changes only that pair, even when the file contents are unchanged after a rename", t => {
  const { write, open, revisions } = checkout(t);
  write("phone.css", "nav { display: flex }");
  write("mobile.css", "nav { display: flex }");
  const render = path => write("cases.json", [{ ...open, byViewport: { phone: { preview: [path] } } }]);
  render("phone.css");
  const initial = revisions();
  render("mobile.css");
  const renamed = revisions();
  assert.equal(renamed[0], initial[0]);
  assert.notEqual(renamed[1], initial[1]);
  write("mobile.css", "nav { display: none }");
  assert.notEqual(revisions()[1], renamed[1]);
});

test("shared preview code can dispatch to separate subjects without hashing every route and the installed build tool", t => {
  const { write, design, subject, open, revisions } = checkout(t);
  const catalog = { ...subject, id: "catalog", preview: ["preview.html", "catalog.tsx"] };
  design.subjects.push(catalog);
  write("cases.json", [open, { ...open, subject: catalog.id }]);
  write("preview.html", '<script type="module" src="./start.ts"></script>');
  write("start.ts", 'import "./node_modules/preview/run.js"; import cases from "./cases.json"; import "./catalog";');
  write("catalog.tsx", 'export const icon = new URL("./icon.svg", import.meta.url);');
  write("icon.svg", "<svg/>");
  const original = revisions();
  write("icon.svg", "<svg><path/></svg>");
  const changed = revisions();
  assert.deepEqual(changed.slice(0, 2), original.slice(0, 2));
  assert.notEqual(changed[2], original[2]);
  assert.notEqual(changed[3], original[3]);
  write("cases.json", [open, { ...open, subject: catalog.id, title: "Catalog" }]);
  assert.deepEqual(revisions().slice(0, 2), original.slice(0, 2));
});

test("a case consumes only its selected entries, variants and transitive catalog sources", t => {
  const { write, subject, open, menu, catalog, revisions } = checkout(t);
  subject.preview.push("catalog.ts");
  write("catalog.ts", `import inventory from "./${catalog}/core.json";`);
  write("cases.json", [{ ...open, byViewport: { phone: { entries: [] } } }]);
  const initial = revisions();
  menu.variants.push("guest");
  write(catalog + "/core.json", {
    entries: [menu, { id: "unused", sources: [{ path: "elsewhere.css" }] }], references: [{ from: "menu", to: "ink" }],
  });
  assert.deepEqual(revisions(), initial);
  write("tokens.css", ":root { --ink: navy }");
  const changed = revisions();
  assert.notEqual(changed[0], initial[0]);
  assert.equal(changed[1], initial[1]);
  write("cases.json", [{ ...open, variants: { menu: ["administrator"] }, byViewport: { phone: { entries: [] } } }]);
  assert.notEqual(revisions()[0], changed[0]);
  assert.equal(revisions()[1], changed[1]);
});

test("isolated component approval survives the addition of the producer and its binding", t => {
  const { write, subject, revisions } = checkout(t);
  subject.kind = "component";
  subject.implementation = ["Candidate.tsx"];
  subject.bindings = ["Example.tsx"];
  const before = revisions();
  write("Candidate.tsx", "export const Candidate = () => <button/>");
  write("Example.tsx", "export const Example = () => <Candidate/>");
  assert.deepEqual(revisions(), before);
  write("frame.css", "button { display: none }");
  assert.notDeepEqual(revisions(), before);
});

test("running acceptance tracks shared and phone-only implementation independently of the approved mockup", t => {
  const { write, open, revisions } = checkout(t);
  write("cases.json", [{ ...open, byViewport: { phone: { implementation: ["Sheet.tsx"] } } }]);
  write("Sheet.tsx", "export const Sheet = () => <aside/>");
  const approved = revisions();
  const running = revisions("running");
  assert.notEqual(approved[0], running[0]);
  write("Sheet.tsx", "export const Sheet = () => <dialog/>");
  const changed = revisions("running");
  assert.equal(changed[0], running[0]);
  assert.notEqual(changed[1], running[1]);
  write("TopRow.tsx", "export const TopRow = () => <nav>Design system</nav>");
  revisions("running").forEach((value, index) => assert.notEqual(value, changed[index]));
  assert.deepEqual(revisions(), approved);
});

test("unrelated prose, decisions, timestamps, version metadata and commit IDs do not change the design", t => {
  const { write, subject, open, revisions } = checkout(t);
  const approved = revisions();
  const running = revisions("running");
  write("spec.md", "## Design approval\n\nPending");
  write("version.toml", 'version = "1.0.1"');
  write("verification.md", "Log");
  Object.assign(subject, { date: "2026-01-01", decision: "pending", commit: "a1b2c3", version: "1.0.1" });
  write("cases.json", [{ ...open, timestamp: 100, commit: "d4e5f6", decision: "declined", date: "2026-01-02" }]);
  assert.deepEqual(revisions(), approved);
  assert.deepEqual(revisions("running"), running);
});

test("unreadable inputs, repository escapes, unknown variants and ambiguous pairs fail explicitly", t => {
  const { root, write, subject, open, pairs } = checkout(t);
  write("cases.json", [open, open]);
  assert.throws(() => pairs(), /duplicate.*open/i);
  write("cases.json", [open]);
  subject.variants.menu = ["missing"];
  assert.throws(() => pairs(), /menu.*missing/i);
  subject.variants.menu = ["member"];
  symlinkSync(import.meta.filename, join(root, "outside"));
  for (const path of ["missing.css", "../elsewhere", "/etc/hosts", "outside"]) {
    subject.preview = [path];
    assert.throws(() => pairs(), error => error.message.includes(path));
  }
});

test("test evidence covers the exact command, sources, binding, fixtures, tests and local dependencies", t => {
  const { root, write, subject, revisions } = checkout(t);
  subject.bindings = ["binding.ts"];
  subject.fixtures = ["fixture.json"];
  const command = "node --test menu.test.mjs";
  const second = "node --test --watch menu.test.mjs";
  subject.tests = [command, second].map(command => ({ command, paths: ["menu.test.mjs"] }));
  write("binding.ts", 'export { example } from "./example";');
  write("example.ts", 'import "./shared.ts";');
  write("shared.ts", "export {}");
  write("fixture.json", { user: "Ada" });
  write("menu.test.mjs", "export {}");
  const digest = () => testedRevision(root, subject, command);
  const approved = revisions();
  const initial = digest();
  assert.match(initial, /^[a-f0-9]{64}$/);
  assert.notEqual(testedRevision(root, subject, second), initial);
  assert.notEqual(testedRevision(root, { ...subject, id: "other" }, command), initial);
  assert.throws(() => testedRevision(root, subject, "unknown"), /unknown/);
  write("verification.md", "passed");
  subject.result = "failed";
  subject.tests[1].paths.push("not-run.mjs");
  assert.equal(digest(), initial);
  assert.throws(() => testedRevision(root, subject, second), /not-run.mjs/);
  for (const path of ["TopRow.tsx", "shared.ts", "fixture.json", "menu.test.mjs", "binding.ts"]) {
    const before = digest();
    write(path, "changed");
    assert.notEqual(digest(), before, path);
  }
  assert.deepEqual(revisions(), approved);
});
