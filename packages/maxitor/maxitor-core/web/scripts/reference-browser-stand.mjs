// Only the isolated references stand creates an operator and accepts a private interruption marker.
import assert from "node:assert/strict";
import { execFile, execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { lstatSync, mkdirSync, readFileSync, realpathSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

import { account, frame, post } from "./check-optional-plugins.mjs";

const root = fileURLToPath(new URL("../../../../../", import.meta.url));
const build = fileURLToPath(new URL("../../tests/events_host/browser_releases.py", import.meta.url));
const runner = process.env.MAXITOR_STAND_CONTAINER;
const outbox = resolve(root, ".core-stand/outbox");

export function referencesStand() {
  return /^maxitor-references-[a-z0-9][a-z0-9-]*$/.test(runner ?? "");
}

function docker(...args) {
  return execFileSync("docker", args, { timeout: 30_000, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
}

function local() {
  const host = process.env.DOCKER_HOST ?? docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}");
  assert(host.startsWith("unix:///") && !(process.env.DOCKER_HOST && process.env.DOCKER_CONTEXT), "Use local Docker");
}

export function setup(base) {
  assert(referencesStand(), "Run scripts/core-stand.sh events in a dedicated maxitor-references-* checkout");
  assert.match(base, /^http:\/\/localhost:\d+$/);
  assert.equal(resolve(process.env.MAXITOR_STAND_OUTBOX ?? outbox), outbox);
  local();
  assert.match(docker("port", runner, "5432/tcp"), /^127\.0\.0\.1:\d+$/);
  const path = resolve(outbox, "../events", runner, "private/reference-browser.json");
  assert.equal(realpathSync(path), path, "The isolated browser fixture must belong to this stand");
  const info = lstatSync(path);
  assert(info.isFile() && info.nlink === 1 && info.uid === process.getuid() && (info.mode & 0o077) === 0);
  const { stand, origin, codes, token } = JSON.parse(readFileSync(path, "utf8"));
  assert(stand === runner && origin === base && token && codes.desktop !== codes.phone, "Unexpected private stand");
  for (const size of ["desktop", "phone"]) assert.match(codes[size], /^ref-[0-9a-f]{14}$/);
  const commit = execFileSync("git", ["rev-parse", "HEAD"], { cwd: root, encoding: "utf8" }).trim();
  const evidence = join(root, ".core-stand/reference-evidence", commit + "-" + Date.now());
  mkdirSync(evidence, { recursive: true, mode: 0o700 });
  console.log("References evidence", commit, evidence);
  return { base, codes, token, evidence };
}

export async function organization(browser, seed, size, codeFor, folder, contexts) {
  const code = seed.codes[size];
  const phone = size === "phone";
  const config = {
    baseURL: seed.base, extraHTTPHeaders: { Origin: seed.base },
    viewport: phone ? { width: 375, height: 812 } : { width: 1366, height: 925 },
    isMobile: phone, hasTouch: phone,
  };
  for (let i = 0; i < 2; i++) {
    const context = await browser.newContext(config);
    contexts.push(context);
    context.setDefaultTimeout(30_000);
    await context.addInitScript(() => localStorage.setItem("maxitor_cookie_consent", "1"));
  }
  const [owner, member] = contexts;
  await owner.addCookies([{
    name: "__Host-maxitor_session", value: seed.token, url: "https://localhost/", secure: true, httpOnly: true,
  }]);
  const rootPath = "/w/" + code;
  const { binding } = await post(owner, "/api/v1/presence/bind", { code });
  const headers = { "x-maxitor-tab": binding, "x-maxitor-tab-revision": "0" };
  const email = await account(member, "reader-" + code, codeFor);
  const { invitation } = await post(owner, "/api/v1/organizations/invitations", { code, email, is_admin: false }, headers);
  await post(member, "/api/v1/invitations/accept", { invitation_id: invitation.id });
  const admin = await owner.newPage();
  await admin.goto(rootPath + "/core/settings/plugins");
  const panel = frame(admin);
  await panel.getByRole("radio", { name: /Installed/, checked: true }).waitFor();
  assert.equal(await panel.locator(".prow").count(), 0, "Start a fresh private references stand");
  const releases = JSON.parse(execFileSync("uv", ["run", "--frozen", "--extra", "dev", "python", build, folder, "--references"],
    { cwd: root, encoding: "utf8" }));
  assert.deepEqual(Object.keys(releases).sort(), ["calendar", "projects", "tasks"]);
  for (const [name, release] of Object.entries(releases)) {
    assert.match(release.shortName, new RegExp("^reference_" + name + "_[0-9a-f]{10}$"));
    assert.equal(createHash("sha256").update(readFileSync(release.path)).digest("hex"), release.sha256);
  }
  return { owner, member, code, headers, email, root: rootPath, admin, panel, releases, phone, size, evidence: seed.evidence };
}

async function privateVersion(org, plugin) {
  const plan = await post(org.owner, "/api/v1/plugins/preview",
    { code: org.code, passport_id: plugin.id, operation: "disable" }, org.headers);
  assert.equal(plan.digest, plugin.sha256);
  assert.match(plan.version_id, /^[0-9a-f-]{36}$/);
  assert.match(plugin.shortName, /^reference_(tasks|projects|calendar)_[0-9a-f]{10}$/);
  local();
  return plan.version_id;
}

// Each private release belongs to just one test organization. Check for a real stop before a restart.
export async function trackPrivateRelease(org, plugin) {
  const version = await privateVersion(org, plugin);
  const running = () => docker("ps", "--all", "--quiet", "--filter", "label=maxitor.plugin.runner=" + runner,
    "--filter", "label=maxitor.plugin.version=" + version);
  assert.equal(running().split(/\s+/).length, 2, "Expected the installed private frontend and backend");
  return () => running() === "";
}

async function privateBackend(org, plugin) {
  const version = await privateVersion(org, plugin);
  const id = docker("ps", "--no-trunc", "--format", "{{.ID}}",
    "--filter", "label=maxitor.plugin.runner=" + runner,
    "--filter", "label=maxitor.plugin.kind=backend",
    "--filter", "label=maxitor.plugin.version=" + version);
  assert.match(id, /^[0-9a-f]{64}$/, "Expected exactly one private backend");
  const backend = plugin.shortName + "_" + plugin.version.replaceAll(".", "_") + "-backend";
  const guard = fileURLToPath(new URL("../../maxitor/core/plugins/delegation_guard.py", import.meta.url));
  const image = `maxitor-plugin/${backend}:${plugin.sha256.slice(0, 12)}-sdk2-guard${createHash("sha256").update(readFileSync(guard)).digest("hex").slice(0, 12)}`;
  assert.equal(docker("inspect", "--format", "{{.Name}} {{.Config.Image}}", id), `/maxitor-${runner}-${backend} ${image}`);
  return id;
}

// Observe one operation from inside its own private consumer. A hidden link is not a release receipt.
async function waitOperation(container, operation, generation = "") {
  assert.match(operation, /^[0-9a-f-]{36}$/);
  const probe = `
import asyncio, asyncpg, os, sys, uuid
async def wait():
    args = [uuid.UUID(sys.argv[1])]
    if sys.argv[2]:
        args.append(uuid.UUID(sys.argv[2]))
        query = ("SELECT EXISTS (SELECT FROM reference_steps WHERE reference_operation_id=$1"
                 " AND reference_attachment_id=$2 AND reference_step_code='release' AND acknowledged_at IS NOT NULL)")
    else:
        query = ("SELECT EXISTS (SELECT FROM reference_operations WHERE id=$1 AND reference_operation_state='cancelled'"
                 " AND next_retry_at IS NULL AND retry_count>0)")
    db = await asyncpg.connect(os.environ["MAXITOR_PLUGIN_DSN"], server_settings={"default_transaction_read_only":"on"})
    try:
        async with asyncio.timeout(90):
            while not await db.fetchval(query, *args):
                await asyncio.sleep(0.25)
    finally:
        await db.close()
asyncio.run(wait())
`;
  try {
    await promisify(execFile)("docker",
      ["exec", "--user", "65534:65534", container, "python", "-I", "-c", probe, operation, generation],
      { timeout: 100_000 });
  } catch {
    throw new Error(generation ? "The consumer never recorded the release receipt for this link" :
      "The interrupted task never reached the manual retry state");
  }
}

export async function waitForRelease(org, plugin, change) {
  assert.match(change.generation, /^[0-9a-f-]{36}$/);
  await waitOperation(await privateBackend(org, plugin), change.operation_id, change.generation);
}

// Manual retry is refused until automatic delivery has exhausted its own backoff.
export async function interruptReservation(org, exercise) {
  const { tasks } = org.releases;
  assert.match(tasks.shortName, /^reference_tasks_[0-9a-f]{10}$/);
  const id = await privateBackend(org, tasks);
  const marker = "/tmp/maxitor-reference-pause";
  const execute = script => docker("exec", "--user", "65534:65534", id, "python", "-I", "-c", script, marker);
  execute("import sys; open(sys.argv[1], 'x').close()");
  try {
    await exercise(operation => waitOperation(id, operation));
  } finally {
    execute("import os, sys; os.unlink(sys.argv[1])");
  }
}
