import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import { runInNewContext } from "node:vm";
import * as optional from "../lib/optional-page.ts";
import * as address from "../lib/address.ts";

const ts = createRequire(import.meta.url)("typescript");
const compiled = ts.transpileModule(readFileSync(new URL("../components/frame/PageFrame.tsx", import.meta.url), "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;

// Keep one iframe mounted while the panel's navigation and the shell's route commit arrive independently.
function mount(check: () => Promise<string> = async () => "ready", bindings: Record<string, string> = {}) {
  const installations = (owner: string) => bindings[owner] ? {[owner]: bindings[owner]} : {};
  const frames: string[] = [], restored: unknown[] = [];
  const pushes: string[] = [], calls: unknown[] = [];
  const source = {source: "", tab: "A", tab_revision: 0, view: 1};
  let rechecks = 0;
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
  const contentWindow = { postMessage(message: any) { if (message.type === "panel.location") { locations.push(message.path); restored.push(message.query); } } };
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
      if (type === "iframe") { frames.push(props.src); props.ref.current = { contentWindow, dataset: {}, isConnected: true }; }
    }, jsxs() {} },
    "next/navigation": { useRouter: () => ({ push(href: string) { pushes.push(href); } }) },
    "@maxitor/panel/collaboration": { tabContext: () => ({}), watchTab() {} },
    "@maxitor/panel/address": { changedReserved: () => [] },
    "@maxitor/panel/protocol": {
      cameraScope: () => "", trusted: (event: MessageEvent, frame: unknown) => event.source === frame && event.origin === window.location.origin, pageMessage: (data: unknown) => data,
      checkHistory: (kept: unknown) => ({ kept, refused: [] }),
    },
    "@/components/scale/bridge": { useScale: () => scale },
    "@/lib/address": address,
    "@/lib/optional-page": optional,
    "@/app/actions": {checkPanelOpen: (...args: unknown[]) => {calls.push(args); return check();}},
  };
  const exports: any = {};
  runInNewContext(compiled, { exports, require: (id: string) => modules[id] ?? {}, window, Event, process });
  let committed: string | undefined;
  function render(path: string) {
    cursor = 0;
    source.source = "/notes" + (path === "/" ? "" : path);
    exports.PageFrame({ owner: "notes", code: "org", base: "/p/notes/org", address: { path, query: {}, at: null }, pathNames: [],
      authority: {installations, source: () => ({...source}), recheck: () => rechecks++}, canOpen: (other: string) => other === "board",
      itemScope: {item: "one"} });
    if (committed !== path) history = null; // Frame clears the previous page's scale on commit.
    committed = path;
    effects.splice(0).forEach(run => run());
    return history;
  }
  return { render, locations, pushes, source, calls, frames, restored, rechecks: () => rechecks,
    send: (data: unknown, sender = contentWindow, origin = window.location.origin) => receive({ data, source: sender, origin }) };
}

const draft = "/items/one", published = draft + "/published";
const setup = { read: "list_published_notes", milestones: "list_note_history" };

for (const early of [true, false]) {
  test(`the panel can send Published history ${early ? "before" : "after"} the shell changes page`, () => {
    const { render, locations, send } = mount();
    render(draft);
    render(draft); // Hydrate the iframe before sending its first trusted message.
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

test("the first render, optimistic route, Back and cross-plugin navigation keep the same installations", async () => {
  const frame = mount(undefined, {notes:"mine", board:"theirs"});
  frame.render("/");
  frame.render("/");
  assert.equal(frame.frames[0], "/p/notes/org?_installation_notes=mine");
  frame.send({type:"panel.ready", shell:true});
  frame.render("/");
  frame.send({type:"panel.navigate",path:draft,query:{},mode:"push"});
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(frame.pushes, ["/w/org/notes/items/one?_installation_notes=mine"]);
  frame.render(draft);
  assert.deepEqual(frame.locations, []);
  frame.render("/");
  assert.deepEqual(frame.locations, ["/"]);
  assert.deepEqual(frame.restored, [{_installation_notes:"mine"}]);
  frame.send({type:"panel.open",owner:"board",path:"/summary/one",query:{}});
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(JSON.stringify(frame.calls.at(-1)), JSON.stringify(["org","/board/summary/one",frame.source,{board:"theirs",notes:"mine"}]));
  assert.equal(frame.pushes.at(-1), "/w/org/board/summary/one?_installation_board=theirs");
});

test("the mounted panel rechecks only its own page and scope and never navigates on a stale decision", async () => {
  let finish!: (result: string) => void;
  const frame = mount(() => new Promise(resolve => {finish = resolve;}));
  frame.render(draft);
  frame.render(draft);
  const notice = {type: "panel.pageUnavailable", path: draft, scope: {item: "one"}};
  frame.send(notice, {postMessage() {}});
  frame.send(notice, undefined, "https://elsewhere.test");
  frame.send({...notice, path: published});
  frame.send({...notice, scope: {item: "two"}});
  assert.equal(frame.rechecks(), 0);
  frame.send(notice);
  assert.equal(frame.rechecks(), 1);
  const open = {type: "panel.open", owner: "board", path: "/summary/one", query: {}};
  frame.send({...open, owner: "unrelated"});
  frame.send(open, {postMessage() {}});
  assert.equal(frame.calls.length, 0);
  const flush = () => new Promise(resolve => setImmediate(resolve));
  frame.send(open);
  assert.equal(frame.calls.length, 1);
  assert.equal(JSON.stringify(frame.calls[0]), JSON.stringify(["org", "/board/summary/one", frame.source, {}]));
  frame.source.view++;
  finish("ready");
  await flush();
  for (const result of ["denied", "retry"]) {
    frame.send(open);
    finish(result);
    await flush();
  }
  assert.deepEqual(frame.pushes, []);
  frame.send(open);
  finish("ready");
  await flush();
  assert.deepEqual(frame.pushes, ["/w/org/board/summary/one"]);
  frame.send({type: "panel.navigate", path: published, query: {}, mode: "push"});
  finish("denied");
  await flush();
  assert.deepEqual(frame.locations, [draft]);
  assert.equal(frame.pushes.length, 1);
});
