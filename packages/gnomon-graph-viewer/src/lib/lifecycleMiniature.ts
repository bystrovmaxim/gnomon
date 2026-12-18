import type { DrawingReads } from "../shared/reads";
// src/lib/lifecycleMiniature.ts
/**
 * A lifecycle drawn small for a card (spec 043, FR-016, FR-019): read and drawn only when its card opens, and kept for the
 * version or pair on screen, so opening it again costs nothing. A comparison marks it as the full diagram does.
 */
import { loadGraphvizWasm } from "../erd/hooks/useGraphviz";
import { buildLifecycleFsmDotSource } from "./buildLifecycleFsmDotSource";
import { nothingChanged } from "./erdDiff";
import { lifecycleCounts, loadLifecycle, loadLifecycleDiff, unmarkedLifecycle } from "./lifecycleDiff";


/** Graphviz's drawing, ready to scale to a card: its size comes from the ``viewBox``, and no native tooltip is left in it. */
export function fittedSvg(svg: string): string {
  return svg
    .replace(/<\?xml[\s\S]*?\?>|<!DOCTYPE[\s\S]*?>/g, "")
    .replace(/<svg width="[^"]*" height="[^"]*"/, "<svg")
    .replace(/<title>[^<]*<\/title>/g, "")
    .replace(/ xlink:title="[^"]*"/g, "");
}

async function drawMiniature(reads: DrawingReads, lifecycleId: string): Promise<string | null> {
  const diffing = reads.base !== null;
  const read = await (diffing ? loadLifecycleDiff(reads, lifecycleId) : loadLifecycle(reads, lifecycleId));
  if (!read) return null;
  const data = diffing && nothingChanged(lifecycleCounts(read)) ? unmarkedLifecycle(read) : read;
  const graphviz = await loadGraphvizWasm();
  return fittedSvg(graphviz.layout(buildLifecycleFsmDotSource(data, "LR"), "svg", "dot"));
}

/** The drawing of ``lifecycleId`` in what is on screen; ``null`` when no version holds it. A failed read is not kept. */
export function lifecycleMiniature(reads: DrawingReads, lifecycleId: string): Promise<string | null> {
  const kept = reads.miniatures;
  const key = lifecycleId;
  const known = kept.get(key);
  if (known) return known;
  const drawn = drawMiniature(reads, lifecycleId);
  kept.set(key, drawn);
  drawn.catch(() => kept.delete(key));
  return drawn;
}
