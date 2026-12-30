import { useEffect, useState } from "react";
import type { DiagramSelection, SidebarPayload } from "gnomon-graph-viewer";
import { PALETTE } from "@maxitor/tokens";
import { RoomBar, RoomBanner, LeaveForServiceDialog } from "../../../packages/maxitor/maxitor-web/client/src/rooms/RoomBar";
import { NameDialog } from "../../../packages/maxitor/maxitor-web/client/src/rooms/NameDialog";
import { FollowFrame } from "../../../packages/maxitor/maxitor-web/client/src/rooms/FollowFrame";
import { PointerLayer } from "../../../packages/maxitor/maxitor-web/client/src/rooms/PointerLayer";
import { clearPointers, currentPointers, putPointer } from "../../../packages/maxitor/maxitor-web/client/src/rooms/pointerStore";
import { pageKeyOf, pageLabel, selectionOfPageKey } from "../../../packages/maxitor/maxitor-web/client/src/rooms/pageKey";
import type { RoomSession } from "../../../packages/maxitor/maxitor-web/client/src/rooms/useRoomSession";
import { viewerWorkspace } from "./drawings-data";

export const roomEntry = (entry: string) => /^diagram\.(room|circles|participant|invite|room-name|room-leave|room-banner|follow|pointers)$/.test(entry);

// Only the presentation uses the room interface. No session hook or network connection is mounted.
export function useRoomPreview(entry: string, scope: DiagramSelection | null, sidebar: SidebarPayload,
  open: (selection: DiagramSelection) => void, reset: () => void) {
  const page = scope && pageKeyOf(scope);
  const [present, join] = useState(roomEntry(entry) && !["diagram.room", "diagram.room-name", "diagram.room-banner"].includes(entry));
  const [dialog, ask] = useState<RoomSession["dialog"]>(entry === "diagram.room-name" ? { mode: "open", error: null } : null);
  const [inviting, invite] = useState(entry === "diagram.invite");
  const [leaving, confirm] = useState(entry === "diagram.room-leave");
  const [banner, announce] = useState<RoomSession["banner"]>(entry === "diagram.room-banner" ? { kind: "warn", text: "This room has ended.", open: true } : null);
  const [name, rename] = useState("Alex Kim");
  const [following, follow] = useState<string | null>(entry === "diagram.follow" ? "1" : null);
  const [hidden, hide] = useState(false);
  const [colours] = useState(() => PALETTE.map(key => getComputedStyle(document.documentElement).getPropertyValue("--mx-palette-" + key).trim()));
  const participants = [name, "Sam Rivera", "Jo Lee", "Nadia Ali", "Anna Chen", "Leo Martens"].map((name, i) => ({
    name, id: String(i), colour: colours[i + 1], visible: true, away: false,
    page: i === 2 ? pageKeyOf({ kind: "events_all" }) : page,
  }));
  const surface = viewerWorkspace.useDiagramSurface();
  useEffect(() => {
    if (!present || !surface) return;
    const rect = surface.element.getBoundingClientRect();
    const marker = surface.toDiagram({ x: rect.left + rect.width * 0.65, y: rect.top + rect.height * 0.42 });
    if (marker) putPointer("1", { ...marker, kind: "mouse", at: Date.now() });
    return clearPointers;
  }, [surface, present]);

  function go(id: string) {
    const target = participants.find(person => person.id === id)?.page;
    const selection = target && selectionOfPageKey(target);
    const pointer = currentPointers().get(id);
    if (selection && target !== page) open(selection);
    else if (pointer) surface?.centreOn(pointer);
  }
  const session: RoomSession = {
    inRoom: present, roomId: present ? "sample" : null, connection: present ? { kind: "open" } : null,
    room: present ? {
      roomId: "sample", source: "sample", youId: "0", createdBy: "0", participants, follows: { "0": following, "3": "0" },
      settings: {}, notices: [], fallbackPage: null, serverBuild: "sample", graphVersion: 0,
    } : null,
    dialog, banner, pageNotice: null, inviteOpen: inviting, hidePointers: hidden, pointersOff: false,
    requestOpen() { announce(null); ask({ mode: "open", error: null }); },
    requestRename() { ask({ mode: "rename", error: null }); },
    cancelDialog() { ask(null); },
    confirmName(value) { rename(value.trim()); invite(!present); join(true); ask(null); },
    leave() { follow(null); invite(false); join(false); },
    toggleHidePointers() { hide(!hidden); },
    dismissBanner() { announce(null); },
    openInvite() { invite(true); },
    closeInvite() { invite(false); },
    send() {}, setPageSetting() {}, dismissPageNotice() {},
  };
  return {
    reset: () => present ? confirm(true) : reset(),
    bar: (compact: boolean) => <RoomBar session={session} canOpen compact={compact} page={page}
      pageLabel={target => pageLabel(target, sidebar)} onGoTo={go} onFollow={id => { go(id); follow(id); }} onStopFollowing={() => follow(null)} />,
    overlay: <>
      <RoomBanner banner={banner} onOpenRoom={session.requestOpen} onDismiss={session.dismissBanner} />
      <NameDialog mode={dialog?.mode ?? null} initialName={name} pageLabel={pageLabel(page, sidebar)}
        error={null} onCancel={session.cancelDialog} onConfirm={session.confirmName} />
      <LeaveForServiceDialog open={leaving} onCancel={() => confirm(false)}
        onConfirm={() => { confirm(false); session.leave(); reset(); }} />
      <FollowFrame following={participants.find(person => person.id === following) ?? null} onStop={() => follow(null)} />
      {present && !hidden && surface && <PointerLayer surface={surface} participants={[participants[1]]} followed={following} />}
    </>,
  };
}
