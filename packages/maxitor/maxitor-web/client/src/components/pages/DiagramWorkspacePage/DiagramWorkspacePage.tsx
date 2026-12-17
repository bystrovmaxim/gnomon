import { useEffect, useId, useMemo } from "react";
import { Diagram, type DiagramInput, type DiagramSelection } from "gnomon-graph-viewer";
import { useHalf, type Half } from "gnomon-graph-viewer/workspace";
import { viewerReader } from "@/api/diagramReader";
import { viewerWorkspace } from "@/api/viewerWorkspace";
import { followedScreen } from "@/rooms/follow";
// src/components/pages/DiagramWorkspacePage/DiagramWorkspacePage.tsx
import Box from "@mui/material/Box";
import { SideBySide } from "@/components/diagrams/SideBySide";

/** Same dot grid as ``ErdGraphvizCanvas`` — empty workspace before any diagram is chosen. */
const EMPTY_WORKSPACE_SX = {
  flex: 1,
  minWidth: 0,
  minHeight: 0,
  bgcolor: "#f4f5f7",
  backgroundImage: "radial-gradient(rgba(160, 168, 180, 0.42) 1px, transparent 1px)",
  backgroundSize: "20px 20px",
} as const;

const workspace = { ...viewerWorkspace, followedScreen };

type DiagramWorkspacePageProps = {
  generation: number;
  revisions?: { a: string | null; b: string | null };
  diagram: DiagramSelection | null;
  /** Go to the ERD of all domains, for a browser that cannot draw the map. */
  onOpenErd?: () => void;
  /** Open a page from a link on a card. */
  onOpenDiagram?: (selection: DiagramSelection) => void;
  /** In Side by side, the two versions; ``null`` shows one diagram (spec 044). */
  halves?: { a: Half; b: Half } | null;
};

/** The viewer of ``diagram``, or the empty surface. */
function DiagramOf({ diagram, onOpenErd, onOpenDiagram, generation, revisions }: DiagramWorkspacePageProps) {
  const instance = useId();
  const side = useHalf()?.side;
  const binding = useMemo(() => {
    if (!diagram) return null;
    const before = revisions?.a;
    const after = revisions?.b ?? "live";
    const input: DiagramInput = {
      version: 1, source: "viewer", generation, scope: diagram, instance, region: side ?? "main",
      revisions: !before ? { mode: "one", revision: after } :
        side ? { mode: "split", side, before, after } : { mode: "diff", before, after },
    };
    return { input, read: viewerReader(input) };
  }, [diagram, generation, instance, side, revisions?.a, revisions?.b]);
  if (binding) return <Diagram {...binding} workspace={workspace} onOpen={onOpenDiagram} onOpenErd={onOpenErd} />;
  return <Box sx={EMPTY_WORKSPACE_SX} aria-label="Diagram workspace" />;
}

/** Central workspace: full graph, ERD, use-case, lifecycle, or empty dotted surface from sidebar selection. */
export function DiagramWorkspacePage({ diagram, onOpenErd, onOpenDiagram, halves = null, generation, revisions }: DiagramWorkspacePageProps) {
  // Flipping a phone comparison unmounts one half before the other can reuse its warm layout worker.
  useEffect(() => diagram?.kind === "erd" ? workspace.layoutClient.acquire() : undefined, [diagram?.kind]);
  const drawing = <DiagramOf generation={generation} revisions={revisions} diagram={diagram} onOpenErd={onOpenErd} onOpenDiagram={onOpenDiagram} />;
  return (
    <Box
      sx={{
        flex: 1,
        minWidth: 0,
        minHeight: 0,
        display: "flex",
        flexDirection: "column",
        bgcolor: "#f4f5f7",
        overflow: "hidden",
      }}
    >
      {halves ? <SideBySide a={halves.a} b={halves.b}>{drawing}</SideBySide> : drawing}
    </Box>
  );
}
