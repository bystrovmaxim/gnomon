// Match decisions to independently computed revisions. Never run a command from a design record.
import { readFileSync, readdirSync, realpathSync } from "node:fs";
import { join, matchesGlob, posix, relative, sep } from "node:path";
import { reviewedRevisions, testedRevision } from "./revision.mjs";

const catalog = "packages/maxitor/maxitor-core/web/components/design-system/catalog";
const hasItems = value => Array.isArray(value) && value.length > 0;
const text = value => typeof value === "string" && value.trim().length > 0;

function location(root, path) {
  const full = realpathSync(join(root, path));
  const target = relative(root, full);
  if (target === ".." || target.startsWith(".." + sep)) throw Error(path + " is outside the repository");
  return full;
}

const read = (root, path) => readFileSync(location(root, path), "utf8");

// Only one current fenced array belongs to each heading. Superseded decisions stay in other sections.
function records(root, path, heading) {
  const lines = read(root, path).split(/\r?\n/);
  let current = false, sections = 0, fence, start;
  const blocks = [];
  for (const [index, line] of lines.entries()) {
    if (fence) {
      if (line.trim() === fence) {
        if (start !== undefined) blocks.push(lines.slice(start, index).join("\n"));
        fence = start = undefined;
      }
    } else if (/^#{1,2}\s/.test(line)) {
      current = line.trimEnd() === "## " + heading;
      if (current) sections++;
    } else if (/^ {0,3}(`{3,}|~{3,})/.test(line)) {
      fence = line.trim().match(/^[`~]+/)[0];
      if (current && line.trim().slice(fence.length).trim() === "json") start = index + 1;
    }
  }
  if (sections !== 1 || blocks.length !== 1 || start !== undefined) throw Error("put one fenced JSON array under ## " + heading);
  const rows = JSON.parse(blocks[0]);
  if (!Array.isArray(rows)) throw Error("expected an array under ## " + heading);
  return rows;
}

// Unknown subjects are not history. Known subjects outside this change keep their independent decisions.
function match(rows, subjects, selected, expected, fields, path, problems, validate) {
  const key = row => JSON.stringify(fields.map(field => row?.[field]));
  const label = row => fields.map(field => row?.[field] ?? "?").join("/");
  const required = new Map(expected.map(item => [key(item), item]));
  const found = new Map();
  for (const row of rows) {
    if (subjects.has(row?.subject) && !selected.has(row.subject)) continue;
    const id = key(row);
    if (!required.has(id)) problems.push(`${path} · extra record ${label(row)}. Keep prior records in a separate history section.`);
    else if (found.has(id)) problems.push(`${path} · duplicate or conflicting records for ${label(row)}. Keep exactly one current record.`);
    else found.set(id, row);
  }
  for (const [id, item] of required) {
    const reason = validate(item, found.get(id));
    if (reason) problems.push(`${path} · ${label(item)} · ${reason}`);
  }
}

function decision(pair, record) {
  const remedy = "Record the maintainer’s approval for revision " + pair.revision + ".";
  if (!record) return "Missing decision. " + remedy;
  if (record.decision !== "approved") return `Decision is ${record.decision ?? "missing"}. ${remedy}`;
  if (record.revision !== pair.revision) return "Stale or missing revision. " + remedy;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(record.date) || !Number.isFinite(Date.parse(record.date))
      || new Date(record.date).toISOString().slice(0, 10) !== record.date) {
    return "Supply the decision date as YYYY-MM-DD.";
  }
}

function result(test, record) {
  const remedy = "Rerun the command and record its actual result at testedRevision " + test.testedRevision + ".";
  if (!record) return "Missing test evidence. " + remedy;
  if (record.testedRevision !== test.testedRevision) return "Stale or missing test evidence. " + remedy;
  if (record.result !== "passed") return "Test result must be passed. " + remedy;
}

// Accept direct test paths and globs, browser scripts, and producer package test scripts.
// This establishes the target of the command. The reviewer checks its actual run.
function targetsSuite(root, command, paths, directory) {
  const words = command.match(/"[^"]*"|'[^']*'|[^\s]+/g).map(word => word.replace(/^['"]|['"]$/g, ""));
  let cwd = directory ?? ".";
  if (words[0] === "cd" && words[2] === "&&") {
    cwd = posix.join(cwd, words[1]);
    words.splice(0, 3);
  }
  if (words.some(word => /[;&|]/.test(word))) return false;
  while (/^\w+=/.test(words[0])) words.shift();
  let runner = words.shift();
  if (["npm", "pnpm", "yarn"].includes(runner)) {
    if (directory) return false;
    const prefix = words.indexOf("--prefix");
    if (prefix !== -1) cwd = words.splice(prefix, 2)[1];
    if (words[0] === "run") words.shift();
    const script = words.shift();
    const pkg = JSON.parse(read(root, posix.join(cwd, "package.json")));
    const body = pkg.scripts?.[script];
    return text(body) && targetsSuite(root, body + " " + words.join(" "), paths, cwd);
  }
  const matches = target => paths.some(path => matchesGlob(path, posix.join(cwd, target)));
  if (runner?.startsWith("./")) return matches(runner);
  if (runner === "npx") runner = words.shift();
  if (runner === "uv" && words.includes("pytest")) {
    words.splice(0, words.indexOf("pytest") + 1);
    runner = "pytest";
  }
  const args = words.filter(word => !word.startsWith("-"));
  if (["node", "bash", "sh", "python", "python3"].includes(runner) && !words.includes("--test")) {
    if (args[0] !== "pytest") return args.length > 0 && matches(args[0]);
    runner = args.shift();
  }
  if (!["node", "vitest", "jest", "pytest", "playwright", "bun", "deno"].includes(runner)) return false;
  if (args.some(matches)) return true;
  // Suite runners can also discover their own tests without a positional file argument.
  if (args.some(arg => arg.includes("/") || /\.[a-z]+$/i.test(arg))) return false;
  return paths.some(path => !posix.relative(cwd, path).startsWith("..") &&
    /(?:\.(?:test|spec)\.[cm]?[jt]sx?$|(?:^|\/)test_[^/]+\.py$)/.test(path));
}

function requiredTests(root, subject, dependencies) {
  if (!hasItems(subject.tests)) throw Error("Declare tests with paths and a command.");
  return subject.tests.map(({command, paths}) => {
    if (!text(command) || !hasItems(paths) || !targetsSuite(root, command, paths)) {
      throw Error(`Declare a test command targeting the suite at ${paths ?? "tests.paths"}. Got ${command}.`);
    }
    const revision = testedRevision(root, subject, command, dependencies);
    return {subject: subject.id, command, testedRevision: revision};
  });
}

// Validate both directions. An omitted proposal cannot hide use of an entry or its new variant.
function includeProposals(subjects, selected, consumed, path, problems) {
  const components = [...subjects.values()].filter(s => s.kind === "component");
  for (const id of selected) {
    const screen = subjects.get(id);
    if (!screen) {
      problems.push(`${path} · missing subject ${id}. Restore its registration.`);
      continue;
    }
    if (screen.kind !== "screen") continue;
    const uses = consumed.get(id);
    const required = new Set(components.filter(component => component.provides?.some(({entry, variants}) =>
      uses?.has(entry) && (!variants || variants.some(variant => uses.get(entry).has(variant)))
    )).map(component => component.id));
    const links = new Set(screen.proposals ?? []);
    for (const name of required) {
      selected.add(name);
      if (!links.has(name)) problems.push(`${path} · ${id} uses ${name}. Add its component ID to proposals and verify admission before first use.`);
    }
    for (const name of links) {
      if (!required.has(name)) problems.push(`${path} · ${id} proposal ${name} must identify a component providing a consumed entry or variant.`);
    }
  }
}

function catalogEntries(root) {
  return readdirSync(location(root, catalog)).filter(file => file.endsWith(".json")).sort()
    .flatMap(file => JSON.parse(read(root, catalog + "/" + file)).entries);
}

function outputs(root, subject, pairs, entries) {
  for (const field of ["provides", "implementation", "bindings", "usage"]) {
    if (!hasItems(subject[field])) throw Error(`Declare ${field} before admitting this component.`);
  }
  for (const viewport of ["desktop", "phone"]) {
    if (!pairs.some(p => p.subject === subject.id && p.viewport === viewport)) throw Error(`Provide an isolated ${viewport} example.`);
  }
  const usage = subject.usage.map(path => {
    if (!/^docs\/design-system\/[^/]+\.md$/.test(path)) throw Error(`Link usage in docs/design-system/ for ${path}.`);
    return read(root, path);
  });
  const bindings = subject.bindings.map(path => read(root, path));
  for (const {entry, variants} of subject.provides) {
    const definition = entries.find(item => item.id === entry);
    if (!definition || variants && (!hasItems(variants) || variants.some(v => !definition.variants.includes(v)))) {
      throw Error(`Register ${entry} and its provided variants in ${catalog}.`);
    }
    const sources = definition.sources.filter(source => subject.implementation.includes(source.path));
    if (!sources.length) throw Error(`Include the production source of ${entry} in implementation.`);
    if (!usage.some(page => page.split(/[^\w.-]/).includes(entry))) throw Error(`Document usage of ${entry} in ${subject.usage}.`);
    const markers = [entry, ...sources.flatMap(source => source.symbols)];
    if (!bindings.some(code => markers.some(marker => code.includes(marker)))) {
      throw Error(`Supply a working example binding for ${entry} in ${subject.bindings}.`);
    }
  }
}

export function checkApproval(root, registration) {
  const {path, design, affected, regression = []} = registration;
  const problems = [], pairs = [];
  if (!affected.length) return {problems, pairs};
  const selected = new Set(affected);
  const tests = new Set(regression);
  const consumed = new Map();
  const directory = posix.dirname(path);
  const spec = directory + "/spec.md", evidence = directory + "/verification.md";
  const report = (file, error) => problems.push(`${file} · ${error.message.replaceAll(root + sep, "")}`);
  try {
    root = realpathSync(root);
    const subjects = new Map(design.subjects.map(s => [s.id, s]));
    // Calculate over the complete registration so a common dispatcher can keep preview roots separate.
    const all = reviewedRevisions(root, design, undefined, (key, entries) => {
      if (!consumed.has(key.subject)) consumed.set(key.subject, new Map());
      const uses = consumed.get(key.subject);
      for (const {id, variants} of entries) {
        if (!uses.has(id)) uses.set(id, new Set());
        for (const variant of variants) uses.get(id).add(variant);
      }
    });
    includeProposals(subjects, selected, consumed, path, problems);
    if (directory === "specs/097-maxitor-design-system") all.push(...reviewedRevisions(root, design, "running"));
    pairs.push(...all.filter(pair => selected.has(pair.subject)));
    try {
      match(records(root, spec, "Design approval"), subjects, selected, pairs,
        ["subject", "stage", "stateId", "viewport"], spec, problems, decision);
    } catch (error) {
      report(spec, error);
    }

    const entries = [...selected].some(id => consumed.get(id)?.size || subjects.get(id)?.kind === "component")
      ? catalogEntries(root) : [];
    for (const {id, replaces} of entries) {
      for (const old of replaces ?? []) for (const consumer of selected) {
        if (consumed.get(consumer)?.has(old)) problems.push(`${path} · ${consumer} uses retired ${old}. Switch its active scenarios to ${id}.`);
      }
    }

    const required = [];
    for (const id of [...selected].sort()) {
      const subject = subjects.get(id);
      if (!subject) continue;
      if (subject.kind === "component") tests.add(id);
      if (!tests.has(id)) continue;
      try {
        if (subject.kind === "component") outputs(root, subject, pairs, entries);
        required.push(...requiredTests(root, subject, design.dependencies));
      } catch (error) {
        report(`${path} · ${id}`, error);
      }
    }
    if (required.length) {
      try {
        match(records(root, evidence, "Test evidence"), subjects, tests, required,
          ["subject", "command"], evidence, problems, result);
      } catch (error) {
        report(evidence, error);
      }
    }
  } catch (error) {
    report(path, error);
  }
  return {problems: problems.sort(), pairs};
}
