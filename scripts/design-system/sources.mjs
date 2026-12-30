// Check the declarations that produce the controls independently of their descriptions.
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync, realpathSync } from "node:fs";
import { join, sep } from "node:path";

const web = "packages/maxitor/maxitor-core/web";
const catalog = web + "/components/design-system";
const frame = web + "/components/frame";
const scale = web + "/components/scale";
const panel = "packages/maxitor-panel/src";
const tokens = "packages/maxitor-tokens";
const viewer = "packages/maxitor/maxitor-web/client/src";
const diagrams = "packages/gnomon-graph-viewer/src";
const roots = [frame, scale, panel, tokens, viewer, diagrams];
const inventories = ["panel", "core", "diagrams"].map(name => catalog + "/catalog/" + name + ".json");
const marks = frame + "/treeMarks.tsx";
const disks = tokens + "/status-disks.js";
const renderers = {foundation:"FoundationExamples", frame:"FrameExamples", page:"PageExamples", diagram:"DiagramExamples"};

// Exact exceptions for internal context providers, transports, graph data and error classes.
// Public helpers and inactive viewer exports are classified in the inventory itself.
const internal = new Map([
  [panel + "/content/AnchoredCards.tsx", ["SharedDialogContext"]],
  [frame + "/NotificationStack.tsx", ["PanelNotifications"]],
  [viewer + "/rooms/connection.ts", ["RoomConnection"]],
  [viewer + "/lib/historyAddress.ts", ["HistoryAddressError"]],
  [viewer + "/lib/pageSettings.ts", ["PageSettingsProvider"]],
  [viewer + "/components/layout/MainLayout/SidebarCollapseContext.tsx", ["SidebarCollapseProvider"]],
  [viewer + "/app/providers/AppProviders.tsx", ["AppProviders"]],
  [viewer + "/api/client.ts", ["GraphReadError", "NoSourceYetError"]],
  [viewer + "/api/history.ts", ["HistoryRequestError"]],
  [diagrams + "/shared/reads.ts", ["ReadContext"]],
  [diagrams + "/shared/workspace.ts", ["WorkspaceContext"]],
  [diagrams + "/lib/eventsExplorer.ts", ["EventsGraph"]],
  [diagrams + "/lib/half.ts", ["HalfProvider"]],
  [diagrams + "/lib/openDiagram.ts", ["OpenDiagramContext"]],
]);

// The initial inventory extracted these existing controls for use in examples.
const extracted = new Map([
  [frame + "/AccountHeader.tsx", ["AccountHeader"]],
  [frame + "/TopRowView.tsx", ["TopRowView", "OrganizationItems", "AccountMenu"]],
  [frame + "/PresenceView.tsx", ["PresenceView", "FollowButton", "FollowingDialogs", "ReturnCamera"]],
]);

const matches = (source, pattern) => [...source.matchAll(pattern)].map(match => match[1]);
const uncomment = source => source.replace(/\/\*[\s\S]*?\*\/|^\s*\/\/.*$/gm, "");
const literals = source => matches(source, /["']([\w-]+)["']/g);

function exported(source, publicApi) {
  const names = new Set();
  const declaration = /\bexport\s+(?:default\s+)?(?:declare\s+)?(?:async\s+)?(const|let|var|function|class|type|interface|enum)\s+(\w+)/g;
  for (const [, kind, name] of source.matchAll(declaration)) {
    if (publicApi || !["type", "interface", "enum"].includes(kind) && /^[A-Z]/.test(name) &&
        (kind === "function" || /[a-z]/.test(name))) names.add(name);
  }
  for (const group of matches(source, /\bexport\s+(?:type\s+)?\{([^}]+)\}/g)) {
    for (const item of group.split(",")) {
      const name = item.trim().split(/\s+/).at(-1);
      if (name && (publicApi || !item.trim().startsWith("type ") && /^[A-Z]\w*[a-z]\w*$/.test(name) &&
          (/\bas\s+/.test(item) || new RegExp("\\b(?:function|class|const)\\s+" + name + "\\b").test(source)))) names.add(name);
    }
  }
  for (const name of matches(source, /\bexport\s+default\s+(?!function\b|class\b|async\b)([A-Za-z_]\w*)/g)) names.add(name);
  if (/\bexport\s+default\s+(?:(?:async\s+)?function\s*)?\(/.test(source)) names.add("default");
  if (publicApi && /\bexport\s+\*/.test(source)) names.add("*");
  return names;
}

// Compare finite producer vocabularies, including the public literal union on a variant prop.
function variants(path, source) {
  const union = name => literals(source.match(new RegExp("\\btype\\s+" + name + "\\s*=([^;]+);"))?.[1] ?? "");
  const array = name => literals(source.match(new RegExp("\\b" + name + "\\s*=\\s*\\[([^\\]]*)\\]"))?.[1] ?? "");
  const keys = () => matches(source.match(/\b(?:GLYPHS|TreeMark)\s*=\s*\{([\s\S]*?)\n\}/)?.[1] ?? "", /^\s*["']?([\w-]+)["']?\s*:/gm);
  switch (path) {
    case panel + "/shell/icons.tsx": return {"panel.icon":keys()};
    case marks: return {"core.tree-marks":keys()};
    case tokens + "/index.ts": return {"tokens.palette":array("PALETTE")};
    case panel + "/protocol.ts": return {"tokens.tones":array("TONES"), "core.milestone":array("LOOKS")};
    case panel + "/content/DataTable.tsx": return {"panel.list":union("CellKind")};
    case scale + "/bridge.ts": return {"core.mode":union("Mode")};
    case scale + "/ScaleCard.tsx": return {"core.mode":matches(source, /\bvalue:\s*["'](\w+)["']/g)};
    case viewer + "/components/history/VersionPicker/VersionPicker.tsx": return {"diagram.picker":union("PickerMode")};
    case diagrams + "/lib/eventsExplorer.ts": return {"diagram.start":union("Mode")};
    case diagrams + "/lib/buildDotSource.ts": return {"diagram.layouts":union("ErdGraphvizLayout")};
    default: {
      const values = matches(source, /\b(?:variant\??\s*:|type\s+\w*Variant\s*=)\s*((?:\|\s*)?["'][\w-]+["'](?:\s*\|\s*["'][\w-]+["'])+)/g);
      if (path === panel + "/content/Button.tsx") return {"panel.button":values.flatMap(literals)};
      return values.length ? {"":values.flatMap(literals)} : {};
    }
  }
}

function describes(id, label, value) {
  if (id === "panel.list") return label.split(" ")[0] === value;
  if (id === "core.mode" || id === "diagram.picker") {
    return label.toLowerCase().split(/, | or /).includes(value === "split" ? "side by side" : value.replaceAll("_", " "));
  }
  if (id === "diagram.layouts") return label.toLowerCase().split(/\W+/).includes(value.replace(/^gv-/, "").replace(/^dot-(lr|tb)$/, "dot"));
  return ["diagram.start", "core.milestone"].includes(id) ? label.toLowerCase() === value : label === value;
}

// Resolve the same Node-compatible catalog and scenarios as the example route. A fresh process
// keeps module caches and both synchronization helpers tied to the checkout being checked.
async function inspect(folder) {
  const {checkStatusDisks} = await import("./scripts/sync-status-disks.mjs");
  const {checkMockupIcons} = await import("./scripts/sync-mockup-icons.mjs");
  const {catalog, validateCatalog, lookup, isExampleId} = await import("./" + folder + "/catalog.ts");
  const {bindingFor, scenariosFor, validState} = await import("./" + folder + "/scenarios.ts");
  validateCatalog(catalog);
  const examples = {};
  for (const entry of catalog) {
    const {id, anchor, variants} = entry;
    const binding = bindingFor(entry);
    const cases = scenariosFor(entry);
    if (lookup(anchor)?.id !== id || !isExampleId(id) || binding.exampleId !== id ||
        JSON.stringify(binding.variants) !== JSON.stringify(variants)) throw Error("Restore the example binding for " + id);
    const states = cases.map(item => item.id);
    if (!["desktop", "phone"].every(size => cases.some(item => item.viewports.includes(size))) || new Set(states).size !== cases.length ||
        cases.some(item => !item.name || !item.start || !item.action || !item.result ||
          !item.viewports.length || !validState(entry, item.id))) throw Error("Restore the example states for " + id);
    examples[id] = {anchor, states, renderer:binding.renderer};
  }
  return {examples, icons:checkMockupIcons(), disks:checkStatusDisks()};
}

function checkExamples(root, entries, read, report) {
  const script = "console.log(JSON.stringify(await (" + inspect + ")(" + JSON.stringify(catalog) + ")))";
  const result = spawnSync(process.execPath, ["--no-warnings", "--experimental-strip-types", "--input-type=module", "-e", script],
    {cwd:root, encoding:"utf8"});
  if (result.status !== 0) {
    const reason = result.stderr.split("\n").find(line => /^\w*Error\b/.test(line)) ?? result.stderr.trim().split("\n")[0];
    report(inventories.join(", ") + " · restore the catalog, sources and scenarios in " + catalog + " · " + reason);
    return {};
  }
  const {examples, icons, disks:diskProblems} = JSON.parse(result.stdout);
  for (const problem of icons) report(problem + " · core.tree-marks from " + marks + " · run node scripts/sync-mockup-icons.mjs --write");
  for (const problem of diskProblems) report(problem + " · panel.status from " + disks + " · run node scripts/sync-status-disks.mjs --write");

  const route = web + "/app/(examples)/design-system/examples/[id]/page.tsx";
  if (!/<Example\b[^>]*renderer=\{bindingFor\(entry\)\.renderer\}/.test(read(route))) {
    report(route + " · mount the example from " + catalog + "/scenarios.ts with its registered renderer");
  }
  const registry = catalog + "/examples.tsx";
  for (const [renderer, name] of Object.entries(renderers)) {
    const path = catalog + "/" + name + ".tsx";
    const line = new RegExp("\\b" + renderer + ":\\s*dynamic\\(.*?import\\([\"']\\./" + name + "[\"']\\).*?\\." + name + "\\b");
    if (!line.test(read(registry)) || !read(registry).includes("renderers[renderer]")) report(registry + " · restore " + renderer + " renderer from " + path);
    if (!read(path).includes("export function " + name + "(")) report(path + " · export " + name + " for " + registry);
  }
  const page = catalog + "/PageExamples.tsx";
  const sample = uncomment(read(page));
  for (const id of ["panel.button", "panel.icon"]) {
    if (!sample.includes('case "' + id + '"')) report(page + " · restore the live " + id + " example");
    const values = id === "panel.button" ? matches(sample, /<Button\b[^>]*?\bvariant=["']([\w-]+)["']/g)
      : literals(sample.match(/names:\s*IconName\[\]\s*=\s*\[([^\]]*)\]/)?.[1] ?? "");
    for (const value of entries.get(id)?.variants ?? []) {
      if (value !== "secondary" && !values.includes(value)) report(page + " · demonstrate " + id + " variant " + value);
    }
  }
  for (const {id, group, sources} of entries.values()) {
    const example = examples[id];
    const expected = group === "foundations" ? "foundation" : id.startsWith("core.") ? "frame" : id.startsWith("diagram.") ? "diagram" : "page";
    if (example?.renderer !== expected) {
      report(catalog + "/scenarios.ts · bind " + id + " to " + renderers[expected]);
      continue;
    }
    const guide = "docs/design-system/" + group + ".md";
    const block = read(guide).split(/^### /m).find(text => text.split("\n")[0].includes("`" + id + "`"));
    if (!block?.startsWith("[") || !block.split("\n")[0].includes("](http://localhost:3000/design-system" + example.anchor + ")")) {
      report(guide + " · restore " + id + " and its live link " + example.anchor);
    } else {
      for (const state of example.states) if (!block.includes("`" + state + "`")) report(guide + " · document " + id + " state " + state);
      for (const {path} of sources) if (!block.includes("](../../" + path + ")")) report(guide + " · link " + id + " to " + path);
    }
  }
  return examples;
}

function checkConsumer(path, source, entries, report) {
  if (![marks, frame + "/Tree.tsx"].includes(path) &&
      (/\b(?:function|const)\s+(?:TreeIcon|TreeMark|NodeIcon)\b/.test(source) ||
       /class(?:Name)?=["']mx-pict["'][^>]*>\s*[+−▶◀◉▸▾]/u.test(source))) {
    report(path + " · replace the private tree icon with core.tree-marks from " + marks);
  }
  if (![panel + "/compare/StatusIcon.tsx", panel + "/compare/StatusDisk.tsx", diagrams + "/components/history/DiffCard/StatusIcon.tsx"].includes(path) &&
      (/\b(?:function|const)\s+(?:StatusDisk|StatusIcon)\b/.test(source) ||
       /class(?:Name)?=["'][^"']*\bmx-(?:disk|status-disk)\b[^"']*["'][^>]*>\s*(?:[+~=−-]|\{sign\})/u.test(source))) {
    report(path + " · use panel.status StatusDisk or StatusIcon from @maxitor/panel and " + disks);
  }
  if (/@maxitor\/panel/.test(source) || path === panel + "/content/button.css") {
    for (const variant of matches(source, /(?:<Button\b[^>]*?\bvariant\s*=|\[data-variant=)\s*["']([\w-]+)["']/g)) {
      if (!entries.get("panel.button")?.variants.includes(variant)) report(path + " · unknown variant " + variant + " · use a registered panel.button variant");
    }
  }
}

function publicFiles(read, api, report) {
  const paths = new Set();
  for (const root of ["packages/maxitor-panel", tokens]) {
    const file = root + "/package.json";
    const manifest = JSON.parse(read(file));
    for (const [key, output] of Object.entries(manifest.exports)) {
      const path = join(root, output.default ?? output);
      const name = manifest.name + key.slice(1);
      const item = api.find(e => e.path === path);
      if (item && item.package !== name || output.types && item?.types !== join(root, output.types)) {
        report(file + " · update the public binding of " + name + " in " + inventories[0]);
      }
      paths.add(path);
    }
  }
  for (const item of api) if (!paths.has(item.path)) report(inventories[0] + " · remove stale public binding for " + item.path);
  return paths;
}

// An old ID remains resolvable for historical examples. Active callers use the successor.
// The two catalog descriptions must point at a common producer, with no second public renderer.
function checkReplacements(data, before, entries, registrations, report) {
  const successor = new Map();
  for (const [index, group] of data.entries()) {
    const path = inventories[index];
    for (const entry of group.entries) {
      for (const id of entry.replaces ?? []) {
        const previous = entries.get(id);
        if (!previous || successor.has(id)) report(path + " · retain " + id + " with one replacement in replaces");
        else if (!previous.sources.some(earlier => entry.sources.some(source => earlier.path === source.path &&
          source.symbols.some(symbol => earlier.symbols.includes(symbol))))) {
          report(path + " · remove the separate renderer for " + id + " and link its history to the producer of " + entry.id);
        }
        successor.set(id, entry.id);
      }
    }
  }
  for (const [id, item] of before) {
    if (!entries.has(id)) report(inventories.join(", ") + " · retain " + id + " and name its replacement in replaces");
    for (const old of item.replaces ?? []) if (!successor.has(old)) report(inventories.join(", ") + " · preserve replacement history for " + old);
  }
  if (!successor.size) return;
  function active(path, id) {
    if (successor.has(id)) report(path + " · migrate the live reference to " + id + " to " + successor.get(id));
  }
  for (const [index, group] of data.entries()) {
    const path = inventories[index];
    for (const {from, to} of group.references) if (!successor.has(from)) active(path, to);
    for (const item of group.exports ?? []) for (const id of [...Object.keys(item.bindings ?? {}), ...item.styles ?? []]) active(path, id);
    for (const family of group.families ?? []) for (const id of [family.entry, ...family.controls, ...family.viewer ?? []]) active(path, id);
    for (const id of Object.values(group.shared ?? {}).flat()) active(path, id);
  }
  for (const {path, design} of registrations) {
    for (const subject of design.subjects) for (const id of subject.entries ?? []) active(path, id);
  }
}

function checkComponent(entry, variant, path, examples, registrations, read, report) {
  const candidates = registrations.flatMap(record => (record.design.subjects ?? []).filter(subject =>
    subject.kind === "component" && subject.provides?.some(output =>
      output.entry === entry.id && (!output.variants || output.variants.includes(variant))))
    .map(subject => ({subject, file:record.path})));
  const label = entry.id + (variant ? " variant " + variant : "");
  if (candidates.length !== 1) {
    report(path + " · register " + label + " once in component.provides in design.json and obtain a component decision");
    return;
  }
  const {subject, file} = candidates[0];
  const binding = catalog + "/" + renderers[examples[entry.id]?.renderer] + ".tsx";
  const guide = "docs/design-system/" + entry.group + ".md";
  if (!entry.sources.some(source => subject.implementation?.includes(source.path))) report(file + " · include the producer for " + label + " in implementation");
  if (!subject.bindings?.includes(binding)) report(file + " · bind " + label + " to " + binding);
  if (!subject.usage?.includes(guide)) report(file + " · declare usage for " + label + " in " + guide);
  if (!subject.tests?.some(test => test.paths?.some(testPath =>
    /(?:\.test\.[cm]?[jt]sx?$|\/scripts\/[^/]+\.mjs$)/.test(testPath) && read(testPath)))) {
    report(file + " · include a producer regression test for " + label + " in tests.paths");
  }
}

export function checkSources(root, {base, files, changed, registrations = []} = {}) {
  const problems = new Set();
  const report = problem => problems.add(problem);
  const git = (...args) => execFileSync("git", args, {cwd:root, encoding:"utf8", stdio:["ignore", "pipe", "pipe"]});
  const cache = new Map();
  function read(path) {
    if (!cache.has(path)) {
      if (!path || path.startsWith("/") || path.split("/").includes("..")) throw Error("Use a repository-relative path for " + path);
      try {
        const file = realpathSync(join(root, path));
        if (!file.startsWith(root + sep)) throw Error("Outside the repository");
        cache.set(path, readFileSync(file, "utf8"));
      } catch {
        report(path + " · restore the missing or unreadable design source inside the repository");
        cache.set(path, "");
      }
    }
    return cache.get(path);
  }

  try {
    root = realpathSync(root);
    files ??= git("ls-files", "-co", "--exclude-standard", "-z").split("\0").filter(Boolean);
    const previous = new Set(base ? git("ls-tree", "-r", "--name-only", "-z", base).split("\0") : []);
    const edits = new Set(changed ?? (base ? git("diff", "--name-only", "-z", base).split("\0") : []));
    const prior = path => previous.has(path) ? git("show", base + ":" + path) : "";
    const data = inventories.map(path => JSON.parse(read(path)));
    const entries = new Map(data.flatMap(group => group.entries).map(entry => [entry.id, entry]));
    const owners = new Map();
    const before = new Map(inventories.filter(path => previous.has(path)).flatMap(path => JSON.parse(prior(path)).entries.map(entry => [entry.id, entry])));
    const examples = checkExamples(root, entries, read, report);
    const additions = new Map();
    const admit = (entry, variant, path) => additions.set(entry.id + "/" + (variant ?? ""), [entry, variant, path]);

    checkReplacements(data, before, entries, registrations, report);
    for (const entry of entries.values()) {
      const old = before.get(entry.id);
      if (before.size && !old) admit(entry, null, entry.sources[0].path);
      if (old) for (const variant of entry.variants) if (!old.variants.includes(variant)) admit(entry, variant, entry.sources[0].path);
      for (const {path, symbols} of entry.sources) {
        const source = uncomment(read(path));
        for (const symbol of symbols) {
          if (!source.includes(symbol)) report(path + " · restore " + entry.id + " source " + symbol + " or update its owner");
          owners.set(path + "#" + symbol, entry);
        }
      }
    }

    const excluded = new Set();
    for (const {path, symbols, reason} of data.flatMap(group => group.exclusions)) {
      if (!reason?.trim() || !symbols.length) report(path + " · document the specific nonvisual exports and reason in " + catalog + "/catalog");
      const source = uncomment(read(path));
      const names = exported(source, true);
      for (const name of symbols) {
        if (!names.has(name)) report(path + " · remove stale exclusion for " + name);
        if (/\.[jt]sx$/.test(path) && exported(source, false).has(name) &&
            !["DomainLegend", "CollapsibleLegendPanel", "ViewerTestPage"].includes(name) &&
            /(?:return\s*\(?|=>\s*\(?)\s*<[A-Za-z]/.test(source)) {
          report(path + " · register the rendered component " + name + " instead of excluding it as a helper");
        }
        excluded.add(path + "#" + name);
      }
    }

    const api = data[0].exports;
    const publicPaths = publicFiles(read, api, report);
    for (const path of new Set([...files, ...publicPaths])) {
      const producer = roots.some(folder => path.startsWith(folder + "/")) || publicPaths.has(path);
      if (!producer && !/^packages\/.*\/(?:web|src)\//.test(path) && !/^specs\/.*\/mockup\//.test(path)) continue;
      if (!/\.(?:css|html|[cm]?[tj]sx?)$/.test(path) || /(?:\.test\.|\/tests?\/|\/node_modules\/|\/\.next\/)/.test(path)) continue;
      const source = uncomment(read(path));
      checkConsumer(path, source, entries, report);
      if (!producer) continue;
      const compare = base && (edits.has(path) || !previous.has(path));
      const old = compare ? uncomment(prior(path)) : "";
      const publicApi = publicPaths.has(path);
      const item = api.find(def => def.path === path);
      const declared = exported(source, publicApi);
      const existing = compare ? exported(old, publicApi) : null;
      const bindings = new Map();
      for (const [id, symbols] of Object.entries(item?.bindings ?? {})) {
        const entry = entries.get(id);
        for (const name of symbols) {
          if (!declared.has(name) || !entry?.sources.some(s => s.symbols.includes(name)) || bindings.has(name)) {
            report(path + " · restore a single exported binding of " + name + " to " + id + " in " + inventories[0]);
          }
          bindings.set(name, entry);
        }
      }
      for (const name of declared) {
        const key = path + "#" + name;
        if (excluded.has(key) || internal.get(path)?.includes(name)) continue;
        const entry = publicApi ? bindings.get(name) : owners.get(key);
        if (!entry) report(path + " · register " + name + " in " + catalog + "/catalog with its producer or classify a nonvisual helper explicitly");
        else if (compare && !existing.has(name) && (before.size || !extracted.get(path)?.includes(name))) admit(entry, null, path);
      }
      if (publicApi && path.endsWith(".css")) {
        if (!item?.styles?.length || item.styles.some(id => !entries.has(id))) report(path + " · bind public styles to catalog entries in " + inventories[0]);
      }
      if (path.startsWith(tokens + "/") && path.endsWith(".css")) {
        const existingTokens = new Set(matches(old, /(--mx-[\w-]+)\s*:/g));
        for (const name of matches(source, /(--mx-[\w-]+)\s*:/g)) {
          const owner = owners.get(path + "#" + name);
          if (!owner) report(path + " · register " + name + " under its foundation in " + inventories[0]);
          else if (compare && !existingTokens.has(name)) admit(owner, name, path);
        }
      }
      const earlier = compare ? variants(path, old) : {};
      for (const [id, values] of Object.entries(variants(path, source))) {
        const entry = id ? entries.get(id) : [...entries.values()].find(e => e.sources.some(s => s.path === path));
        if (["panel.button", "panel.icon", "tokens.palette", "tokens.tones", "core.tree-marks"].includes(id)) {
          for (const variant of entry?.variants ?? []) if (!values.includes(variant)) report(path + " · restore " + id + " variant " + variant);
        }
        if (!values.length) report(path + " · restore the supported variants for " + id);
        for (const value of values) {
          const label = entry?.variants.find(label => describes(entry.id, label, value));
          if (!label) report(path + " · register variant " + value + " for " + (entry?.id ?? "its catalog owner"));
          else if (compare && !earlier[id]?.includes(value)) admit(entry, label, path);
        }
      }
    }
    for (const [entry, variant, path] of additions.values()) checkComponent(entry, variant, path, examples, registrations, read, report);
    const checker = web + "/scripts/check-tokens.mjs";
    const result = spawnSync(process.execPath, [checker], {cwd:root, encoding:"utf8"});
    if (result.status !== 0) report(checker + " · use values from " + tokens + "/tokens.css\n" + result.stderr.trim());
  } catch (error) {
    report(catalog + "/catalog · restore the readable producer inventory and inputs · " + error.message);
  }
  return [...problems].sort();
}
