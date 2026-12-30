// Publish only typed reads used by the examples, split so opening an ERD does not transfer a map.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, mkdirSync, readdirSync } from "node:fs";
import { gzipSync, gunzipSync } from "node:zlib";

const source = new URL("../../../../../tests/shared_diagrams/resources/", import.meta.url);
const target = new URL("../components/design-system/diagramSamples/", import.meta.url);
const manifest = JSON.parse(readFileSync(new URL("manifest.json", source)));
const archive = readFileSync(new URL("diagrams.json.gz", source));
assert.equal(createHash("sha256").update(archive).digest("hex"), manifest.sha256);
const { reads, points } = JSON.parse(gunzipSync(archive));
const groups = {
  diagrams: ["sidebar", "domains", "kinds", "lifecycle", "entities", "useCases", "events", "compare", "inside"],
  map: ["overview", "changes"],
  areas: ["area"],
  cards: ["card", "differences"],
};
const write = process.argv.includes("--write");
if (write) mkdirSync(target, { recursive: true });
for (const [part, operations] of Object.entries(groups)) {
  const selected = {};
  for (const point of ["A", "B", "AB", "BA"]) {
    selected[point] = {};
    for (const kind of operations) {
      const rows = reads[point][kind];
      if (!rows) continue;
      assert.equal(Object.keys(rows).length, manifest.reads[point][kind]);
      selected[point][kind] = kind === "events" ? { "": rows[""].events_explorer } : rows;
    }
  }
  const expected = JSON.stringify({ points, reads: selected });
  const url = new URL(part + ".json", target);
  const marker = "maxitor-diagram-sample-v1";
  if (write) {
    const data = gzipSync(expected, { level: 9 }).toString("base64");
    writeFileSync(url, JSON.stringify({ marker, source: manifest.sha256, data }) + "\n");
  }
  const packed = JSON.parse(readFileSync(url));
  assert.deepEqual(Object.keys(packed).sort(), ["data", "marker", "source"]);
  assert.equal(packed.marker, marker);
  assert.equal(packed.source, manifest.sha256);
  assert(gunzipSync(Buffer.from(packed.data, "base64")).equals(Buffer.from(expected)), "Changed diagram sample: " + part);
}
assert.deepEqual(readdirSync(target).sort(), Object.keys(groups).map(name => name + ".json").sort());
console.log("Verified public diagram samples against " + manifest.sha256);
