import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import { runInNewContext } from "node:vm";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import type { Installed, RemovalHistory, RemovalImpact, RemovalPreview } from "../app/plugins.ts";
import { pluginTab } from "../components/administration/compare.ts";
import * as policy from "../lib/plugin-removal.ts";

const { removable, matchesRemoval, canConfirmRemoval, removalBlockers, removalFailure, removalScope } = policy;
const require = createRequire(import.meta.url);
const ts = require("typescript");
const source = (name: string) => readFileSync(new URL("../" + name, import.meta.url), "utf8");

// Load the actual client, server actions and core request adapter with a fixed session and HTTP replies.
function load(file: string, modules: Record<string, unknown> = {}, globals: Record<string, unknown> = {}) {
  const { outputText } = ts.transpileModule(source(file), { fileName: file, compilerOptions: {
    module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022,
  } });
  const exports: Record<string, any> = {};
  runInNewContext(outputText, { exports, process: { env: {} }, ...globals,
    require: (id: string) => modules[id] ?? require(id) });
  return exports;
}

const row: Installed = {
  passport_id: "org.example.notes", name: "notes", title: "Notes", version: "0.22.0", state: "enabled",
  installation_id: "original", optional_dependencies: [], extension_requirements: [], description: "",
  reason: null, purl: "", installed_by: "Sam", installed_at: "2026-01-03T08:00:00Z", depends_on: [],
  withdrawn: false, private: false, removal: null,
};
const { passport_id: passport, installation_id: original } = row;
const tab = { binding: "current", revision: 0 };
const args = ["alpha", passport, original] as const;
const history: RemovalHistory = { requested_by: "Alex Morgan", requested_at: "2026-12-20T14:00:00Z",
  completed_at: null, remaining_records: 1501, resumed: false };
const completed = { ...row, state: "removed", removal: { ...history, completed_at: "2026-12-21T17:08:09Z", remaining_records: 0 } } as const;

function plan(impact: Partial<RemovalImpact> = {}, other: Partial<RemovalPreview> = {}): RemovalPreview {
  return {
    version: row.version, version_id: "release", digest: "digest", review: "opaque", approval: false,
    current_reference_uses: [], reference_uses: [], blocked: [], cycle: [], refusal: null, effects: [],
    event_effects: [], pending_events: 0,
    removal: { organization: "Alpha", installation_id: original, name: row.name, title: row.title, state: "enabled",
      required_by: [], lost_calls: [], lost_pages: [], surviving_pages: [], storage_status: "verified",
      managed: true, external: false, storage_notice: "", reference_status: "clear", closing_deliveries: 0,
      closing_in_flight: 0, reasons: [], ...impact },
    ...other,
  };
}

function api(...replies: (Response | Error)[]) {
  const calls: { method: string; path: string; headers: Headers; body?: object }[] = [];
  const core = load("lib/core.ts", { "next/headers": {
    headers: async () => new Headers(), cookies: async () => ({ get: () => ({ value: "private-session" }) }),
  } }, { fetch: async (url: string, init: RequestInit) => {
    calls.push({ method: init.method!, path: new URL(url).pathname, headers: new Headers(init.headers),
      body: init.body ? JSON.parse(String(init.body)) : undefined });
    const answer = replies.shift();
    if (!answer || answer instanceof Error) throw answer;
    return answer;
  } });
  const imports = { "@/lib/plugin-removal": policy, "@/lib/referenceRecovery": {}, "@/lib/core": core };
  const server = load("app/plugins.ts", imports);
  const client = load("lib/plugins-client.ts", { ...imports, "@/app/plugins": server,
    "@maxitor/panel/collaboration": { tabContext: () => tab } });
  return { calls, ...client };
}

const { PluginRemovalStatus } = load("components/PluginRemovalStatus.tsx", { "@/lib/plugin-removal": policy });
const status = (item: Installed) => renderToStaticMarkup(createElement(PluginRemovalStatus, { row: item, orgName: "Alpha" }));
const progress = (updates: Partial<RemovalHistory> = {}) =>
  status({ ...row, state: "removing", removal: { ...history, ...updates } });

// Settings · Plugins
test("installed — Installed opens first, Disable and failed Drop remain separate commands", async () => {
  assert.equal(pluginTab(), "installed");
  const server = api(Response.json({ state: "disabled" }), Response.json({ state: "removed" }));
  await server.changePlugin("alpha", passport, "disable", "ordinary");
  await server.changePlugin("alpha", passport, "drop");
  assert.deepEqual(server.calls.map(call => call.path), ["/api/v1/plugins/disable", "/api/v1/plugins/drop"]);
  assert.deepEqual(server.calls[1].body, { code: "alpha", passport_id: passport });
});

test("details — preview belongs to the exact installation, release and live tab", async () => {
  for (const state of ["installing", "failed", "removing", "removed"] as const) assert.equal(removable({ ...row, state }), false);
  assert.ok(removable(row));
  const server = api(Response.json(plan()));
  const reply = await server.previewPluginRemoval(...args);
  assert.ok(matchesRemoval(row, reply.data));
  for (const different of [{ installation_id: "new" }, { version: "0.23.0" }, { name: "other" }, { state: "disabled" }])
    assert.equal(matchesRemoval({ ...row, ...different }, reply.data), false);
  const [request] = server.calls;
  assert.equal(request.path, "/api/v1/plugins/preview");
  assert.deepEqual(request.body, { code: "alpha", passport_id: passport, operation: "remove", installation_id: original });
  assert.equal(request.headers.get("x-maxitor-tab"), tab.binding);
  assert.equal(request.headers.get("x-maxitor-tab-revision"), "0");
  assert.match(request.headers.get("cookie")!, /private-session/);
  assert.doesNotMatch(JSON.stringify(reply), /private-session/);
});

test("checking — neither a pending nor a late check against another installation enables submission", async () => {
  assert.equal(canConfirmRemoval(null, "notes", false, false), false);
  const server = api(Response.json(plan({ installation_id: "new" })), Response.json({}));
  for (let i = 0; i < 2; i++) {
    const reply = await server.previewPluginRemoval(...args);
    assert.equal(reply.ok, false);
    assert.doesNotMatch(JSON.stringify(reply), /opaque/);
  }
  assert.equal(server.calls.length, 2);
});

test("readonly — Follow, past and comparison modes disable even an exact private name", () => {
  assert.equal(canConfirmRemoval(plan(), "notes", true, false), false);
});

test("denied — loss of session, tab or administration never exposes a hidden reason", async () => {
  const server = api(...[401, 403, 404].map(status => Response.json({ error: "secret", title: "Hidden note" }, { status })));
  for (let i = 0; i < 3; i++) {
    const reply = await server.removePlugin(...args, "notes", "opaque");
    assert.equal(removalFailure(reply.refusal.error), "access");
    assert.doesNotMatch(JSON.stringify(reply), /secret|Hidden note/);
  }
  assert.equal(server.calls.length, 3);
});

// Cannot remove
test("required — mandatory consumers block independently of optional features and their own state", () => {
  for (const state of ["enabled", "installing", "disabled", "removing"]) {
    const proposal = plan({ required_by: [{ title: "Projects", passport_id: "projects", state }],
      lost_calls: [{ consumer: "tasks", provider: passport }], surviving_pages: [{ id: "list", title: "List", owner: "tasks" }] });
    assert.deepEqual(removalBlockers(proposal), ["needed_by"]);
    assert.equal(canConfirmRemoval(proposal, "notes", false, false), false);
  }
});

test("protected — hidden uses disclose a safe refusal without object details or counts", async () => {
  const server = api(Response.json({ error: "reference_in_use", title: "Private", count: 15 }, { status: 409 }));
  const reply = await server.removePlugin(...args, "notes", "opaque");
  assert.equal(JSON.stringify(reply.refusal), JSON.stringify({ error: "reference_in_use" }));
  assert.equal(removalFailure(reply.refusal.error), "blocked");
  assert.deepEqual(removalBlockers(plan({ reference_status: "in_use" })), ["reference_in_use"]);
});

test("pending — a pending release blocks even if no other reason is present", () => {
  assert.deepEqual(removalBlockers(plan({ reference_status: "release_pending" })), ["reference_release_pending"]);
});

test("unavailable — incomplete storage, links or delivery inspection never yield a ready decision", () => {
  for (const proposal of [plan({ storage_status: "unavailable" }), plan({ storage_status: "unverified" }),
    plan({ reference_status: "unverified" }), plan({ reasons: ["events_unavailable"] }), plan({}, { review: "" })]) {
    assert.ok(removalBlockers(proposal).length);
    assert.equal(canConfirmRemoval(proposal, "notes", false, false), false);
  }
  assert.equal(removalFailure("events_unavailable"), "unavailable");
});

test("delivery — a waiting and an in-flight delivery block the writer even when others will close", () => {
  const proposal = plan({ closing_deliveries: 4, closing_in_flight: 3 }, { pending_events: 2 });
  assert.deepEqual(removalBlockers(proposal), ["pending_events"]);
  assert.equal(canConfirmRemoval(proposal, "notes", false, false), false);
});

test("changed — stale review or new obligations require a new decision even after they clear", async () => {
  for (const error of ["stale_review", "not_removable", "storage_unverified"]) assert.equal(removalFailure(error), "changed");
  const server = api(Response.json({ error: "needed_by" }, { status: 409 }));
  assert.equal(removalFailure((await server.removePlugin(...args, "notes", "opaque")).refusal.error), "blocked");
  assert.equal(server.calls.length, 1);
  assert.deepEqual(removalBlockers(plan({ reasons: ["needed_by", "reference_in_use"] },
    { review: "", refusal: "needed_by" })), ["needed_by", "reference_in_use"]);
});

// Review and confirm
test("confirm — disclosures distinguish managed, mixed and external-only storage", () => {
  const managed = removalScope(plan({ name: "workshop_catalog" }).removal);
  assert.equal(removalScope(plan().removal), managed);
  assert.match(managed, /drafts.*published data.*past versions.*Alpha/);
  assert.match(managed, /Other organizations/);
  for (const managed of [true, false]) {
    const text = removalScope(plan({ managed, external: true }).removal);
    assert.match(text, managed ? /only .*managed by Maxitor/i : /no Maxitor-managed data/i);
    assert.match(text, /Backups are untouched/);
    assert.match(text, /plugin owner handles external data/);
    assert.doesNotMatch(text, /start empty/);
  }
});

test("ready — only an exact match enables one submit and the transport preserves every character", async () => {
  for (const typed of ["", "not", "Notes", " notes", "notes ", "notes\n", "tasks"])
    assert.equal(canConfirmRemoval(plan(), typed, false, false), false);
  assert.equal(canConfirmRemoval(plan(), "notes", false, false), true);
  assert.equal(canConfirmRemoval(plan(), "notes", false, true), false);
  const server = api(Response.json({ error: "name_mismatch" }, { status: 409 }), Response.json({ state: "removing" }));
  assert.equal(removalFailure((await server.removePlugin(...args, " notes ", "opaque")).refusal.error), "name");
  assert.equal((await server.removePlugin(...args, "notes", "opaque")).data.state, "removing");
  const [request] = server.calls;
  assert.equal(request.path, "/api/v1/plugins/remove");
  assert.equal(request.method, "POST");
  assert.deepEqual(request.body, { code: "alpha", passport_id: passport, installation_id: original, name: " notes ", review: "opaque" });
  assert.equal(request.headers.get("x-maxitor-tab"), tab.binding);
  assert.equal(request.headers.get("x-maxitor-tab-revision"), "0");
});

test("disabled — an installed but disabled plugin keeps its data until reviewed and confirmed", () => {
  const proposal = plan({ state: "disabled" });
  assert.ok(matchesRemoval({ ...row, state: "disabled" }, proposal));
  assert.ok(canConfirmRemoval(proposal, "notes", false, false));
});

test("subscriber — closing deliveries include in-flight attempts and do not block the subscriber", () => {
  const proposal = plan({ name: "optional_observer", closing_deliveries: 2, closing_in_flight: 1 });
  assert.deepEqual(removalBlockers(proposal), []);
  assert.ok(canConfirmRemoval(proposal, "optional_observer", false, false));
});

test("long — a long name must match through its final character", () => {
  const name = "engineering_change_requests_and_release_decisions";
  const proposal = plan({ name });
  assert.equal(canConfirmRemoval(proposal, name.slice(0, -1), false, false), false);
  assert.ok(canConfirmRemoval(proposal, name, false, false));
});

// Removal and history
test("removing — status announces remaining records and zero still awaits verification", () => {
  assert.match(progress(), /role="status">1,501 records left/);
  assert.match(progress({ remaining_records: 1 }), /1 record left/);
  const zero = progress({ remaining_records: 0 });
  assert.match(zero, /0 records left.*[Vv]erif/);
  assert.doesNotMatch(zero, /erased|Removed from|button|href/);
});

test("resumed — recovery is explicit and offers no duplicate command", () => {
  const resumed = progress({ remaining_records: 501, resumed: true });
  assert.match(resumed, /501 records left · Resumed/);
  assert.doesNotMatch(resumed, /button|href/);
});

test("unknown — a failed count never becomes a reported zero", () => {
  const unknown = progress({ remaining_records: null });
  assert.match(unknown, /Progress unavailable\. Checking again…/);
  assert.doesNotMatch(unknown, /0 records|erased/);
});

test("removed — verified history names the requester and completion time, ordinary Drop makes no erasure claim", () => {
  const old = status(completed);
  assert.match(old, /Removed from Alpha by Alex Morgan/);
  assert.match(old, /2026-12-21T17:08:09Z/);
  assert.match(old, /21 Dec 2026/);
  assert.match(old, /past versions were erased/);
  const dropped = status({ ...completed, removal: null });
  assert.match(dropped, /History kept/);
  assert.doesNotMatch(dropped, /erased|Alex Morgan/);
});

test("completion notices require a verified transition for the same installation", () => {
  const pending = { installed: [{ ...row, state: "removing" as const, removal: history }], removed: [] };
  const done = { installed: [], removed: [completed] };
  const fresh = { ...row, installation_id: "new" };
  const installing = { ...done, installed: [{ ...fresh, state: "installing" as const }] };
  const enabled = { ...done, installed: [fresh] };
  assert.deepEqual(policy.removalNotice(pending, done), { title: "Notes", state: "removed" });
  assert.deepEqual(policy.removalNotice(installing, enabled), { title: "Notes", state: "installed" });
  assert.deepEqual(policy.removalNotice(done, enabled), { title: "Notes", state: "installed" });
  assert.deepEqual(policy.removalNotice({ installed: [row], removed: [] }, done), { title: "Notes", state: "removed" });
  assert.equal(policy.removalNotice(done, done), null);
  assert.equal(policy.removalNotice({ installed: [], removed: [] }, enabled), null);
  assert.equal(policy.removalNotice(enabled, enabled), null);
  assert.equal(policy.removalNotice(pending, { installed: [], removed: [{ ...completed, removal: null }] }), null);
  assert.equal(policy.removalNotice(pending, { installed: [], removed: [{ ...completed, removal: history }] }), null);
  assert.equal(policy.removalNotice(pending, { installed: [], removed: [{ ...completed, installation_id: "elsewhere" }] }), null);
  assert.equal(policy.removalNotice(installing, { installed: [fresh], removed: [] }), null);
  assert.equal(policy.removalNotice(installing, { installed: [row], removed: [completed] }), null);
});

test("market — keep the separate marketplace and existing install operation after completion", async () => {
  assert.equal(pluginTab("market"), "market");
  assert.equal(removable(completed), false);
  const server = api(Response.json({ state: "installing" }));
  await server.changePlugin("alpha", passport, "install", "fresh-decision");
  assert.equal(server.calls[0].path, "/api/v1/plugins/install");
  assert.deepEqual(server.calls[0].body, { code: "alpha", passport_id: passport, review: "fresh-decision" });
});

test("fresh — a lost confirmation finds the old installation alongside its replacement without a second POST", async () => {
  const fresh = { ...row, installation_id: "new" };
  assert.equal(matchesRemoval(fresh, plan()), false);
  const server = api(new Error("reply lost"), Response.json({ installed: [fresh], removed: [completed] }));
  assert.equal((await server.removePlugin(...args, "notes", "opaque")).data.state, "removed");
  assert.deepEqual(server.calls.map(call => call.method), ["POST", "GET"]);
  assert.equal(server.calls[1].path, "/api/v1/organizations/alpha/plugins");
  assert.equal(status(fresh), "");
  for (const other of [fresh, { ...completed, removal: null }, { ...completed, passport_id: "another" }]) {
    const uncertain = api(new Error("reply lost"), Response.json({ installed: [], removed: [other] }));
    const reply = await uncertain.removePlugin(...args, "notes", "opaque");
    assert.equal(removalFailure(reply.refusal.error), "unknown");
    assert.deepEqual(uncertain.calls.map(call => call.method), ["POST", "GET"]);
  }
});

// Render the production sheet and the panel's Escape handler. Drive replies in either order.
function sheet(actions: Record<string, unknown>) {
  let index = 0, closed = 0, accepted = 0;
  const slots: any[] = [];
  const commands = new EventTarget();
  const hooks = {
    useState(initial: unknown) {
      const i = index++;
      if (!(i in slots)) slots[i] = initial;
      return [slots[i], (next: any) => { slots[i] = typeof next === "function" ? next(slots[i]) : next; }];
    },
    useRef(current: unknown) { return slots[index++] ??= { current }; },
    useEffect(run: () => void, deps: unknown[]) {
      const previous = slots[index];
      if (!previous || deps.some((value, i) => value !== previous.deps[i])) {
        previous?.cleanup?.();
        slots[index] = { deps, cleanup: run() };
      }
      index++;
    },
  };
  const panel = load("../../../maxitor-panel/src/content/Dialog.tsx",
    { react: hooks, "react-dom": { createPortal: (element: unknown) => element } }, { window: commands, document: { body: {} } });
  const admin = load("components/administration/AdminDialog.tsx",
    { "@maxitor/panel": panel, "./administration.css": {}, "./dialog-preview.css": {} });
  const marks = { Icon: { alert: () => null, x: () => null, check: () => null } };
  const effects = load("components/PluginEffects.tsx", { "@/components/marks": marks,
    "@/lib/eventAccess": load("lib/eventAccess.ts"), "@/lib/pluginRequirements": {} });
  const { PluginRemovalDialog } = load("components/PluginRemovalDialog.tsx", {
    react: hooks, "@maxitor/panel": { Button: "button" }, "@/components/marks": marks, "@/lib/plugin-removal": policy,
    "@/lib/plugins-client": actions, "./administration/AdminDialog": admin, "./PluginEffects": effects,
    "./EventStatus": {}, "./PluginTile": { Tile: () => null },
  });
  const render = (item = row, readOnly = false) => {
    index = 0;
    const dialog = PluginRemovalDialog({ code: "alpha", orgName: "Alpha", row: item, readOnly,
      titles: new Map([[passport, "Notes"], ["tasks", "Tasks"]]), onClose: () => closed++, onAccepted: () => accepted++ });
    if (!dialog) return null;
    const portal = dialog.type(dialog.props);
    const window = portal.type(portal.props);
    const children = dialog.props.children;
    const find = (node: any, match: (node: any) => boolean): any => {
      if (Array.isArray(node)) return node.map(child => find(child, match)).find(Boolean);
      return !node?.props ? null : match(node) ? node.props : find(node.props.children, match);
    };
    return {
      surface: find(window, node => node.props.role === "dialog"),
      markup: renderToStaticMarkup(children),
      input: find(children, node => node.type === "input"),
      submit: find(children, node => node.props.variant === "danger"),
      retry: find(children, node => node.props.children === "Check again"),
    };
  };
  return { render, closed: () => closed, accepted: () => accepted,
    escape: () => commands.dispatchEvent(Object.assign(new Event("keydown"), { key: "Escape" })) };
}

const flush = () => new Promise(resolve => setImmediate(resolve));
const reviewed = (data = plan()) => ({ ok: true, data });

test("Escape discards the private input, Follow has neither a sheet nor a request", async () => {
  const calls: string[] = [];
  const dialog = sheet({ previewPluginRemoval: async () => { calls.push("preview"); return reviewed(); },
    removePlugin: async () => { calls.push("submit"); } });
  assert.equal(dialog.render(row, true), null);
  assert.deepEqual(calls, []);
  assert.match(dialog.render()!.markup, /Checking removal/);
  await flush();
  const initial = dialog.render()!;
  assert.equal(initial.surface["data-follow-private"], "");
  assert.equal(initial.input.value, "");
  assert.equal(initial.input["data-follow-private"], "");
  assert.equal(initial.input.autoComplete, "off");
  assert.equal(initial.submit.disabled, true);
  initial.input.onChange({ target: { value: "notes" } });
  assert.equal(dialog.render()!.submit.disabled, false);
  dialog.escape();
  assert.equal(dialog.closed(), 1);
  assert.deepEqual(calls, ["preview"]);
});

test("a late ready reply cannot undo a new blocker for the selected installation", async () => {
  const first = Promise.withResolvers<unknown>();
  const fresh = { ...row, installation_id: "new" };
  const dialog = sheet({ previewPluginRemoval: async (_code: string, _passport: string, installation: string) =>
    installation === original ? first.promise : reviewed(plan({ installation_id: "new",
      required_by: [{ title: "Projects", passport_id: "projects", state: "disabled" }] }, { review: "" })) });
  dialog.render();
  dialog.render(fresh);
  await flush();
  first.resolve(reviewed());
  await flush();
  const result = dialog.render(fresh)!;
  assert.match(result.markup, /Projects.*disabled.*Requires Notes/);
  assert.ok(!result.input && !result.submit);
});

test("duplicate activation while pending submits once, a stale reply clears the name and proof", async () => {
  const reply = Promise.withResolvers<unknown>();
  const calls: unknown[] = [];
  const dialog = sheet({ previewPluginRemoval: async () => reviewed(),
    removePlugin: async (...fields: unknown[]) => { calls.push(fields); return reply.promise; } });
  dialog.render();
  await flush();
  dialog.render()!.input.onChange({ target: { value: row.name } });
  const ready = dialog.render()!;
  ready.submit.onClick();
  ready.submit.onClick();
  assert.deepEqual(calls, [[...args, "notes", "opaque"]]);
  assert.equal(dialog.render()!.submit.disabled, true);
  reply.resolve({ ok: false, refusal: { error: "stale_review" } });
  await flush();
  const rejected = dialog.render()!;
  assert.ok(!rejected.input && !rejected.submit);
  assert.match(rejected.markup, /review has changed/);
  rejected.retry.onClick();
  dialog.render();
  await flush();
  assert.equal(dialog.render()!.input.value, "");
  assert.equal(dialog.accepted(), 0);
});

test("the approved sheet shows optional losses and in-flight subsets without counting one delivery twice", async () => {
  const proposal = plan({ closing_deliveries: 4, closing_in_flight: 1,
    lost_calls: [{ consumer: "tasks", provider: passport }],
    lost_pages: [{ id: "linked", owner: "tasks", title: "Related notes" }],
    surviving_pages: [{ id: "independent", owner: "tasks", title: "List" }] },
    { review: "", pending_events: 2, event_effects: [{ subscriber: "tasks", writer: passport, before_kind: "optional",
      after_kind: "none", affected: 2, in_flight: 1, before: [], after: [], reason: "pending" }] });
  const dialog = sheet({ previewPluginRemoval: async () => reviewed(proposal) });
  dialog.render();
  await flush();
  const blocked = dialog.render()!;
  assert.match(blocked.markup, /Waiting · 1 event.*Awaiting confirmation · 1 event/);
  assert.match(blocked.markup, /4 pending deliveries will close.*1 event may still finish/);
  assert.match(blocked.markup, /Calls to Notes will stop.*Related notes will disappear.*List will stay available/);
  assert.ok(!blocked.submit);
});
