export type DiffStatus = "added" | "removed" | "changed" | "unchanged";

export type DiffCounts = { added: number; removed: number; changed: number };

export type CompareResult = {
  counts: { nodes: DiffCounts; edges: DiffCounts };
  nodes: Record<string, Exclude<DiffStatus, "unchanged">>;
  edges: Record<string, Exclude<DiffStatus, "unchanged">>;
  sha_a?: string;
  sha_b?: string;
};

export type ElementDifference = { path: string[]; change: "added" | "removed" | "changed"; before?: unknown; after?: unknown };

export type CompareElementResult = { status: DiffStatus; differences: ElementDifference[] };

export type ChangedPart = {
  kind: "node" | "edge";
  id: string;
  label: string;
  type: string;
  /** What of the action it belongs to: ``Params``, ``Result``, an aspect, or ``Links``. */
  group: string;
  status: Exclude<DiffStatus, "unchanged">;
  differences: ElementDifference[];
};

export type ChangedInside = Record<string, ChangedPart[]>;

export type ElementCardRead = { id: string; type: string; label: string; description: string | null; lifecycle_id: string | null; vocabulary?: boolean | null };
