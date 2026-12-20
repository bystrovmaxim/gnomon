import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createRequire} from "node:module";
import {test} from "node:test";
import {runInNewContext} from "node:vm";

// Use the real exchange and stream handling. Replace only the Next runtime and the internal HTTP endpoint.
function harness() {
  const ts = createRequire(import.meta.url)("typescript");
  const code = ts.transpileModule(readFileSync(new URL("../proxy.ts", import.meta.url), "utf8"), {
    compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022},
  }).outputText;
  const calls: Array<{body: string; scope: string}> = [];
  const exports: any = {};
  const NextResponse = {
    rewrite: (url: URL, init: object) => ({url, ...init, headers: new Headers()}),
    json: (_value: unknown, options: object) => options,
  };
  runInNewContext(code, {
    exports, URL, Headers, Buffer, process: {env:{}}, require: () => ({NextResponse}),
    fetch: async (url: string, options: RequestInit) => {
      assert.ok(url.endsWith("/api/v1/gateway/exchange"));
      calls.push(JSON.parse(String(options.body)));
      return Response.json({address: "http://recipient", token: "delegated"});
    },
  });
  return {
    calls,
    async send(suffix: string, body?: string, headers: Record<string,string> = {}) {
      const nextUrl = new URL("/p/catalog/api/atlas/references/v1/" + suffix, "https://site");
      const incoming = new Request(nextUrl, {
        method: body ? "POST" : "GET", body, headers: {authorization: "Bearer original", ...headers},
      });
      return {incoming, response: await exports.proxy(Object.assign(incoming, {nextUrl, cookies:{get: () => undefined}}))};
    },
  };
}

test("reference exchange binds unchanged bytes and leaves the body stream for Next", async () => {
  const {calls, send} = harness();
  const text = '{ "key": "team/7" }\n';
  const {incoming, response} = await send("reserve", text);
  assert.equal(calls.length, 1);
  assert.equal(Buffer.from(calls[0].body, "base64").toString("utf8"), text);
  assert.equal(await incoming.text(), text);
  assert.equal(response.request.headers.get("authorization"), "Bearer delegated");
  const suffix = "targets/item?key=team%252F7&source=card&relation=link";
  const read = await send(suffix);
  assert.ok(calls[1].scope.endsWith(suffix));
  assert.ok(read.response.url.href.endsWith(suffix));
  assert.equal(calls[1].body, "");
});

test("oversized requests and identity headers stop before token exchange", async () => {
  const {calls, send} = harness();
  for (const key of ["x-user-id", "x-maxitor-organization", "x-plugin-id", "cookie", "content-encoding"]) {
    assert.equal((await send("reserve", "{}", {[key]:"forged"})).response.status, 401);
  }
  assert.equal((await send("reserve", "a".repeat(65537))).response.status, 422);
  assert.equal(calls.length, 0);
});
