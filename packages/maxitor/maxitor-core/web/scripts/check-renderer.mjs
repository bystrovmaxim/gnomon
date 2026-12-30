// A file dependency is copied by npm. Check the reviewed checkout first, then the actual installed runtime.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { lstatSync, readFileSync, readdirSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const web = fileURLToPath(new URL("../", import.meta.url));
const source = join(web, "../../../gnomon-graph-viewer");
const installed = join(web, "node_modules/gnomon-graph-viewer");
const pin = join(web, "renderer.lock.json");
execFileSync(process.execPath, [join(source, "scripts/release.mjs"), "--check", pin]);

const manifest = readFileSync(join(source, "release.json"));
const stale = file => "Stale gnomon-graph-viewer installation at " + file + ". Run npm ci in " + web;
assert(readFileSync(join(installed, "release.json")).equals(manifest), stale("release.json"));
const { files } = JSON.parse(manifest);
const paths = new Set(files.map(([path]) => path));
for (const [path, hash] of files) {
  if (path === "package-lock.json") continue; // npm omits this development input in a pack.
  const file = join(installed, path);
  assert(lstatSync(file).isFile(), stale(path));
  assert.equal(createHash("sha256").update(readFileSync(file)).digest("hex"), hash, stale(path));
}
for (const entry of readdirSync(join(installed, "src"), { recursive: true, withFileTypes: true })) {
  if (!entry.isDirectory()) {
    const path = join(entry.parentPath, entry.name).slice(installed.length + 1);
    assert(paths.has(path), stale(path));
  }
}

const host = createRequire(join(web, "package.json"));
const renderer = createRequire(host.resolve("gnomon-graph-viewer/panel"));
for (const name of ["react", "react-dom", "@maxitor/panel", "@maxitor/tokens"]) {
  assert.equal(renderer.resolve(name), host.resolve(name), "Two copies of " + name);
}
