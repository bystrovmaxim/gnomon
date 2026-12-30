import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const require = createRequire(import.meta.url);
const { NextRequest } = require("next/server");
const cookie = "__Host-maxitor_session";
const example = "/design-system/examples/panel.choice-filter";
const navigation = { rsc: "1", "next-router-state-tree": "[]", "next-url": "/design-system" };

function session(seconds: number) {
  const exp = Math.floor(Date.now() / 1000) + seconds;
  return `fixture.${Buffer.from(JSON.stringify({ exp })).toString("base64url")}.test`;
}

// As in reference-gateway.test.ts, run the proxy against an isolated backend. Keep Next's cookie handling.
function harness() {
  const ts = require("typescript");
  const code = ts.transpileModule(readFileSync(new URL("../proxy.ts", import.meta.url), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const calls: { path: string; method: string; body: unknown }[] = [];
  const exports: any = {};
  const renewed = session(8 * 3600);
  runInNewContext(code, {
    exports, URL, Headers, Buffer, process: { env: {} },
    require: (id: string) => id === "./components/design-system/catalog" ? require("../components/design-system/catalog.ts") : require(id),
    fetch: async (url: string, init: RequestInit) => {
      const path = new URL(url).pathname;
      calls.push({ path, method: init.method!, body: JSON.parse(String(init.body)) });
      return path === "/api/v1/session/renew" ? Response.json({ session_token: renewed }) : Response.json({ error: "forbidden" }, { status: 403 });
    },
  });
  async function send(path: string, token?: string, method = "GET", headers: Record<string, string> = {}) {
    const request = new NextRequest(new URL(path, "https://site.test"), {
      method, headers: token ? { cookie: cookie + "=" + token, ...headers } : headers,
    });
    const response = await exports.proxy(request);
    return { response, request };
  }
  return { calls, send, renewed };
}

test("catalog documents, frames and client transitions skip session renewal and cookie writes", async () => {
  const { calls, send } = harness();
  for (const token of [undefined, session(7 * 3600), session(60)]) {
    for (const method of ["GET", "HEAD"]) {
      for (const [path, headers] of [
        ["/design-system", { "sec-fetch-dest": "document" }],
        [example, { "sec-fetch-dest": "iframe" }],
        [example + "?sample=empty", { "sec-fetch-dest": "document" }],
        ["/design-system?_rsc=index", navigation],
        [example + "?author=mina&_rsc=filter", navigation],
        ["/design-system/examples/core.scale?at=2026-04-14&_rsc=time", navigation],
      ] as const) {
        const { response, request } = await send(path, token, method, headers);
        assert.equal(response.headers.get("x-middleware-next"), "1", path);
        assert.equal(calls.length, 0, `${method} ${path} called the backend`);
        assert.equal(response.headers.has("set-cookie"), false, path);
        assert.equal(request.cookies.get(cookie)?.value, token, path);
      }
    }
  }
});

test("unknown and malformed example IDs return a local 404 on document and RSC reads", async () => {
  const { calls, send } = harness();
  for (const method of ["GET", "HEAD"]) {
    for (const id of ["panel.not-registered", "constructor", "panel%2Fchoice-filter", "panel.choice-filter%ZZ"]) {
      for (const headers of [{}, navigation]) {
        const path = "/design-system/examples/" + id + "?sample=panel.choice-filter";
        const { response } = await send(path, session(60), method, headers);
        assert.equal(response.status, 404, path);
        assert.equal(response.headers.has("set-cookie"), false, path);
      }
    }
  }
  assert.equal(calls.length, 0);
});

test("a protected page renews a due session on the request and in a secure response cookie", async () => {
  const { calls, send, renewed } = harness();
  const due = session(60);
  const { response, request } = await send("/w/orchard", due);
  assert.deepEqual(calls, [{ path: "/api/v1/session/renew", method: "POST", body: { session_token: due } }]);
  assert.equal(request.cookies.get(cookie).value, renewed);
  assert.equal(response.cookies.get(cookie).value, renewed);
  assert.equal(response.cookies.get(cookie).httpOnly, true);
  assert.equal(response.cookies.get(cookie).secure, true);
  assert.equal(response.cookies.get(cookie).sameSite, "lax");
  assert.equal(response.cookies.get(cookie).path, "/");
  await send("/w/orchard", renewed);
  assert.equal(calls.length, 1);
});

test("headers, query parameters, other paths and non-read methods retain the usual session policy", async () => {
  const { calls, send } = harness();
  const due = session(60);
  for (const path of [
    "/w/orchard?path=/design-system&_rsc=1", "/design-system-old", "/design-system/examples",
    "/design-system/examples/", example + "/nested", "/design-system/other", "/design-system%2Fexamples/panel.choice-filter",
  ]) {
    const { response } = await send(path, due, "GET", navigation);
    assert.ok(response.cookies.has(cookie), path);
  }
  for (const method of ["POST", "PUT", "DELETE", "OPTIONS"]) {
    for (const path of ["/design-system", example, "/design-system/examples/unknown"]) {
      const { response } = await send(path, due, method, navigation);
      assert.ok(response.cookies.has(cookie), method + " " + path);
    }
  }
  assert.ok(calls.every(call => call.path === "/api/v1/session/renew"));
});

test("gateway refusals, plugin routing and core API requests still precede the catalog", async () => {
  const { calls, send } = harness();
  const due = session(60);
  for (const path of ["/api/v1/gateway/pass", "/api/v1/gateway/%65xchange", "/p/not-valid", "/p/x/_next/file.js"]) {
    const { response } = await send(path + "?next=/design-system", due, "GET", navigation);
    assert.equal(response.status, 404, path);
  }
  assert.equal((await send("/api/v1/design-system", due)).response.headers.get("x-middleware-next"), "1");
  assert.equal(calls.length, 0);
  const { response } = await send("/p/notes/orchard/design-system", due, "GET", navigation);
  assert.equal(response.status, 403);
  assert.deepEqual(calls.map(call => call.path), ["/api/v1/gateway/pass"]);
});
