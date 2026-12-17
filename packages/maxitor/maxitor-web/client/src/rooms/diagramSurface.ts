import { viewerWorkspace } from "@/api/viewerWorkspace";
export type * from "gnomon-graph-viewer/source/shared/diagramSurface.ts";
export { useSvgDiagramSurface } from "gnomon-graph-viewer/source/shared/diagramSurface.ts";
export const { registerDiagramSurface, surfaceOfHalf, useHalfSurface, useDiagramSurface } = viewerWorkspace;
