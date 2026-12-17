import { createWorkspace } from "gnomon-graph-viewer/source/shared/workspace.ts";
import { useCurrentPage, usePageSetting } from "@/lib/pageSettings";

/** The viewer owns a single page, including its split panes and the controls in the header. */
export const viewerWorkspace = createWorkspace({ useCurrentPage, usePageSetting, followedScreen: () => null });
