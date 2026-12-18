import { viewerWorkspace } from "@/api/viewerWorkspace";
export type * from "gnomon-graph-viewer/source/shared/focusStore.ts";
export { cardFor, sameRef, sameFocus } from "gnomon-graph-viewer/source/shared/focusStore.ts";
export const { reportHover, reportSelection, reportPanels, setFollowTarget, putFocus, isFollowing, followedParticipant, mirroredFocus, focusToSend, clearFocus, subscribeFocus, useMirroredFocus, useShownPanel } = viewerWorkspace;
