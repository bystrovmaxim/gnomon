// Compute the identity from bytes on disk. Never follow links or trust a file list from the candidate.
import { createHash } from "node:crypto";
import { lstatSync, readdirSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { dirname, join, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { isDeepStrictEqual } from "node:util";

const [mode, ...args] = process.argv.slice(2);
const check = mode === "--check";
if ((!check && mode !== "--write") || (check && !args.length)) {
  throw new Error("Use --write [directory] or --check <reviewed pin> [directory]");
}
const root = resolve(args[check ? 1 : 0] ?? join(dirname(fileURLToPath(import.meta.url)), ".."));
const sha256 = bytes => createHash("sha256").update(bytes).digest("hex");
const entries = [];
const generated = "release.json";

function inspect(path) {
  if (!path || path.split("/").some(part => !part || part === "." || part === ".." || /[\\:\0]/.test(part))) throw new Error("Unsafe path");
  const file = join(root, path);
  const stat = lstatSync(file);
  if (stat.isDirectory()) {
    for (const name of readdirSync(file)) inspect(path + "/" + name);
  } else if (stat.isFile()) {
    entries.push([path, sha256(readFileSync(file))]);
  } else throw new Error("Unexpected file type in " + path);
}

const development = new Set(["node_modules", "docs", "tests", "scripts", "CHANGELOG.md", "README.md", "dist", "coverage", ".gitignore"]);
for (const path of readdirSync(root)) {
  if (path === generated) {
    if (!lstatSync(join(root, path)).isFile()) throw new Error("Invalid manifest");
  } else if (!development.has(path)) inspect(path);
}
entries.sort(([a], [b]) => Buffer.compare(Buffer.from(a), Buffer.from(b)));
const { name, version } = JSON.parse(readFileSync(join(root, "package.json"), "utf8"));
const pin = { name, version, contract: 1, sha256: sha256(JSON.stringify(entries)) };
const manifest = { ...pin, files: entries };
const output = join(root, generated);
if (check) {
  const trusted = realpathSync(args[0]);
  if (trusted.startsWith(realpathSync(root) + sep)) throw new Error("The pin must be outside the candidate");
  if (!isDeepStrictEqual(JSON.parse(readFileSync(trusted, "utf8")), pin) ||
      !isDeepStrictEqual(JSON.parse(readFileSync(output, "utf8")), manifest)) throw new Error("Unapproved drawing release");
} else {
  writeFileSync(output, JSON.stringify(manifest, null, 2) + "\n");
}
console.log(JSON.stringify(pin));
