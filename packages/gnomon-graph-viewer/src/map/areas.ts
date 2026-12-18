import type { MapArea, MapDetail } from "../model/map";
import type { Point } from "../shared/coordinates";

export function areasInView(areas: MapArea[], a: Point, b: Point): MapArea[] {
  const [left, right] = [Math.min(a.x, b.x), Math.max(a.x, b.x)];
  const [top, bottom] = [Math.min(a.y, b.y), Math.max(a.y, b.y)];
  return areas.filter(area => area.x + area.radius > left && area.x - area.radius < right &&
    area.y + area.radius > top && area.y - area.radius < bottom);
}

export function evictions(
  loaded: ReadonlyMap<number, { detail: MapDetail; usedAt: number }>, inView: ReadonlySet<number | undefined>, limit: number,
): number[] {
  let held = [...loaded.values()].reduce((sum, entry) => sum + entry.detail.nodes.length, 0);
  const drop: number[] = [];
  if (held <= limit) return drop;
  for (const [index, entry] of [...loaded].sort((a, b) => a[1].usedAt - b[1].usedAt)) {
    if (held <= limit) break;
    if (inView.has(index)) continue;
    drop.push(index);
    held -= entry.detail.nodes.length;
  }
  return drop;
}
