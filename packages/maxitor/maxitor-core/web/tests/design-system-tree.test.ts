import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import { runInNewContext } from "node:vm";
import * as address from "../lib/address.ts";
import * as levels from "../lib/levels.ts";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const source = (path: string) => ts.transpileModule(readFileSync(new URL("../" + path, import.meta.url), "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;
const tree = source("components/frame/Tree.tsx");
const nodes = source("lib/tree.ts");
const sample = source("components/design-system/ExampleTree.tsx");

// Retain the tree's state between renders and run the real ListBranch handlers.
function mount(state = "default", at: string | null = null, workspace = false) {
  const requests: string[] = [], chosen: string[] = [];
  let parts = {}, branch: any;
  const modules: Record<string, unknown> = {
    react: {
      useMemo: (read: () => unknown) => read(), useCallback: (fn: unknown) => fn,
      useRef: (current: unknown) => ({current}), useEffect() {}, useLayoutEffect() {},
      useState: () => [parts, (update: (was: object) => object) => { parts = update(parts); }],
    },
    "react/jsx-runtime": {
      jsx(type: any, props: any) {
        if (props.load && props.node?.each) branch = {type, props};
        return {type, props};
      },
      jsxs: (type: any, props: any) => ({type, props}),
    },
    "./useBranchView": {useExpandedBranches: () => () => true},
    "@/components/frame/treeMarks": {TreeMark: {}},
    "@/lib/address": address, "@/lib/levels": levels,
  };
  function load(code: string) {
    const exports: any = {};
    runInNewContext(code, {exports, require: (id: string) => modules[id] ?? {}, URLSearchParams,
      fetch: async (url: string) => { requests.push(url); return {ok: true, json: async () => ({entries: [], next: null})}; },
    });
    return exports;
  }
  modules["@/lib/tree"] = load(nodes);
  modules["@/components/frame/Tree"] = load(tree);
  const { ExampleTree } = load(sample);
  const render = () => {
    const {type, props} = ExampleTree({entry: "core.tree-list", state, at, branches: {}, page: "Published",
      onPage: (page: string) => chosen.push(page), onChosen() {}});
    if (workspace) delete props.local;
    type(props);
    return branch.type(branch.props);
  };
  render();
  const start = () => branch.props.load(branch.props.node, branch.props.scope, null);
  return {start, render, requests, chosen};
}

test("a sample list retries, appends the next group and selects a local page without a gateway or a link", async () => {
  const {start, render, requests, chosen} = mount("error");
  await start();
  assert.deepEqual(requests, []);
  const failure = render();
  assert.equal(failure.props.role, "alert");
  failure.props.children[1].props.onClick();
  await new Promise(resolve => setImmediate(resolve));
  const [first, , more] = render().props.children;
  assert.equal(first.length, 50);
  more.props.onClick();
  await new Promise(resolve => setImmediate(resolve));
  const [items, , done] = render().props.children;
  assert.equal(items.length, 52);
  assert.equal(done, null);
  const last = items.at(-1).props.children[0];
  assert.equal(last.type, "button");
  last.props.onClick();
  assert.deepEqual(chosen, ["Review 52"]);
  assert.deepEqual(requests, []);
});

test("workspace lists still use the gateway with the selected moment and page size", async () => {
  const {start, requests} = mount("default", "2026-04-14", true);
  await start();
  assert.deepEqual(requests, ["/p/sample/api/sample/lists/reviews?at=2026-04-14&limit=50"]);
});
