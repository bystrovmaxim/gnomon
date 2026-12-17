import type { DiffStatus } from "./compare";

/** What a comparison can say of an element: an element it does not name is unchanged. */
export type MapMark = Exclude<DiffStatus, "unchanged">;

/** One cell of a sketch: ``[column, row, type index, count, chain index, status index]``. */
export type MapSketchCell = [number, number, number, number, number, number];

/** A coarse grid of an area's nodes around its centre. */
export type MapSketch = { cell: number; cells: MapSketchCell[] };

/** One area of the map, as the overview gives it. */
export type MapArea = {
  id: string;
  name: string;
  colour: string;
  x: number;
  y: number;
  radius: number;
  counts: Record<string, number>;
  sketch?: MapSketch;
  failed?: boolean;
  /** In a comparison, an area only one version has. */
  status?: "added" | "removed";
  /** In a comparison, what changed here: by node type, how many of each status. */
  changes?: Record<string, Partial<Record<MapMark, number>>>;
};

/** One pair of areas' links. */
export type MapBundle = [string, string, number, Record<string, number>, Partial<Record<MapMark, number>>?];

/** A version's map, without its nodes. */
export type MapOverview = {
  state: "ready" | "laying-out";
  types: string[];
  type_colours: Record<string, string>;
  /** The distinct lists of types above a node. */
  chains: string[][];
  areas: MapArea[];
  /** Both areas' ids, how many links join them, those links by their ends (``Type>Above|Type``) and, in a comparison, the changed ones by status. */
  bundles: MapBundle[];
  shared: { id: string; domains: string[] }[];
  /** In a comparison, how many drawn links changed; absent or ``null`` for one version. */
  links_changed?: number | null;
};

/** Whether ``overview`` is a comparison's: one version's answer carries no count of changed links, absent or ``null``. */
export function comparesTwo(overview: MapOverview): boolean {
  return overview.links_changed !== undefined && overview.links_changed !== null;
}

/** One node of an area, at its place on the map. */
export type MapNode = { id: string; label: string; type: string; level: number; x: number; y: number; chain?: number; diff?: MapMark; glance?: MapMark };

/** One link of an area, with the level from which both its ends show. */
export type MapLink = { id: string; source: string; target: string; type: string; level: number; diff?: MapMark; was?: string };

/** One area up to a level. */
export type MapDetail = { nodes: MapNode[]; edges: MapLink[]; across: MapLink[] };

/** One changed node or link of a pair, in the order the map steps through them; a link stands at its middle, and ``span`` says how far apart its ends are. */
export type MapChange = { id: string; label: string; area: string; type: string; status: MapMark; x: number; y: number; level: number; span?: number; ends: MapChangeEnd[] };

/** What a filter asks of a node a change stands on: its id, home area, type, chain index and status. */
export type MapChangeEnd = [string, string, string, number, string];

/** How long to wait before asking again whether a version is laid out. */
