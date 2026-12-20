// Only the local browser stand can operate these private wheels. No plugin route accepts a command.
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { existsSync, readdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";

const uuid = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;

function standRunner() {
  let container = process.env.MAXITOR_STAND_CONTAINER;
  if (!container) {
    // The browser can run in a second terminal with only the outbox and public URL set.
    const outbox = process.env.MAXITOR_STAND_OUTBOX ??
      fileURLToPath(new URL("../../../../../.core-stand/outbox", import.meta.url));
    const events = resolve(outbox, "../events");
    const prepared = readdirSync(events, { withFileTypes: true })
      .filter(item => item.isDirectory() && existsSync(join(events, item.name, "deployment/current")));
    assert.equal(prepared.length, 1, "Set MAXITOR_STAND_CONTAINER to select the prepared events stand");
    container = prepared[0].name;
  }
  assert.match(container, /^[a-zA-Z0-9][a-zA-Z0-9_.-]+$/, "Invalid stand container name");
  return container === "maxitor-core-pg" ? "maxitor" : container;
}

// Keep container output, service credentials and submitted data out of browser diagnostics.
function docker(args, input = "") {
  return new Promise((resolve, reject) => {
    const child = execFile("docker", args, { timeout: 75_000 }, (error, stdout) => {
      if (error) reject(new Error(`Private fixture Docker ${args[0]} failed`));
      else resolve(stdout.trim());
    });
    child.stdin.on("error", () => reject(new Error("Private fixture input failed")));
    child.stdin.end(input);
  });
}

async function localStand() {
  const host = process.env.DOCKER_HOST ?? await docker(["context", "inspect", "--format", "{{.Endpoints.docker.Host}}"]);
  assert(host.startsWith("unix:///") && !(process.env.DOCKER_HOST && process.env.DOCKER_CONTEXT),
    "Expected a local Docker engine for the private events stand");
}

export function fixtureControls({ shortName, versionId, version, sha256, organization }) {
  assert.match(shortName, /^optional_(writer|observer)_[0-9a-f]{10}$/);
  assert.match(versionId, uuid);
  assert.match(organization, uuid);
  assert.match(version, /^\d+\.\d+\.\d+$/);
  assert.match(sha256, /^[0-9a-f]{64}$/);
  const runner = standRunner();
  const prefix = runner === "maxitor" ? runner : "maxitor-" + runner;
  const writer = shortName.startsWith("optional_writer_");
  const backend = `${shortName}_${version.replaceAll(".", "_")}-backend`;
  const image = `maxitor-plugin/${backend}:${sha256.slice(0, 12)}-sdk2-events-guard`;

  async function container(previous) {
    await localStand();
    const deadline = Date.now() + 180_000;
    while (Date.now() < deadline) {
      const id = await docker([
        "ps", "--no-trunc", "--format", "{{.ID}}",
        "--filter", "label=maxitor.plugin.runner=" + runner,
        "--filter", "label=maxitor.plugin.kind=backend",
        "--filter", "label=maxitor.plugin.version=" + versionId,
      ]);
      if (id && id !== previous) {
        assert.match(id, /^[0-9a-f]{64}$/, "Expected exactly one private backend");
        const release = await docker(["inspect", "--format", "{{.Name}} {{.Config.Image}}", id]);
        const expected = `/${prefix}-${backend} ${image}`;
        assert(release.startsWith(expected) && /^[0-9a-f]{12}$/.test(release.slice(expected.length)),
          "Private fixture name or wheel digest differs from the reviewed release");
        return id;
      }
      await delay(500);
    }
    throw new Error("The runner did not start the private event fixture");
  }

  async function command(action) {
    assert.equal(action === "emit", writer, "Fixture command sent to the wrong plugin");
    const id = await container();
    const reply = await docker([
      "exec", "-i", "--user", "65534:65534", id, "python", "-I", "-m", shortName + ".browser_control", action,
    ], organization + "\n");
    assert(reply.split("\n").at(-1) === "ok", "The fixture did not confirm its command");
  }

  return {
    hold: () => command("hold"),
    entered: () => command("entered"),
    fail: () => command("fail"),
    recover: () => command("recover"),
    emit: () => command("emit"),
    async restart() {
      assert(!writer, "Only the private observer may be restarted");
      const current = await container();
      // Let the real runner replace the backend and register its newly published loopback port.
      await docker(["stop", "--time", "1", current]);
      await container(current);
    },
  };
}
