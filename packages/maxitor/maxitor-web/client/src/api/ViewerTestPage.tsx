import type { ReactNode } from "react";
import { WorkspaceContext } from "gnomon-graph-viewer/workspace";
import { viewerWorkspace } from "./viewerWorkspace";

/** Test the drawing hooks against the same page instance as the viewer's room adapters. */
export function ViewerTestPage({ children }: { children: ReactNode }) {
  return <WorkspaceContext.Provider value={viewerWorkspace}>{children}</WorkspaceContext.Provider>;
}
