import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, renameSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { discover } from "../../scripts/design-system/changes.mjs";
import { reviewedRevisions, testedRevision } from "../../scripts/design-system/revision.mjs";
import { copyDesignSources } from "./fixtures/design-sources.mjs";

const project = fileURLToPath(new URL("../../", import.meta.url));
const dir = "specs/001-owner";
const manifest = dir + "/design.json";
const view = dir + "/mockup/owner page.html";
const page = "packages/sample/web/app/page.tsx";
const cases = dir + "/mockup/cases.json";
const command = "node --test tests/owner.test.mjs";

function checkout(t, full = false) {
  const root = mkdtempSync(join(tmpdir(), "design-cli-"));
  t.after(() => rmSync(root, {recursive:true, force:true}));
  const git = (...args) => execFileSync("git", args, {cwd:root, encoding:"utf8"}).trim();
  const write = (path, data) => {
    mkdirSync(dirname(join(root, path)), {recursive:true});
    writeFileSync(join(root, path), typeof data === "string" ? data : JSON.stringify(data));
  };
  git("init", "--quiet", "-b", "base");
  git("config", "user.email", "tests@example.org");
  git("config", "user.name", "Tests");
  git("config", "commit.gpgsign", "false");
  if (full) {
    copyDesignSources(root);
    for (const path of ["AGENTS.md", ".cursor/rules/spec-kit.mdc", ".specify/templates/overrides",
      ...[".claude", ".cursor", ".dsh"].flatMap(app => ["author","review"].map(role => app + "/skills/maxitor-ui-" + role))]) {
      cpSync(join(project, path), join(root, path), {recursive:true});
    }
  }
  write("specs/old/mockup/index.html", "<main>Historical</main>");
  const subject = {id:"owner", kind:"screen", preview:[view], scenarios:cases,
    implementation:[page], bindings:[page], tests:[{command, paths:["tests/owner.test.mjs"]}]};
  const design = {subjects:[subject]};
  write(manifest, design);
  write(cases, [{subject:"owner", id:"empty", viewports:["desktop"]}]);
  write(view, "<link href='./style.css'>");
  write(dir + "/mockup/style.css", "main{color:navy}");
  write(page, 'import "./row";');
  write(dirname(page) + "/row.tsx", "export const Row = () => null");
  write("tests/owner.test.mjs", 'import "./payload.mjs";');
  write("tests/payload.mjs", "export const sample = {}");
  function record(path, heading, entries) {
    write(dir + "/" + path, "## " + heading + "\n\n```json\n" + JSON.stringify(entries) + "\n```\n");
  }
  record("spec.md", "Design approval", reviewedRevisions(root,design).map(pair =>
    ({...pair, decision:"approved",date:"2026-12-30"})));
  record("verification.md", "Test evidence", [{subject:subject.id, command, result:"passed",
    testedRevision:testedRevision(root,subject,command)}]);
  git("add", ".");
  git("commit", "-qm", "Initial design");
  git("switch", "-qc", "feature");
  const check = () => discover(root, "base");
  const cli = (...args) => {
    const {status, stdout, stderr} = spawnSync(process.execPath, [resolve(project,"scripts/check-design-system.mjs"), ...args],
      {cwd:root, encoding:"utf8"});
    return {status, stdout, stderr};
  };
  return {root, git, write, design, check, cli};
}

test("untracked, staged and unstaged UI edits are checked against the merge base", t => {
  const {git, write, check} = checkout(t);
  const old = git("rev-parse","HEAD");
  git("switch","-q","base");
  write("specs/next/mockup/other.html","upstream only");
  git("add",".");
  git("commit","-qm","Advance the base");
  git("switch","-q","feature");
  write("README.md", "prose");
  write(".specify/feature.json", "{}");
  write(dir + "/mockup/unregistered.html", "<main/>");
  write(page, 'import "./row"; export const Screen = 1;');
  write(dir + "/mockup/style.css","main{color:green}");
  git("add", dir + "/mockup/style.css");
  const state = check();
  assert.equal(state.base, old);
  assert.deepEqual(state.registrations[0].regression, ["owner"]);
  assert.ok(state.changed.includes(page));
  assert.ok(state.changed.includes(dir + "/mockup/style.css"));
  assert.ok(!state.changed.includes(".specify/feature.json"));
  assert.equal(state.problems.length, 1);
  assert.match(state.problems[0], /unregistered.html.*design.json/);
});

test("a renamed preview, deleted registration, removed subject or case cannot disappear", t => {
  const {root, git, write, check} = checkout(t);
  renameSync(join(root,view),join(root,dir,"mockup/other.html"));
  assert.match(check().problems.join("\n"),/owner page.html/);
  git("restore",view);
  write(cases, [{subject:"owner",id:"new",viewports:["phone"]}]);
  assert.match(check().problems.join("\n"),/owner.*empty.*desktop/);
  git("restore",cases);
  write(manifest, {subjects:[]});
  assert.match(check().problems.join("\n"),/owner.*removed|removed.*owner/i);
  git("rm","-qf",manifest);
  assert.match(check().problems.join("\n"),/design.json.*removed/i);
});

test("an unreadable or escaping mapping fails closed, and approved prose is unrelated", t => {
  const {root, write, check} = checkout(t);
  write("docs/page.md", "New prose");
  assert.deepEqual(check().registrations[0].affected, []);
  write("tests/payload.mjs","export const sample = 2;");
  assert.deepEqual(check().registrations[0].regression, ["owner"]);
  rmSync(join(root,manifest));
  symlinkSync("../missing",join(root,manifest));
  assert.match(check().problems.join("\n"),/design.json.*(file|read)/i);
});

test("a new preview cannot hide production work or bypass tests in a phone override", t => {
  const {write, check} = checkout(t);
  const path = "specs/002-team";
  const source = path + "/mockup/cases.json";
  const preview = path + "/mockup/index.html";
  const phone = "packages/sample/web/app/team.tsx";
  write(preview, "<main>Teams</main>");
  write(path + "/design.json", {subjects:[
    {id:"team", kind:"screen", preview:[preview], scenarios:source, ready:true}
  ]});
  write(source, [{subject:"team", id:"drawer", viewports:["phone"]}]);
  assert.deepEqual(check().problems, []);
  write(phone, "export const Team = () => <aside/>");
  write(source, [{subject:"team", id:"drawer", viewports:["phone"], byViewport:{phone:{implementation:[phone]}}}]);
  assert.match(check().problems.join("\n"),/team.*implementation/);
});

test("a test path cannot serve as the only design mapping for another page", t => {
  const {design, write, check} = checkout(t);
  const other = "packages/sample/web/app/unreviewed.tsx";
  write(other, "export const Other = () => <aside/>");
  design.subjects[0].tests[0].paths.push(other);
  write(manifest, design);
  assert.match(check().problems.join("\n"),/unreviewed.tsx.*unmapped/);
});

test("the PR command fails on a missing base with a remedy before inspecting sources", t => {
  const {cli} = checkout(t);
  for (const args of [[], ["--base","missing-branch"], ["--base","--help"]]) {
    const {status,stderr} = cli(...args);
    assert.equal(status,1);
    assert.match(stderr,/base.*(fetch|git-ref)/i);
    assert.doesNotMatch(stderr,/at file:/);
  }
});

test("the actual CLI is deterministic and read-only with ordinary prose, decisions and unknown screens", t => {
  const {root, write, git, cli} = checkout(t, true);
  const run = () => cli("--base","base");
  write("docs/other.md", "Punctuation.");
  const clean = run();
  assert.equal(clean.status, 0, clean.stderr);
  assert.match(clean.stdout, /manual review/i);
  write(dir + "/spec.md", "## Design approval\n\n```json\n[]\n```\n");
  write("specs/002-team/mockup/new.html","<main/>");
  const before = git("status","--short","-uall");
  const bad = run();
  assert.equal(bad.status, 1);
  assert.match(bad.stderr,/owner.*empty.*desktop/);
  assert.match(bad.stderr,/new.html.*design.json/);
  assert.deepEqual(run(), bad);
  assert.equal(git("status","--short","-uall"), before);
  assert.equal(readFileSync(join(root,dir,"spec.md"),"utf8"), "## Design approval\n\n```json\n[]\n```\n");
  git("restore",dir + "/spec.md");
  rmSync(join(root,"specs/002-team"),{recursive:true});
  write(dirname(page) + "/row.tsx", "export const Row = () => 1");
  const stale = run();
  assert.equal(stale.status,1);
  assert.match(stale.stderr,/owner.*[Ss]tale.*testedRevision/);
  assert.doesNotMatch(stale.stderr,/approval/i);
  git("restore",dirname(page) + "/row.tsx");
  assert.deepEqual(run(), clean);
});
