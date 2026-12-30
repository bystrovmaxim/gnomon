// Discover changed UI inputs from Git, including inputs an edited registration no longer mentions.
import { execFileSync } from "node:child_process";
import { lstatSync, readFileSync, realpathSync } from "node:fs";
import { join, posix, sep } from "node:path";
import { reviewedRevisions, scenarioSource, testedRevision } from "./revision.mjs";

const registration = /^specs\/[^/]+\/design\.json$/;
const relevant = path => path !== ".specify/feature.json" && !path.endsWith(".ru_draft.md");

function visual(path) {
  // The viewer's room-name length check has no presentation. Its alias is exercised
  // through rooms.test.ts and participates in the corresponding test digest.
  if (path === "packages/maxitor/maxitor-web/client/src/rooms/roomName.ts") return false;
  if (/\.(?:test|spec)\.[cm]?[jt]sx?$|\.d\.ts$/.test(path) ||
      /\/(?:tests?|__tests__|e2e|scripts|node_modules)\//.test(path)) return false;
  if (/\.html?$/i.test(path)) return true;
  if (/(?:^|\/)mockups?\//.test(path)) {
    return /\.(?:[cm]?[jt]sx?|css|scss|svg|png|jpe?g|webp|json|woff2?)$/.test(path);
  }
  if (!/^packages\//.test(path)) return false;
  if (/\.(?:tsx|jsx|vue|svelte|s?css|svg)$/.test(path)) return true;
  return /\/(?:web\/(?:components|app|public)|client\/src|maxitor-panel\/src|gnomon-graph-viewer\/src|maxitor-tokens)\//.test(path)
    && /\.(?:[cm]?[jt]s|json|png|jpe?g|webp|woff2?)$/.test(path)
    && !/(?:^|\/)(?:package(?:-lock)?|tsconfig)\.json$/.test(path);
}

function history(root, ref) {
  const git = (...args) => execFileSync("git", args, {
    cwd:root, encoding:"utf8", stdio:["ignore","pipe","pipe"], maxBuffer:64 * 1024 * 1024,
    env:{ ...process.env, GIT_OPTIONAL_LOCKS:"0" },
  });
  const list = (...args) => git(...args).split("\0").filter(path => path && relevant(path));
  let base;
  try {
    const target = git("rev-parse","--verify","--end-of-options",ref + "^{commit}").trim();
    base = git("merge-base", "HEAD", target).trim();
  } catch {
    throw Error("Cannot resolve base " + ref + ". Fetch its full history and supply --base <git-ref>.");
  }
  const untracked = list("ls-files","-z","--others","--exclude-standard");
  const files = [...new Set([...list("ls-files","--cached","-z"), ...untracked])]
    .filter(path => lstatSync(join(root,path), {throwIfNoEntry:false})).sort();
  const changed = [...new Set([...list("diff","--no-ext-diff","--no-renames","--name-only","-z",base,"--"), ...untracked])].sort();
  const prior = new Set(list("ls-tree","-r","--name-only","-z",base,"--","specs"));
  const old = path => {
    if (!prior.has(path)) throw Error(path + " missing from the base. Restore the original input.");
    return git("show",base + ":" + path);
  };
  return {base, files, changed, prior, old};
}

function read(root, path) {
  const file = join(root,path);
  if (!lstatSync(file).isFile() || !realpathSync(file).startsWith(root + sep)) {
    throw Error(path + " must be a regular file in this checkout.");
  }
  return readFileSync(file, "utf8");
}

function pairs(subject, readFile) {
  const path = subject.scenarios;
  const rows = JSON.parse(scenarioSource(path, readFile(path)).data);
  return rows.filter(row => row.subject === subject.id).flatMap(row =>
    row.viewports.map(viewport => subject.id + "/" + row.id + "/" + viewport));
}

function scope(root, path, tree, mapped, problems) {
  const {prior, old, changed} = tree;
  const design = JSON.parse(read(root,path));
  const baseDesign = prior.has(path) ? JSON.parse(old(path)) : null;
  const before = new Map((baseDesign?.subjects ?? []).map(subject => [subject.id, subject]));
  const subjects = new Map(design.subjects.map(subject => [subject.id, subject]));
  const inputs = new Map(design.subjects.map(subject => [subject.id, new Set()]));
  const current = name => read(root,name);
  for (const [id, previous] of before) {
    const subject = subjects.get(id);
    if (!subject || subject.kind !== previous.kind) {
      problems.push(path + " · removed or reclassified subject " + id + ". Restore its registration.");
      continue;
    }
    const now = new Set(pairs(subject,current));
    for (const key of pairs(previous,old)) {
      if (!now.has(key)) problems.push(path + " · removed " + key + ". Restore the case and its decision.");
    }
  }

  function consume(key, entries, paths) {
    const used = inputs.get(key.subject);
    for (const file of paths) used.add(file);
  }
  reviewedRevisions(root, design, undefined, consume);
  // Before implementation a proposal has only a preview. Include the transitive delivered
  // inputs as soon as a producer or page exists, including imports missing from the manifest.
  const delivered = design.subjects.filter(s => s.implementation?.length);
  if (delivered.length) reviewedRevisions(root, {...design, subjects:delivered}, "running", consume);

  const affected = [], regression = [];
  const dir = posix.dirname(path);
  const records = [path, dir + "/spec.md", dir + "/verification.md"].some(file => changed.includes(file));
  for (const subject of design.subjects) {
    const used = inputs.get(subject.id);
    const previous = before.get(subject.id);
    for (const file of used) mapped.add(file);
    if (!subject.implementation?.length) {
      const source = JSON.parse(scenarioSource(subject.scenarios, current(subject.scenarios)).data);
      if (source.some(row => row.subject === subject.id && [row, ...Object.values(row.byViewport ?? {})]
        .some(scope => scope.implementation?.length))) {
        problems.push(path + " · " + subject.id + " has delivered cases. Declare subject.implementation and its regression tests.");
      }
    }
    for (const test of subject.tests ?? []) {
      testedRevision(root, subject, test.command, design.dependencies, paths => {
        for (const file of paths) used.add(file);
      });
    }
    if (!records && !changed.some(file => used.has(file) || subject.usage?.includes(file))) continue;
    affected.push(subject.id);
    if (subject.implementation?.length || previous?.implementation?.length) regression.push(subject.id);
    if (previous?.implementation?.length && !subject.implementation?.length) {
      problems.push(path + " · " + subject.id + " lost implementation coverage. Restore the production mapping.");
    }
  }
  return {path, design, baseDesign, affected, regression};
}

export function discover(directory, ref) {
  const root = realpathSync(directory);
  const tree = history(root, ref);
  const {base, files, changed, prior} = tree;
  const registrations = [], problems = [], mapped = new Set();
  const current = new Set(files.filter(file => registration.test(file)));
  for (const path of prior) {
    if (registration.test(path) && !current.has(path)) problems.push(path + " removed. Restore the design registration.");
  }
  for (const path of current) {
    try {
      registrations.push(scope(root,path,tree,mapped,problems));
    } catch (error) {
      problems.push(path + " · cannot read design inputs. " + error.message.replaceAll(root + sep, "") +
        " Restore the file or correct the mapping.");
    }
  }
  for (const path of changed) {
    if (visual(path) && !mapped.has(path)) {
      problems.push(path + " · unmapped UI input. Map its screen or component in specs/<feature>/design.json and verify its review.");
    }
  }
  return {base, files, changed, registrations, problems};
}
