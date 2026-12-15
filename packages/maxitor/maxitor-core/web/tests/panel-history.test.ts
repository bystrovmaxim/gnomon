import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import { runInNewContext } from "node:vm";
import * as address from "../lib/address.ts";

const ts = createRequire(import.meta.url)("typescript");
const compiled = ts.transpileModule(readFileSync(new URL("../components/frame/PageFrame.tsx", import.meta.url), "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;

// Keep one iframe mounted while the panel's navigation and the shell's route commit arrive independently.
function mount() {
  const hooks: any[] = [], locations: string[] = [];
  let cursor = 0, receive: (event: any) => void, history: unknown = null;
  const effects: Array<() => void> = [];
  const effect = (run: () => void, deps: unknown[]) => {
    const previous = hooks[cursor];
    hooks[cursor++] = deps;
    if (!previous || deps.some((value, i) => !Object.is(previous[i], value))) effects.push(run);
  };
  const window = {
    location: { origin: "http://localhost" }, setTimeout() {}, dispatchEvent() {},
    addEventListener(name: string, listener: typeof receive) { if (name === "message") receive = listener; },
  };
  const contentWindow = { postMessage(message: any) { if (message.type === "panel.location") locations.push(message.path); } };
  const scale = { giveHistory: (next: unknown) => { history = next; } };
  const modules: Record<string, unknown> = {
    react: {
      useState(value: any) {
        const i = cursor++;
        if (!(i in hooks)) hooks[i] = value;
        return [hooks[i], (next: unknown) => { hooks[i] = next; }];
      },
      useRef: (current: unknown) => hooks[cursor++] ??= { current },
      useMemo: (read: () => unknown) => read(), useCallback: (fn: unknown) => fn, useContext: () => null,
      useLayoutEffect: effect, useEffect: effect,
    },
    "react/jsx-runtime": { jsx(type: string, props: any) {
      if (type === "iframe") props.ref.current = { contentWindow, dataset: {} };
    }, jsxs() {} },
    "next/navigation": { useRouter: () => ({ push() {} }) },
    "@maxitor/panel/collaboration": { tabContext: () => ({}), watchTab() {} },
    "@maxitor/panel/address": { changedReserved: () => [] },
    "@maxitor/panel/protocol": {
      cameraScope: () => "", trusted: () => true, pageMessage: (data: unknown) => data,
      checkHistory: (kept: unknown) => ({ kept, refused: [] }),
    },
    "@/components/scale/bridge": { useScale: () => scale },
    "@/lib/address": address,
  };
  const exports: any = {};
  runInNewContext(compiled, { exports, require: (id: string) => modules[id] ?? {}, window, Event, process });
  let committed: string | undefined;
  function render(path: string) {
    cursor = 0;
    exports.PageFrame({ owner: "notes", code: "org", address: { path, query: {}, at: null }, pathNames: [] });
    if (committed !== path) history = null; // Frame clears the previous page's scale on commit.
    committed = path;
    effects.splice(0).forEach(run => run());
    return history;
  }
  return { render, locations, send: (data: unknown) => receive({ data }) };
}

const draft = "/items/one", published = draft + "/published";
const setup = { read: "list_published_notes", milestones: "list_note_history" };

for (const early of [true, false]) {
  test(`the panel can send Published history ${early ? "before" : "after"} the shell changes page`, () => {
    const { render, locations, send } = mount();
    render(draft);
    send({ type: "panel.ready", shell: true });
    render(draft);
    send({ type: "panel.navigate", path: published, query: {}, mode: "push" });
    if (!early) render(published);
    send({ type: "panel.history", history: setup });
    if (early) assert.equal(render(draft), null, "Published history reached the previous page");
    assert.equal(render(published), setup);
    assert.deepEqual(locations, [], "the shell sent the panel back to its previous page");
    assert.equal(render(draft), null);
    assert.deepEqual(locations, [draft], "Back must still reach the panel");
  });
}
