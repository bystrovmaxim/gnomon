import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const require = createRequire(new URL("../../maxitor/maxitor-core/web/package.json", import.meta.url));
const ts = require("typescript");

// Follow the document option through the actual provider and card hook, including storage subscriptions.
function mount(persistCardPreference?: boolean) {
  const calls: string[] = [];
  let stored = "off";
  const sessionStorage = {
    getItem(key: string) { calls.push("read " + key); return stored; },
    setItem(key: string, value: string) { calls.push("write " + key); stored = value; },
  };
  const window = new EventTarget() as EventTarget & {parent:EventTarget};
  const cleanups: (() => void)[] = [];
  let mounted = false, cursor = 0;
  let panel: any;
  const state: unknown[] = [];
  const modules: Record<string, unknown> = {
    "react/jsx-runtime": require("react/jsx-runtime"),
    react: {
      ...require("react"),
      useRef: (current: unknown) => ({current}),
      useMemo: (read: () => unknown) => read(),
      useCallback: (fn: unknown) => fn,
      useContext: () => panel,
      useState(initial: unknown) {
        const i = cursor++;
        if (!mounted) state[i] = initial;
        return [state[i], (value: unknown) => {state[i] = value;}];
      },
      useEffect(effect: () => void | (() => void)) {
        if (mounted) return;
        const cleanup = effect();
        if (cleanup) cleanups.push(cleanup);
      },
    },
    "next/navigation": {usePathname: () => "/sample/page", useSearchParams: () => new URLSearchParams(), useRouter: () => ({})},
    "../protocol": {cameraScope: () => "sample"},
  };
  function load(name: string) {
    const source = readFileSync(new URL("../src/" + name + ".tsx", import.meta.url), "utf8");
    const code = ts.transpileModule(source, {compilerOptions: {
      target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX,
    }}).outputText;
    const exports: Record<string, any> = {};
    runInNewContext(code, {exports, window, sessionStorage, require:(id: string) => modules[id] ?? {}});
    return exports;
  }
  const provider = load("PanelProvider");
  modules["./PanelProvider"] = modules["../PanelProvider"] = provider;
  const root = load("PanelDocument").PanelDocument({persistCardPreference});
  const element = root.props.children.props.children.props.children;
  window.parent = window;
  panel = element.type(element.props).props.value;
  const {useAnchoredCards} = load("content/AnchoredCards");
  const render = () => { cursor = 0; return useAnchoredCards(); };
  render();
  mounted = true;
  function storage() {
    window.dispatchEvent(Object.assign(new Event("storage"), {storageArea:sessionStorage, key:"maxitor.personalCards"}));
  }
  return {calls, render, storage, unmount:() => cleanups.forEach(cleanup => cleanup())};
}

test("by default a document restores, saves and watches the personal card switch until unmount", () => {
  const page = mount();
  assert.equal(page.render().enabled, false);
  page.render().setEnabled(true);
  page.storage();
  assert.equal(page.render().enabled, true);
  page.unmount();
  page.storage();
  assert.deepEqual(page.calls, ["read maxitor.personalCards", "write maxitor.personalCards", "read maxitor.personalCards"]);
});

test("a local card switch never consults storage and resets in a fresh document", () => {
  const page = mount(false);
  assert.equal(page.render().enabled, true);
  page.render().setEnabled(false);
  assert.equal(page.render().enabled, false);
  page.storage();
  page.unmount();
  assert.deepEqual(page.calls, []);
  const fresh = mount(false);
  assert.equal(fresh.render().enabled, true);
  fresh.unmount();
});
