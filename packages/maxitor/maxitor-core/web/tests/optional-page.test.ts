import assert from "node:assert/strict";
import { test } from "node:test";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { runInNewContext } from "node:vm";
import * as address from "../lib/address.ts";
import * as levels from "../lib/levels.ts";
import { transition, matchesNotice, currentFrame } from "../lib/optional-page.ts";

test("a confirmed denial wins over late loads, a lost branch wins over a late denial", () => {
  for (const source of ["denied", "removed"] as const) {
    const state = transition("open",source);
    assert.equal(state,"missing");
    for (const later of ["ready","denied","removed","retry","incomplete"] as const)
      assert.equal(transition(state,later), "missing");
  }
  assert.equal(transition("open","incomplete"),"open");
  assert.equal(transition("open","retry"),"retry");
  assert.equal(transition("retry","ready"),"open");
});

test("comparison frames reject an unrelated path, scope, window, origin or old view", () => {
  const left={},right={};
  for (const frame of [left,right]) {
    assert.ok(currentFrame(frame,frame,"https://site","https://site",4,4));
    assert.ok(!currentFrame({},frame,"https://site","https://site",4,4));
    assert.ok(!currentFrame(frame,frame,"https://other","https://site",4,4));
    assert.ok(!currentFrame(frame,frame,"https://site","https://site",4,5));
    const message={path:"/items/7",scope:{item_id:"7"}};
    assert.ok(matchesNotice(message,"/items/7",{item_id:"7"}));
    assert.ok(!matchesNotice(message,"/items/7",{item_id:"8"}));
    assert.ok(!matchesNotice(message,"/items/8",{item_id:"7"}));
    assert.ok(!matchesNotice(message,"/items/7",{}));
  }
});

// Exercise the proxy's real routing and headers, with only the Next transport replaced.
function gateway(status = 200) {
  const ts = createRequire(import.meta.url)("typescript");
  const source = readFileSync(new URL("../proxy.ts", import.meta.url), "utf8");
  const code = ts.transpileModule(source, {compilerOptions: {module: ts.ModuleKind.CommonJS}}).outputText;
  const calls: Array<{url: string; headers: Headers; body: any}> = [];
  const exports: any = {};
  const NextResponse = {
    next: () => ({status: 200}),
    json: (_data: unknown, options: object) => options,
    redirect: (url: URL, options: object) => ({url, ...options}),
    rewrite: (url: URL, init: object) => ({url, ...init, headers: new Headers()}),
  };
  runInNewContext(code, {
    exports, URL, Headers, process: {env: {}}, require: () => ({NextResponse}),
    fetch: async (url: string, options: any) => {
      calls.push({url, headers: new Headers(options.headers), body: JSON.parse(options.body)});
      return Response.json({address:"http://backend", token:"delegated"}, {status});
    },
  });
  const send = (path: string, method: string, headers: Record<string,string>, session = false) =>
    exports.proxy({nextUrl: new URL(path, "https://site"), method, headers: new Headers(headers),
      cookies: {get: () => session ? {value: "member"} : undefined}});
  return {calls, send};
}

test("a fresh object address keeps its owner and inherited list through reload and Back", () => {
  const ts = createRequire(import.meta.url)("typescript");
  const source = readFileSync(new URL("../lib/tree.ts", import.meta.url), "utf8");
  const code = ts.transpileModule(source, {compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022}}).outputText;
  const exports: any = {};
  runInNewContext(code, {exports, require: (name: string) => name === "@/lib/address" ? address : levels});
  const nodes = [
    {name:"records",owner:"catalog",installation_id:"original",each:{key:"id"},parent:"",scope:["id"],page:"/items/{id}"},
    {name:"summary",owner:"board",installation_id:"first",parent:"records",scope:["id"],page:"/summary/{id}"},
  ];
  const link = () => address.windowAddress("atlas", "board", "/summary/7", {view:"table"}, "today",
    exports.installationScope(nodes, "board", "/summary/7"));
  const old = link();
  nodes[0].installation_id = "replacement";
  const fresh = link();
  const read = (href: string) => {
    const url = new URL(href, "https://site");
    const page = address.readAddress(url.pathname, url.search)!;
    assert.equal(page.at, "today");
    assert.equal(page.query.view, "table");
    return address.linkInstallations(page.query);
  };
  assert.deepEqual(read(fresh), {catalog:"replacement",board:"first"});
  assert.deepEqual(read(old), {catalog:"original",board:"first"});
  assert.equal(address.windowAddress("atlas", "board", "/", {_installation_board:"first"}, null, read(fresh)), "/w/atlas/board");
});

test("the proxy keeps the original frame through page loads, API calls and list reads", async () => {
  const {send, calls} = gateway();
  const board = "207ad0ec-0368-4efb-925a-1e9fa8d2205a";
  const catalog = "207ad0ec-0368-4efb-925a-1e9fa8d2205b";
  const page = "/p/board/atlas/summary/7?_installation_board=" + board + "&_installation_catalog=" + catalog;
  const api = "/p/board/api/atlas/items";
  const referer = "https://site" + page;
  await send(page, "GET", {}, true);
  await send(api, "POST", {referer, origin: "https://site"}, true);
  await send("/p/board/atlas/summary/7", "GET", {referer, rsc:"1"}, true);
  for (const call of calls) assert.deepEqual(call.body.installations, {board,catalog});
  await send(page.replace(board, catalog), "GET", {referer, rsc:"1"}, true);
  assert.equal(calls.at(-1)?.body.installations.board, catalog);
  const list = await send(api, "GET", {"x-maxitor-installation":board}, true);
  assert.deepEqual(calls.at(-1)?.body.installations, {board});
  assert.equal(list.request.headers.has("x-maxitor-installation"), false);
  for (const other of [referer.replace("site","another"),referer.replace("atlas","elsewhere"),referer.replace("/board/","/catalog/"),"broken"]) {
    await send(api, "GET", {referer:other}, true);
    assert.equal(calls.at(-1)?.body.installations, undefined);
  }
  await send("/p/board/atlas/summary/7", "GET", {referer}, true);
  assert.equal(calls.at(-1)?.body.installations, undefined);
});

test("private checks stay internal and a token exchange preserves the actual method and query", async () => {
  const {send, calls} = gateway();
  for (const endpoint of ["pass","exchange","panel-open","member-page","panel%2Dopen/"])
    assert.equal((await send("/api/v1/gateway/" + endpoint, "POST", {})).status, 404);
  for (const endpoint of ["delegation/check","availability"])
    assert.equal((await send("/api/v1/gateway/" + endpoint, "POST", {})).status, 200);
  assert.equal(calls.length, 0);
  const scope = "/p/catalog/api/atlas/items?key=one%20two&sort=asc";
  const result = await send(scope, "PATCH", {authorization: "Bearer caller", cookie: "ignored"});
  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0].body, {plugin:"catalog", organization:"atlas", kind:"backend",
    method:"PATCH", write:true, scope, token:"caller"});
  assert.equal(calls[0].headers.has("cookie"), false);
  assert.equal(result.request.headers.has("cookie"), false);
  assert.equal(result.request.headers.get("authorization"), "Bearer delegated");
  assert.equal(result.headers.has("authorization"), false);
  assert.equal(result.url.href, "http://backend" + scope);
});

test("the proxy never retries a rejected decision without the page, method or tab", async () => {
  const {send,calls} = gateway(422);
  const headers = {"x-maxitor-tab":"tab","x-maxitor-tab-revision":"3"};
  const path = "/p/board/atlas/summary/7?mode=side";
  assert.equal((await send(path,"POST",headers,true)).status,403);
  assert.equal(calls.length,0);
  assert.equal((await send(path,"GET",headers,true)).status,404);
  assert.equal(calls.length,1);
  assert.deepEqual(calls[0].body,{plugin:"board",organization:"atlas",page:"/board/summary/7",asset:false,
    method:"GET",write:false,kind:"frontend",tab:"tab",tab_revision:3});
  await send("/p/catalog/api/atlas/items","POST",{authorization:"Bearer caller"});
  assert.equal(calls.length,2);
});

test("a worker and its import retain the authorized organization and static path", async () => {
  const {send,calls} = gateway();
  const headers = {"sec-fetch-dest":"worker", referer:"https://site/p/board/atlas/summary/7"};
  const worker = await send("/p/board/_next/static/work.js","GET",headers,true);
  assert.equal(worker.status,307);
  assert.equal(worker.url.pathname,"/p/board/atlas/_next/static/work.js");
  const body = await send(worker.url.pathname,"GET",headers,true);
  assert.equal(body.url.pathname,"/p/board/_next/static/work.js");
  assert.ok(calls.every(call => call.body.asset && !call.body.page && call.body.organization === "atlas"));
});

test("a single decision replaces both sides of an actual comparison and their titles", () => {
  const load = createRequire(import.meta.url);
  const ts = load("typescript");
  const {createElement} = load("react");
  const {renderToStaticMarkup} = load("react-dom/server");
  const moment = {mode: "side_by_side", at: null, from: "2026-01-01"};
  const opened = {node: {title: "Item Seven"}, scope: {item_id: "7"}};
  const modules: Record<string, unknown> = {
    "@/components/scale/bridge": {useScale: () => ({moment, milestoneOn: () => null, watermark:"2026-01-02"})},
    "@/lib/moment": {msOf: Date.parse, momentText: String},
    "@/lib/notes": {},
    "@/components/frame/PageFrame": {PageFrame: (props: any) => {
      assert.equal(props.itemScope, opened.scope);
      assert.equal(props.authority.state, "open");
      return createElement("iframe", {title: props.title, name: props.context.side});
    }},
    "@/lib/address": {}, "next/link": {default: "a"},
  };
  function component(file: string) {
    const source = readFileSync(new URL("../components/frame/" + file + ".tsx", import.meta.url), "utf8");
    const code = ts.transpileModule(source, {compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX}}).outputText;
    const exports: any = {};
    runInNewContext(code, {exports, require:(id:string) => modules[id] ?? load(id)});
    return exports;
  }
  modules["@/components/frame/SidePanels"] = component("SidePanels");
  const {Panel} = component("Panel");
  const render = (state: string) => renderToStaticMarkup(createElement(Panel, {authority:{state},
    owner:"board", code:"atlas", address:{owner:"board",path:"/summary/7",query:{},at:null},
    opened, dependencies:{}, histories:{board:{actions:[],compare:["side_by_side"]}}}));
  const page = render("open");
  assert.match(page, /name="a"/);
  assert.match(page, /name="b"/);
  for (const event of ["denied", "removed"] as const) {
    const gone = render(transition("open",event));
    assert.doesNotMatch(gone,/iframe|Item Seven/);
    assert.match(gone,/No such page/);
    assert.ok(gone.includes('href="/w/atlas"'));
  }
  assert.match(render("retry"),/Retry/);
  assert.doesNotMatch(render("retry"),/No such page|iframe/);
});
