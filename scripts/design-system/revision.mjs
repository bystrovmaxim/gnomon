// Design approval and test results have separate inputs. Neither digest reads Git or a decision.
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, realpathSync, statSync } from "node:fs";
import { join, posix, relative, sep, win32 } from "node:path";

function sha256(bytes) {
  return createHash("sha256").update(bytes).digest("hex");
}

function digest(value) {
  // Object field order is incidental. Keep ordered values such as interaction steps intact.
  return sha256(JSON.stringify(value, (_, item) => item && typeof item === "object" && !Array.isArray(item)
    ? Object.fromEntries(Object.keys(item).sort().map(key => [key, item[key]]))
    : item));
}

function sorted(items) {
  return [...new Set(items)].sort();
}

function required(items, name) {
  if (!Array.isArray(items) || !items.length) throw new Error(`${name}: expected a nonempty array`);
  return items;
}

// Follow literal local imports without loading a module or requiring an installed application.
// Declare additional edges (aliases, generated blocks, dynamic assets) in dependencies by repository path.
function localImports(path, bytes) {
  if (!/\.(?:[cm]?[jt]sx?|html|css)$/.test(path)) return [];
  const text = bytes.toString("utf8");
  const sources = [];
  if (/\.(?:[cm]?[jt]sx?|html)$/.test(path)) {
    const modules = /(?:\bfrom\s*|\b(?:require|import)\s*\(?\s*)["'](\.{1,2}\/[^"']+)["']/g;
    const assets = /\bnew URL\(\s*["'](\.{1,2}\/[^"']+)["']\s*,\s*import\.meta\.url/g;
    for (const [, source] of text.matchAll(modules)) sources.push(source.replace(/\/$/, ""));
    for (const [, source] of text.matchAll(assets)) {
      // The browser harness resolves its working directories relative to the script too.
      if (!source.endsWith("/") && !source.split("/").includes(".core-stand")) sources.push(source);
    }
  }
  if (/\.(?:css|html)$/.test(path)) {
    for (const match of text.matchAll(/(?:@import\s+(?=["'])|\burl\(\s*)["']?([^\s"')]+)/g)) sources.push(match[1]);
  }
  if (path.endsWith(".html")) {
    for (const match of text.matchAll(/<(?:script|img|link)\b[^>]*?\s(?:src|href)\s*=\s*["']([^"']+)["']/gi)) {
      sources.push(match[1]);
    }
  }
  return sources.filter(source => !/^(?:[a-z]+:|[/#])|\$\{/i.test(source) && !source.split("/").includes("node_modules"))
    .map(source => posix.join(posix.dirname(path), source.split(/[?#]/)[0]));
}

export function scenarioSource(path, data) {
  let shell = "";
  // Only the shared shell belongs to every pair. The JSON is projected onto one case below.
  if (path.endsWith(".html")) {
    const blocks = [...data.matchAll(/(<script\b(?=[^>]*\bid\s*=\s*["']design-scenarios["'])[^>]*>)([\s\S]*?)<\/script\s*>/gi)];
    if (blocks.length !== 1) throw new Error(`${path}: expected one design-scenarios script`);
    const [block, tag, body] = blocks[0];
    shell = data.replace(block, () => tag + "</script>");
    data = body;
  }
  return { shell, data };
}

function repository(directory, previewRoots) {
  const root = realpathSync(directory);
  const files = new Map();
  const scenarios = new Map();

  function location(path) {
    if (typeof path !== "string" || win32.isAbsolute(path) || path.includes("\\") || path.split("/").some(part => ["", ".", ".."].includes(part))) {
      throw new Error(`${path}: expected a repository-relative path`);
    }
    const filename = realpathSync(join(root, path));
    const target = relative(root, filename);
    if (target === ".." || target.startsWith(".." + sep)) throw new Error(`${path}: outside the repository`);
    return filename;
  }

  function read(path) {
    if (!files.has(path)) {
      const file = location(path);
      if (!statSync(file).isFile()) throw new Error(`${path}: expected a regular file`);
      files.set(path, { bytes: readFileSync(file) });
    }
    return files.get(path);
  }

  function json(path, text) {
    try {
      return JSON.parse(text);
    } catch (error) {
      throw new Error(`${path}: ${error.message}`, { cause: error });
    }
  }

  function cases(path) {
    if (scenarios.has(path)) return scenarios.get(path);
    const file = read(path);
    const { shell, data } = scenarioSource(path, file.bytes.toString("utf8"));
    // A test that reads this file depends on the full contents, including the scenario data.
    if (previewRoots) file.bytes = Buffer.from(shell);
    scenarios.set(path, required(json(path, data), path));
    return scenarios.get(path);
  }

  function resolveImport(path) {
    if (path === ".." || path.startsWith("../")) throw new Error(`${path}: outside the repository`);
    const paths = [path];
    if (!posix.extname(path)) {
      for (const extension of [".ts", ".tsx", ".js", ".jsx", ".mjs", ".json"]) {
        paths.push(path + extension, path + "/index" + extension);
      }
    } else if (path.endsWith(".js")) {
      paths.push(path.slice(0, -3) + ".ts", path.slice(0, -3) + ".tsx");
    }
    return paths.find(name => statSync(join(root, name), { throwIfNoEntry: false })?.isFile()) ?? path;
  }

  function contents(roots, dependencies, exclude = new Set()) {
    const included = new Map();
    function visit(path) {
      if (exclude.has(path) || included.has(path)) return;
      const file = read(path);
      if (file.catalog) return; // Include just the consumed definitions from a shared JSON index.
      file.digest ??= sha256(file.bytes);
      included.set(path, file.digest);
      file.imports ??= localImports(path, file.bytes).map(resolveImport);
      // A common dispatcher may import every preview. Follow just the roots selected for this pair.
      for (const dependency of file.imports) if (!previewRoots?.has(dependency)) visit(dependency);
      for (const dependency of dependencies[path] ?? []) visit(dependency);
    }
    for (const path of roots) visit(path);
    return included;
  }

  function catalog() {
    const directory = "packages/maxitor/maxitor-core/web/components/design-system/catalog";
    const entries = new Map();
    const references = new Map();
    for (const file of readdirSync(location(directory)).filter(name => name.endsWith(".json")).sort()) {
      const path = directory + "/" + file;
      const source = read(path);
      source.catalog = true;
      const index = json(path, source.bytes.toString("utf8"));
      for (const entry of index.entries) {
        if (entries.has(entry.id)) throw new Error(`${file}: duplicate catalog entry ${entry.id}`);
        entries.set(entry.id, { ...entry, index: path });
      }
      for (const { from, to } of index.references ?? []) {
        if (!references.has(from)) references.set(from, []);
        references.get(from).push(to);
      }
    }
    return { entries, references };
  }
  return { cases, contents, catalog };
}

function consumed(catalog, ids, selection) {
  const entries = new Map();
  const paths = [];
  function include(id) {
    if (entries.has(id)) return;
    const entry = catalog.entries.get(id);
    if (!entry) throw new Error(`${id}: unknown catalog entry`);
    const variants = sorted(selection[id] ?? entry.variants);
    for (const variant of variants) {
      if (!entry.variants.includes(variant)) throw new Error(`${id}: unknown variant ${variant}`);
    }
    const sources = entry.sources.map(({ path, symbols }) => [path, sorted(symbols)]);
    const references = sorted(catalog.references.get(id) ?? []);
    const { index, name, group, purpose, placement, states } = entry;
    entries.set(id, { index, id, name, group, purpose, placement, states, variants, sources: sources.sort(), references });
    paths.push(...entry.sources.map(source => source.path));
    for (const ref of references) include(ref);
  }
  for (const id of ids) include(id);
  return { entries: sorted(entries.keys()).map(id => entries.get(id)), paths };
}

function caseDefinition(scenario, override) {
  const {
    id, subject, viewports, byViewport, preview, implementation, bindings, fixtures, entries, variants,
    revision, decision, date, timestamp, commit, commitId, version, log, logs, ...definition
  } = { ...scenario, ...override };
  return definition;
}

function sortedFiles(files) {
  return sorted(files.keys()).map(path => [path, files.get(path)]);
}

function byId(values, label) {
  const unique = new Map();
  for (const value of required(values, label)) {
    if (!value.id || unique.has(value.id)) throw new Error(`${label}: missing or duplicate id ${value.id}`);
    unique.set(value.id, value);
  }
  return sorted(unique.keys()).map(id => unique.get(id));
}

function deliveredPaths(scope) {
  return [...(scope.implementation ?? []), ...(scope.bindings ?? []), ...(scope.fixtures ?? [])];
}

function reviewCases(subject, repo, stage) {
  if (!["component", "screen"].includes(subject.kind) || (stage !== undefined && stage !== "running" && stage !== subject.kind)) {
    throw new Error(`${subject.id}: invalid review stage ${stage ?? subject.kind}`);
  }
  const scenarios = repo.cases(subject.scenarios).filter(scenario => scenario.subject === subject.id);
  return byId(scenarios, `${subject.scenarios}: cases for ${subject.id}`).flatMap(scenario => {
    const viewports = required(scenario.viewports, `${subject.id}/${scenario.id}: viewports`);
    return [...viewports].sort().map(viewport => {
      if (!["desktop", "phone"].includes(viewport) || viewports.indexOf(viewport) !== viewports.lastIndexOf(viewport)) {
        throw new Error(`${subject.id}/${scenario.id}: unknown or duplicate viewport ${viewport}`);
      }
      const key = { subject: subject.id, stage: stage ?? subject.kind, stateId: scenario.id, viewport };
      const override = scenario.byViewport?.[viewport] ?? {};
      const scopes = [subject, scenario, override];
      const paths = field => scopes.flatMap(scope => scope[field] ?? []);
      const ids = sorted(override.entries ?? scenario.entries ?? subject.entries ?? []);
      const variants = { ...subject.variants, ...scenario.variants, ...override.variants };
      const preview = required(paths("preview"), `${subject.id}/${scenario.id}: preview`);
      if (key.stage === "running") required(paths("implementation"), `${subject.id}/${scenario.id}: implementation`);
      const delivered = scopes.flatMap(deliveredPaths);
      return { key, definition: caseDefinition(scenario, override), ids, variants, preview: [...preview, subject.scenarios], delivered };
    });
  });
}

// Pass the parsed design.json. Each subject uses its own kind until the running catalog is reviewed.
// A scenario and its byViewport[viewport] can narrow entries, select variants by entry ID and
// add paths to the shared preview or implementation. The returned pairs contain no decisions.
export function reviewedRevisions(root, design, stage, onConsumed) {
  const previewRoots = new Set();
  const repo = repository(root, previewRoots);
  const subjects = byId(design.subjects, "subjects");
  // The full registration owns every row. The running pass can select only implemented subjects.
  if (stage !== "running") {
    const sources = new Map(subjects.map(subject => [subject.id, subject.scenarios]));
    for (const path of new Set(sources.values())) {
      for (const row of repo.cases(path)) {
        if (sources.get(row?.subject) !== path) {
          throw new Error(`${path}: unclaimed case ${row?.subject ?? "?"}/${row?.id ?? "?"}. Register its subject with this scenario file.`);
        }
      }
    }
  }
  const cases = subjects.flatMap(subject => reviewCases(subject, repo, stage));
  for (const pair of cases) for (const path of pair.preview) previewRoots.add(path);
  const catalog = cases.some(pair => pair.ids.length) ? repo.catalog() : null;
  const dependencies = design.dependencies ?? {};
  return cases.map(({ key, definition, ids, variants, preview, delivered }) => {
    const used = consumed(catalog, ids, variants);
    // A producer under implementation may also appear in the inventory. Keep it outside the
    // earlier approval unless the preview itself depends on it. Running acceptance adds it back.
    const files = repo.contents(used.paths, dependencies, new Set(delivered));
    const roots = key.stage === "running" ? [...preview, ...delivered] : preview;
    for (const [path, hash] of repo.contents(roots, dependencies)) files.set(path, hash);
    onConsumed?.(key, used.entries, sorted([...files.keys(), ...delivered, ...used.entries.map(entry => entry.index)]));
    const revision = digest({ ...key, definition, ids, entries: used.entries, files: sortedFiles(files) });
    return { ...key, revision };
  });
}

// Include the command's declared tests and their dependencies. Test evidence is never a hash input.
export function testedRevision(root, subject, command, dependencies = {}, onInputs) {
  if (!subject.id || !command) throw new Error("Expected a subject ID and test command");
  const commands = (subject.tests ?? []).filter(test => test.command === command);
  if (commands.length !== 1) throw new Error(`${subject.id}: expected one test declaration for ${command}`);
  const paths = [
    ...required(subject.implementation, "implementation"), ...required(subject.bindings, "bindings"),
    ...(subject.fixtures ?? []), ...required(commands[0].paths, command),
  ];
  const repo = repository(root);
  if (subject.scenarios) {
    for (const scenario of repo.cases(subject.scenarios)) {
      if (scenario.subject !== subject.id) continue;
      paths.push(...deliveredPaths(scenario));
      for (const viewport of required(scenario.viewports, `${subject.id}/${scenario.id}: viewports`)) {
        paths.push(...deliveredPaths(scenario.byViewport?.[viewport] ?? {}));
      }
    }
  }
  const files = repo.contents(paths, dependencies);
  onInputs?.(sorted(files.keys()));
  return digest({ subject: subject.id, command, files: sortedFiles(files) });
}
