import assert from "node:assert/strict";
import { test } from "node:test";
import { paintOf, validLayout, windowScope, type WindowLayout } from "../src/windows/contract.ts";
import { passiveInput, sharedEditors } from "../src/windows/editorPaint.ts";
import { publicCaptions } from "../src/windows/captions.ts";

const controls = [{kind:"text" as const, label:"Subject", value:"Draft"}];
const layout: WindowLayout = {
  version:1,
  paints:[{padding:"6px 10px", borderRadius:"5px", backgroundColor:"rgb(255, 255, 255)"}],
  boxes:[
    {kind:"dialog", title:"Compose", rect:[11.25, -1, 340, 230], paint:0},
    {kind:"field", parent:0, field:0, rect:[30, 22, 260, 38], scroll:[15, 0]},
    {kind:"menu", title:"Options", rect:[43, 60.125, 85, 20]},
    {kind:"button", parent:2, text:"Save", rect:[0, 0, 85, 20]},
  ],
};

test("a measured stack needs bounded geometry, preceding containers and real control references", () => {
  assert(validLayout(layout, controls));
  for (const bad of [
    {parent:1}, {parent:2}, {parent:-1}, {parent:0.5}, {parent:undefined}, {field:1}, {paint:1},
    {rect:[0, 0, -2, 1]}, {rect:[0, 0, Infinity, 1]}, {rect:[0, 0, 1]}, {scroll:[0, NaN]},
  ]) {
    const copy = structuredClone(layout);
    Object.assign(copy.boxes[1], bad);
    assert(!validLayout(copy, controls), JSON.stringify(bad));
  }
  assert(!validLayout({...layout, version:2} as unknown as WindowLayout, controls));
  assert(!validLayout({...layout, boxes:Array(13).fill(layout.boxes[0])}, controls));
  assert(!validLayout({...layout, paints:Array(65).fill({})}, controls));
  assert(!validLayout({...layout, boxes:[]}, controls));
});

test("only the appearance allowlist reaches the renderer", () => {
  const styles = {
    ...layout.paints[0], color:"url(https://example.test/a)", fontFamily:"var(--content)", display:"none",
    position:"fixed", zIndex:"9999", backgroundImage:"url(x)", content:"Hello", onClick:"handler",
    opacity:"2", outline:"rgb(0, 95, 204) auto 1px", boxShadow:"rgba(0, 0, 0, 0.5) 0px 4px 10px 0px",
  };
  assert.deepEqual(paintOf(styles), {...layout.paints[0], outline:styles.outline, boxShadow:styles.boxShadow});
});

test("a transparent background has no paint even with nonzero RGB channels", () => {
  assert.deepEqual(paintOf({backgroundColor:"rgba(10, 20, 30, 0)"}), {});
  const tint = {backgroundColor:"rgba(10, 20, 30, 0.01)"};
  assert.deepEqual(paintOf(tint), tint);
});

test("a legacy caption must be a static UI literal from this document's cached public bundle", async () => {
  const requests: string[] = [];
  const origin = "https://stand.test";
  const doc = {
    baseURI:origin + "/",
    scripts:["", origin + "/private.js", "https://outside.test/_next/static/chunks/a.js",
      origin + "/_next/static/chunks/a.js?private=1", origin + "/_next/static/chunks/a.js",
      origin + "/_next/static/chunks/b.js"].map(src => ({src})),
    defaultView:{location:{origin}, fetch: async (url: URL, init: RequestInit) => {
      requests.push(url.pathname);
      assert.deepEqual(init, {cache:"only-if-cached", mode:"same-origin", redirect:"error"});
      const trusted = url.pathname.endsWith("a.js");
      return new Response(trusted ? '{children:"Help",value:"Draft"}' : '{children:"Private"}',
        {headers:{"content-type":"application/javascript", "cache-control":trusted ? "public, immutable" : "private"}});
    }},
  } as unknown as Document;
  const labels = publicCaptions(doc, () => {});
  await new Promise(resolve => setImmediate(resolve));
  publicCaptions(doc, () => {});
  assert.deepEqual([...labels], ["Help"]);
  assert.deepEqual(requests, ["/_next/static/chunks/a.js", "/_next/static/chunks/b.js"]);
});

test("a previous page, comparison side or moment cannot supply a new frame", () => {
  const key = (suffix: string) => windowScope(new URL("https://stand.test/p/documents/" + suffix));
  const current = key("article?_side=a&at=now");
  assert.equal(current, key("article/?at=now&_side=a"));
  assert.notEqual(current, key("other?_side=a&at=now"));
  assert.notEqual(current, key("article?_side=b&at=now"));
  assert.notEqual(current, key("article?_side=a&at=yesterday"));
});

test("a passive controlled editor restores the visible segment without focus or an input event", () => {
  assert.deepEqual(passiveInput(false, [15, 42]), {});
  const node = {scrollLeft:0, scrollTop:0} as HTMLInputElement;
  const passive = passiveInput(true, [61, 5]);
  assert.equal(passive.readOnly, true);
  assert.equal(passive["data-follow-focus"], "");
  passive.ref!(node);
  assert.deepEqual(node, {scrollLeft:61, scrollTop:5});
  passive.ref!(null);
  const inactive = passiveInput(true);
  assert.equal(inactive["data-follow-focus"], undefined);
  inactive.ref!(node);
  assert.deepEqual(node, {scrollLeft:0, scrollTop:0});
});

test("only an ordinary automatic focus outline is replaced and all sharing styles are released", () => {
  for (const mode of ["automatic", "custom", "shadow", "forced"]) {
    const attributes = new Map();
    const editor = {
      setAttribute:(key, value) => attributes.set(key, value),
      removeAttribute:key => attributes.delete(key),
    };
    const sheet = {
      isConnected:false, sheet:{cssRules:[{}, {style:{}}]},
      remove() { this.isConnected = false; },
    };
    const doc = {
      activeElement:editor, createElement:() => sheet,
      head:{appendChild() { sheet.isConnected = true; }},
      defaultView:{
        matchMedia:() => ({matches:mode === "forced"}),
        getComputedStyle:() => ({outlineStyle:mode === "custom" ? "solid" : "auto",
          boxShadow:mode === "shadow" ? "0 0 1px" : "none", outlineColor:"blue"}),
      },
    };
    const sharing = sharedEditors(doc as unknown as Document);
    sharing.prepare(editor as unknown as HTMLElement);
    assert.equal(attributes.get("data-mx-window-editor"), mode === "automatic" ? "ring" : "");
    assert(sheet.isConnected);
    sharing.releaseMissing(new Set());
    assert(!sheet.isConnected);
    assert.equal(attributes.size, 0);
  }
});
