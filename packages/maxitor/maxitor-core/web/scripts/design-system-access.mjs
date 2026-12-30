// Both entry paths on an isolated local stand, including the frame's own client transitions.
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { fork } from "node:child_process";
import { once } from "node:events";
import { existsSync } from "node:fs";
import { createServer } from "node:http";
import { resolve } from "node:path";
import { account, post } from "./check-optional-plugins.mjs";

const web = resolve(import.meta.dirname, "..");
const session = "__Host-maxitor_session";
const catalog = "/design-system";
const examples = catalog + "/examples/";
const choice = catalog + "#page-controls/choice-filter";
const live = 'iframe[title="Live example"]';

async function observe(page, origin, role) {
  const issues = [];
  const cookies = [];
  await page.exposeFunction("reportPreference", name => issues.push("Stored preference " + name));
  await page.addInitScript(role => {
    localStorage.setItem("maxitor_cookie_consent", "1");
    if (!location.pathname.startsWith("/design-system")) return;
    const privateSettings = role === "administrator";
    localStorage.setItem("maxitor.scale.hide-small", privateSettings ? "1" : "0");
    localStorage.setItem("maxitor:cardFieldsOpen", privateSettings ? "0" : "1");
    sessionStorage.setItem("maxitor.personalCards", privateSettings ? "off" : "on");
    for (const method of ["getItem", "setItem", "removeItem", "clear"]) {
      const original = Storage.prototype[method];
      Storage.prototype[method] = function (...args) {
        if (method === "clear" || String(args[0]).startsWith("maxitor")) {
          void window.reportPreference(method + " " + args[0]);
        }
        return original.apply(this, args);
      };
    }
  }, role);

  // The workspace can finish its own presence requests while the new document is opening.
  const publicPath = path => path === catalog || path.startsWith(examples);
  page.on("request", request => {
    const url = new URL(request.url());
    const from = request.isNavigationRequest() ? page.url() : request.frame().url();
    if (!publicPath(url.pathname) && !from.startsWith(origin + catalog)) return;
    if (url.protocol === "data:" || url.protocol === "blob:") return;
    const resource = publicPath(url.pathname) || url.pathname.startsWith("/_next/") || url.pathname === "/favicon.ico";
    if (!resource || url.origin !== origin || !["GET", "HEAD"].includes(request.method())) {
      issues.push(request.method() + " " + url.pathname);
    }
    if (url.pathname === catalog && request.isNavigationRequest() && request.headers().referer?.includes("/w/")) {
      issues.push("Workspace in the catalog referrer");
    }
  });
  page.on("response", response => {
    if (publicPath(new URL(response.url()).pathname)) {
      cookies.push(response.headerValues("set-cookie").then(values => values.some(value => value.startsWith(session + "="))));
    }
  });
  page.on("websocket", socket => {
    const path = new URL(socket.url()).pathname;
    if (page.url().startsWith(origin + catalog) && !path.startsWith("/_next/")) issues.push("WebSocket " + path);
  });
  page.on("pageerror", error => issues.push(error.message));
  return async () => {
    assert.equal((await Promise.all(cookies)).some(Boolean), false, "A catalog response wrote the session cookie");
    assert.deepEqual(issues, [], role + " isolation");
  };
}

async function fromMenu(page, path, role) {
  await page.goto(path);
  const avatar = page.locator(".mx-avatar");
  if (role === "new") await page.waitForURL("**/new");
  if (role === "invited") await page.getByText("You are invited", { exact: true }).waitFor();
  await avatar.press("Enter");
  const link = page.getByRole("link", { name: "Design system", exact: true });
  assert.equal(await link.getAttribute("href"), catalog);
  await page.keyboard.press("Escape");
  await link.waitFor({ state: "hidden" });
  assert.ok(await avatar.evaluate(el => document.activeElement === el), "Escape did not return focus");
  await avatar.press("Enter");
  await link.waitFor();
  if (role === "administrator") {
    assert.ok(await page.locator(".mx-account-organizations").evaluate(el => el.scrollHeight > el.clientHeight));
  }
  for (let i = 0; i < 20 && !await link.evaluate(el => el === document.activeElement); i++) await page.keyboard.press("Tab");
  assert.ok(await link.evaluate(el => el === document.activeElement), "Tab did not reach the catalog");
  assert.ok(await link.evaluate(el => {
    const rect = el.getBoundingClientRect();
    return rect.top >= 0 && rect.bottom <= innerHeight;
  }), "The account menu clipped the catalog link");
  await Promise.all([page.waitForURL(url => url.pathname === catalog && !url.search), page.keyboard.press("Enter")]);
  await page.locator(live).waitFor();
}

async function transition(page, parameter, control) {
  const [response] = await Promise.all([
    page.waitForResponse(response => {
      const url = new URL(response.url());
      return url.pathname.startsWith(examples) && url.searchParams.has(parameter) && response.request().headers().rsc === "1";
    }),
    control.click(),
  ]);
  assert.ok(response.ok(), "Failed RSC transition for " + parameter);
  await page.waitForFunction(({ live, parameter }) => {
    const host = document.querySelector(live)?.contentWindow;
    const target = parameter === "at" ? host?.document.querySelector('iframe[title="Sample page"]')?.contentWindow : host;
    return target && new URL(target.location.href).searchParams.has(parameter);
  }, { live, parameter });
}

async function tryFilter(page) {
  await page.goto(choice);
  const frame = page.frameLocator(live);
  const cards = frame.locator(".mx-cards");
  const first = cards.getByText("Mina Park", { exact: true }).first();
  await first.waitFor();
  const content = await cards.innerText();
  const toggle = frame.locator(".mx-filters-button");
  if (await toggle.isVisible()) await toggle.click();
  const authors = frame.getByRole("button", { name: "Authors", exact: true });
  if (await authors.getAttribute("aria-expanded") === "false") await authors.click();
  const mina = frame.getByRole("checkbox", { name: /Mina Park/ });
  await transition(page, "author", mina);
  await first.waitFor({ state: "hidden" });
  return content;
}

async function tryTime(page) {
  await page.goto(catalog + "#time/scale");
  const frame = page.frameLocator(live);
  const panel = frame.frameLocator('iframe[title="Sample page"]');
  await panel.locator(".mx-canvas [data-room-anchor]").first().waitFor();
  await transition(page, "at", frame.getByRole("button", { name: "The previous change" }));
}

async function sampleMenu(page) {
  await page.goto(examples + "core.avatar?sample=admin");
  const signOut = page.getByRole("button", { name: "Sign out", exact: true });
  await signOut.waitFor();
  assert.ok(await signOut.isDisabled());
  assert.ok(await page.getByRole("button", { name: "Sign-in methods", exact: true }).isDisabled());
  assert.equal(await page.locator('.mx-menu a[href^="/w"], .mx-menu a[href^="/new"], .mx-menu a[href^="/api"]').count(), 0);
}

async function visit(browser, base, size, role, identity, path) {
  const phone = size === "phone";
  const context = await browser.newContext({
    baseURL: base, isMobile: phone, hasTouch: phone,
    viewport: phone ? { width: 375, height: 812 } : { width: 1360, height: 840 },
  });
  try {
    if (identity) await context.addCookies(await identity.cookies());
    const page = await context.newPage();
    const verify = await observe(page, base, role);
    const token = async () => (await context.cookies()).find(c => c.name === session)?.value;
    const before = await token();
    assert.equal(Boolean(before), Boolean(identity));
    if (path) await fromMenu(page, path, role);
    const content = await tryFilter(page);
    if (role === "visitor" || role === "due") {
      await tryTime(page);
      await sampleMenu(page);
      await page.goto(examples + "panel.choice-filter?sample=empty");
      await page.getByText("Nothing to show", { exact: true }).waitFor();
      const missing = await page.goto(examples + "missing");
      assert.equal(missing.status(), 404);
    }
    await verify();
    assert.ok(await token() === before, "The session changed while trying the catalog");
    if (role === "due") {
      const reply = await context.request.get("/w", { maxRedirects: 0 });
      assert.ok(reply.headers()["set-cookie"]?.includes(session + "="), "An ordinary page did not renew the same session");
      assert.ok(await token() && await token() !== before, "The renewed cookie was not stored");
    }
    return content;
  } finally {
    await context.close();
  }
}

// Advance only this disposable Next process past the half-life of a genuine test session.
// The live server, API clock and browser cookie issued at sign-in stay untouched.
async function renewalServer() {
  const now = Date.now;
  Date.now = () => now() + 241 * 60_000;
  const next = (await import("next")).default;
  const app = next({ dir: web, dev: false, hostname: "localhost" });
  await app.prepare();
  const server = createServer(app.getRequestHandler());
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  process.send("http://localhost:" + server.address().port);
  process.on("disconnect", () => server.close());
}

if (process.argv[2] === "--renewal-server" && process.send) await renewalServer();

async function checkRenewal(browser, base, owner, expected) {
  const child = fork(import.meta.filename, ["--renewal-server"], {
    cwd: web, env: { ...process.env, NODE_ENV: "production", MAXITOR_CORE_API: base },
  });
  try {
    const [url] = await Promise.race([
      once(child, "message", { signal: AbortSignal.timeout(60_000) }),
      once(child, "exit").then(() => { throw new Error("The isolated Next server stopped before opening"); }),
    ]);
    for (const [size, content] of expected) assert.equal(await visit(browser, url, size, "due", owner), content);
  } finally {
    child.kill();
  }
}

async function organization(context, code) {
  const response = await context.request.get("/api/v1/organizations/" + code, { maxRetries: 1 });
  assert.equal(response.status(), 200);
  return response.json();
}

export async function checkDesignSystemAccess(browser, base, codeFor) {
  assert.match(base, /^http:\/\/localhost:\d+$/, "Use the isolated localhost stand with its file outbox");
  const options = { baseURL: base, extraHTTPHeaders: { Origin: base } };
  const owner = await browser.newContext(options);
  const member = await browser.newContext(options);
  try {
    const expected = new Map();
    for (const size of ["desktop", "phone"]) expected.set(size, await visit(browser, base, size, "visitor"));
    const run = Date.now().toString(36);
    const password = randomUUID() + "Aa9!";
    const ownerEmail = await account(owner, "designer-" + run, codeFor, password);
    const email = await account(member, "reader-" + run, codeFor);
    const check = async (role, identity, path) => {
      for (const [size, content] of expected) {
        assert.equal(await visit(browser, base, size, role, identity, path), content, size + " " + role + " saw different sample data");
      }
    };
    await check("new", member, "/w");
    const code = "review-" + run;
    for (let i = 0; i < 9; i++) {
      const name = i ? code + "-" + i : code;
      await post(owner, "/api/v1/organizations", { name, code: name });
    }
    const { binding } = await post(owner, "/api/v1/presence/bind", { code });
    const headers = { "x-maxitor-tab": binding, "x-maxitor-tab-revision": "0" };
    const { invitation } = await post(owner, "/api/v1/organizations/invitations", { code, email, is_admin: false }, headers);
    await check("invited", member, "/w");
    await post(member, "/api/v1/invitations/accept", { invitation_id: invitation.id });
    for (const [role, identity] of [["administrator", owner], ["member", member]]) {
      const before = await organization(identity, code);
      assert.equal(before.user.is_admin, role === "administrator");
      await check(role, identity, "/w/" + code);
      assert.deepEqual(await organization(identity, code), before, "The catalog changed organization state");
    }
    if (existsSync(resolve(web, ".next/BUILD_ID"))) {
      // Use a subsequent sign-in. Registration sets the password at sub-second precision,
      // while the first token can share its whole-second timestamp with that change.
      const login = await post(owner, "/api/v1/sign-in/password", { email: ownerEmail, password });
      await owner.addCookies([{ name: session, value: login.session_token, url: "https://localhost/", secure: true, httpOnly: true }]);
      await checkRenewal(browser, base, owner, expected);
    }
    console.log("OK   Design system, desktop and phone, visitor, registration, chooser, administrator and member");
  } finally {
    await Promise.all([owner.close(), member.close()]);
  }
}
