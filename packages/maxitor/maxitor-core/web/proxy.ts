// packages/maxitor/maxitor-core/web/proxy.ts
// The core's gateway and its session keeper, in front of every request to the site.
//
//   /p/<name>/api/<organization>/**  ──► the plugin's backend    after PassRequestAction says it may pass
//   /p/<name>/<organization>/**      ──► the plugin's frontend   the same
//   /api/v1/gateway/pass, /exchange  ──► 404 from outside: only the gateway itself asks them, at the backend's address
//   /api/**                          ──► the core's backend (next.config.ts)
//   /design-system, listed examples ──► public reads with no session lookup or renewal
//   every other page                 ──► the core's pages; the session is renewed when half of it is gone
//
// A request to a plugin loses the core's cookies and any Authorization it came with; the plugin gets the token
// the core issued for it. Whether it may pass and with which roles is decided by the core's action, never here.
// A plugin's page lives only inside the right panel (spec 077, R12): opened as a document of its own it is sent to
// its panel address /w/<organization>/<name>/..., and no other site may frame it.
import { NextResponse, type NextRequest } from "next/server";
import { isExampleId } from "./components/design-system/catalog";

const SESSION_COOKIE = "__Host-maxitor_session";
const SESSION_SECONDS = 8 * 60 * 60;
const API = process.env.MAXITOR_CORE_API ?? "http://127.0.0.1:8020";
const PLUGIN_PATH = /^\/p\/([a-z][a-z0-9_]{0,30})\/(api\/)?([a-z0-9][a-z0-9-]{0,62})(?:\/|$)/;
// A plugin page's own scripts and styles: Next.js asks them under its basePath, with no organization in the path.
const PLUGIN_ASSET = /^\/p\/([a-z][a-z0-9_]{0,30})\/_next\//;
const DECISIONS = new Set(["/api/v1/gateway/pass", "/api/v1/gateway/exchange", "/api/v1/gateway/panel-open", "/api/v1/gateway/member-page"]);
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
const MAX_REFERENCE_BYTES = 65536;
const IDENTITY_HEADERS = /^x-(maxitor-|reference-|user-|plugin-|organization-|forwarded-user)/i;

type Pass = { address: string; token?: string };

function refused(status: number, error: string): NextResponse {
  return NextResponse.json({ error }, { status });
}

function forwardedFor(request: NextRequest): Record<string, string> {
  const forwarded = request.headers.get("x-forwarded-for");
  return forwarded ? { "x-forwarded-for": forwarded } : {};
}

// The site's own origin: the public address when the site stands behind another proxy, the request's otherwise.
function siteOrigin(request: NextRequest): string {
  const configured = process.env.MAXITOR_PUBLIC_URL;
  return configured ? new URL(configured).origin : request.nextUrl.origin;
}

/** A refused scope must never be retried as an unscoped request. */
function decision(path: string, headers: Record<string, string>, body: object) {
  return fetch(API + path, {
    method: "POST", headers: {"content-type": "application/json", ...headers},
    body: JSON.stringify(body), cache: "no-store", redirect: "error",
  });
}

// A backend request keeps the frame's installation even when a fresh installation now serves the same path.
// Shell requests (lists and history) carry their own captured id. The core compares every id with live access.
function requestInstallations(request: NextRequest, plugin: string, organization: string, kind: string): Record<string, string> {
  const captured: Record<string, string> = {};
  if (kind === "backend") {
    const id = request.headers.get("x-maxitor-installation");
    if (id !== null) return { [plugin]: id };
  }
  const read = (params: URLSearchParams) => params.forEach((value, key) => {
    const name = /^_installation_([a-z][a-z0-9_]{0,30})$/.exec(key)?.[1];
    if (name) captured[name] = value;
  });
  if (kind === "frontend") {
    read(request.nextUrl.searchParams);
    if (Object.keys(captured).length || request.headers.get("rsc") !== "1") return captured;
  }
  const source = referringPage(request, plugin);
  if (source?.page[3] === organization) read(source.query);
  return captured;
}

function askPass(request: NextRequest, session: string, plugin: string, organization: string, kind: string): Promise<Response> {
  const tab = request.headers.get("x-maxitor-tab");
  const revision = request.headers.get("x-maxitor-tab-revision") ?? "";
  const path = request.nextUrl.pathname;
  const root = "/p/" + plugin + "/" + organization;
  const asset = kind === "frontend" && (PLUGIN_ASSET.test(path) || path.startsWith(root + "/_next/static/"));
  const page = kind === "frontend" && !asset ? "/" + plugin + path.slice(root.length).replace(/\/$/, "") : null;
  const installations = asset ? {} : requestInstallations(request, plugin, organization, kind);
  return decision("/api/v1/gateway/pass", {cookie: `${SESSION_COOKIE}=${session}`, ...forwardedFor(request)}, {
    ...(Object.keys(installations).length ? { installations } : {}),
    plugin, organization, kind, asset, page, method: request.method, write: !SAFE_METHODS.has(request.method),
    tab, tab_revision: /^\d{1,15}$/.test(revision) ? Number(revision) : null,
  });
}

async function referenceBody(request: NextRequest): Promise<string | null> {
  if (Number(request.headers.get("content-length")) > MAX_REFERENCE_BYTES) return null;
  // Next rewrites the original stream. Only the bounded clone is submitted to exchange.
  const reader = request.clone().body?.getReader();
  if (!reader) return "";
  const chunks: Uint8Array[] = [];
  let length = 0;
  for (;;) {
    const part = await reader.read();
    if (part.done) return Buffer.concat(chunks, length).toString("base64");
    length += part.value.byteLength;
    if (length > MAX_REFERENCE_BYTES) {
      void reader.cancel();
      return null;
    }
    chunks.push(part.value);
  }
}

function askExchange(request: NextRequest, token: string, plugin: string, organization: string, kind: string, body?: string): Promise<Response> {
  return decision("/api/v1/gateway/exchange", forwardedFor(request), {
    token, plugin, organization, kind, method: request.method, write: !SAFE_METHODS.has(request.method),
    scope: request.nextUrl.pathname + request.nextUrl.search,
    ...(body === undefined ? {} : {body}),
  });
}

/** Only the site itself may lay a plugin's page in a frame. */
const FRAME_ANCESTORS = "frame-ancestors 'self'";

async function gateway(request: NextRequest, match: RegExpExecArray): Promise<NextResponse> {
  const [whole, plugin, api, organization] = match;
  const kind = api ? "backend" : "frontend";
  if (kind === "frontend" && request.headers.get("sec-fetch-dest") === "document") {
    const rest = request.nextUrl.pathname.slice(whole.replace(/\/$/, "").length);
    const panel = new URL(`/w/${organization}/${plugin}${rest}${request.nextUrl.search}`, siteOrigin(request));
    return NextResponse.redirect(panel, 303);
  }
  const session = request.cookies.get(SESSION_COOKIE)?.value;
  const bearer = /^Bearer (.+)$/.exec(request.headers.get("authorization") ?? "")?.[1];
  const reference = api && request.nextUrl.pathname.startsWith('/p/' + plugin + '/api/' + organization + '/references/v1/');
  let answer: Response;
  try {
    if (reference) {
      if (!bearer || request.headers.has("cookie") || request.headers.has("content-encoding")
          || Array.from(request.headers.keys()).some(key => IDENTITY_HEADERS.test(key))) {
        return refused(401, "unauthorized");
      }
      const body = await referenceBody(request);
      if (body === null) return refused(422, "invalid_reference_request");
      answer = await askExchange(request, bearer, plugin, organization, kind, body);
    } else if (session) {
      // A request carried by the browser's cookie must come from the site itself, or it may be forged elsewhere.
      const origin = request.headers.get("origin");
      if (!SAFE_METHODS.has(request.method) && origin !== siteOrigin(request)) return refused(403, "foreign_origin");
      answer = await askPass(request, session, plugin, organization, kind);
    } else if (bearer) {
      // A plugin calling a plugin it depends on, with the token it was given.
      answer = await askExchange(request, bearer, plugin, organization, kind);
    } else {
      return refused(401, "unauthorized");
    }
  } catch {
    return refused(502, "core_unreachable");
  }
  if (!answer.ok) {
    if (reference && answer.status === 422) return refused(422, "invalid_reference_request");
    if (answer.status === 403) return refused(403, (await answer.json()).error ?? "tab_write_refused");
    if (answer.status === 401) return refused(401, "unauthorized");
    if (answer.status >= 500) return refused(502, "not_running");
    return refused(404, "not_found");
  }
  const pass = (await answer.json()) as Pass;
  const headers = new Headers(request.headers);
  headers.delete("cookie");
  headers.delete("x-maxitor-tab");
  headers.delete("x-maxitor-installation");
  headers.delete("x-maxitor-tab-revision");
  headers.delete("authorization");
  if (pass.token) headers.set("authorization", `Bearer ${pass.token}`);
  // A worker's imports send the worker URL as their Referer. Preserve the
  // authorized organization in that URL. The plugin still serves its normal
  // static path. Both requests must pass the same gateway decision.
  let path = request.nextUrl.pathname;
  if (!api && request.method === "GET" && request.headers.get("sec-fetch-dest") === "worker") {
    const root = `/p/${plugin}`;
    if (path.startsWith(root + "/_next/static/")) {
      const address = new URL(request.nextUrl.href);
      address.pathname = root + "/" + organization + path.slice(root.length);
      return NextResponse.redirect(address, { status: 307, headers: { "cache-control": "private, no-store" } });
    }
    if (path.startsWith(root + "/" + organization + "/_next/static/")) {
      path = root + path.slice((root + "/" + organization).length);
    }
  }
  const target = new URL(`${path}${request.nextUrl.search}`, pass.address);
  const response = NextResponse.rewrite(target, { request: { headers } });
  response.headers.set("content-security-policy", FRAME_ANCESTORS);
  return response;
}

function expiresAt(token: string): number {
  try {
    const payload = JSON.parse(Buffer.from(token.split(".")[1] ?? "", "base64url").toString("utf8")) as { exp?: number };
    return payload.exp ?? 0;
  } catch {
    return 0;
  }
}

// Keeps an active session alive: when less than half of the token's eight hours is left, the backend's
// RenewSessionAction signs a new one, up to 30 days from signing in; a refused renewal ends the session.
async function keepSession(request: NextRequest): Promise<NextResponse> {
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  if (!token) return NextResponse.next();
  const left = expiresAt(token) - Date.now() / 1000;
  if (left > SESSION_SECONDS / 2) return NextResponse.next();
  let renewed: string | null = null;
  let ended = false;
  try {
    const answer = await fetch(`${API}/api/v1/session/renew`, {
      method: "POST",
      headers: { "content-type": "application/json", ...forwardedFor(request) },
      body: JSON.stringify({ session_token: token }),
      cache: "no-store",
    });
    if (answer.ok) renewed = ((await answer.json()) as { session_token: string }).session_token;
    else ended = answer.status === 401;
  } catch {
    return NextResponse.next();
  }
  if (renewed) {
    // The pages of this request already read the new token; the browser keeps it from the answer.
    request.cookies.set(SESSION_COOKIE, renewed);
    const response = NextResponse.next({ request });
    response.cookies.set(SESSION_COOKIE, renewed, { httpOnly: true, secure: true, sameSite: "lax", path: "/", maxAge: SESSION_SECONDS });
    return response;
  }
  if (ended) {
    request.cookies.delete(SESSION_COOKIE);
    const response = NextResponse.next({ request });
    // A "__Host-" cookie goes only with Secure and Path=/ again.
    response.cookies.set(SESSION_COOKIE, "", { httpOnly: true, secure: true, sameSite: "lax", path: "/", maxAge: 0 });
    return response;
  }
  return NextResponse.next();
}

/** The plugin page making the request, on this site and under the same plugin. */
function referringPage(request: NextRequest, plugin: string): { page: RegExpExecArray; query: URLSearchParams } | null {
  const referer = request.headers.get("referer");
  if (!referer) return null;
  let from: URL;
  try {
    from = new URL(referer);
  } catch {
    return null;
  }
  if (from.origin !== siteOrigin(request) && from.origin !== request.nextUrl.origin) return null;
  const page = PLUGIN_PATH.exec(from.pathname);
  if (!page || page[1] !== plugin || page[2]) return null;
  // The match keeps the asset's own path: only the plugin and the organization are taken from the page.
  page[0] = `/p/${plugin}/${page[3]}`;
  return { page, query: from.searchParams };
}

export async function proxy(request: NextRequest) {
  const path = request.nextUrl.pathname;
  let route: string;
  try {
    route = decodeURIComponent(path).replace(/\/+$/, "");
  } catch {
    return refused(404, "not_found");
  }
  if (DECISIONS.has(route) || (path.startsWith("/api/") && route !== path.replace(/\/+$/, "") && route.startsWith("/api/v1/gateway/"))) return refused(404, "not_found");
  const asset = PLUGIN_ASSET.exec(path);
  if (asset) {
    // The organization is the one of the page that asks for them, as its address names it; the gateway then checks
    // the session and the membership as for the page itself.
    const page = referringPage(request, asset[1])?.page;
    return page ? gateway(request, page) : refused(404, "not_found");
  }
  const plugin = PLUGIN_PATH.exec(path);
  if (plugin) return gateway(request, plugin);
  if (path.startsWith("/p/")) return refused(404, "not_found");
  if (path.startsWith("/api/")) return NextResponse.next();
  // RSC and document reads share the same exact paths. Query strings and headers do not grant access.
  if (request.method === "GET" || request.method === "HEAD") {
    if (path === "/design-system") return NextResponse.next();
    const example = /^\/design-system\/examples\/([^/]+)$/.exec(path);
    if (example) return isExampleId(example[1]) ? NextResponse.next() : refused(404, "not_found");
  }
  return keepSession(request);
}

export const config = {
  // Everything but Next.js's own files: the gateway sees /p/** and the decisions under /api/v1/gateway.
  matcher: ["/((?!_next|favicon.ico).*)"],
};
