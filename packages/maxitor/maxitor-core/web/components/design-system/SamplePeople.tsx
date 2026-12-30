"use client";

import { useEffect, useState } from "react";
import { NotificationStack } from "@/components/frame/NotificationStack";
import { FollowButton, FollowingDialogs, PresenceView, ReturnCamera } from "@/components/frame/PresenceView";
import { Notifications } from "@/lib/notifications";
import type { HeaderMenu } from "@/lib/presence";

const peers = ["Olivia King", "Mina Park", "Sam Flores", "Jules Reyes"].map((name, i) => ({
  id: "guest-" + i, name, followers: i === 0 ? 2 : 0, away: i === 3,
}));

/** Use the workspace controls with local choices. No presence connection, editor probe or saved notices. */
export function useSamplePeople(entry: string) {
  const [pop, setPop] = useState<HeaderMenu | null>(entry === "core.follow-offer" ? "person:guest-0" : null);
  const [leader, follow] = useState(entry === "core.following" || entry === "core.return-camera" ? peers[0] : null);
  const [detached, detach] = useState(entry === "core.return-camera");
  const [leadSheet, setLeadSheet] = useState(false);
  const [confirmStop, setConfirmStop] = useState(false);
  const [notices] = useState(() => {
    const queue = new Notifications("sample", "sample");
    if (entry === "core.notifications") queue.panel("Notes", "Your draft was saved.");
    return queue;
  });
  const close = () => setPop(null);
  useEffect(() => {
    if (!pop) return;
    function dismiss(e: KeyboardEvent) { if (e.key === "Escape" && !e.defaultPrevented) setPop(null); }
    window.addEventListener("keydown", dismiss);
    return () => window.removeEventListener("keydown", dismiss);
  }, [pop]);
  return {
    dismiss: pop ? close : undefined,
    people: <PresenceView presence={{people: entry === "core.presence" ? peers : [peers[0]], self: "anna",
      followSupported: true, unavailable: false, leader: leader?.name}}
      pop={pop} setPop={setPop} seconds={0} onStop={() => setConfirmStop(true)}
      onActions={() => setLeadSheet(true)}
      offer={person => <FollowButton onFollow={() => { close(); follow(person); }}/>}/>,
    feedback: <>
      <NotificationStack notices={notices}/>
      <FollowingDialogs leader={leader?.name} leadSheet={leadSheet} setLeadSheet={setLeadSheet}
        confirmStop={confirmStop} setConfirmStop={setConfirmStop} stop={() => { follow(null); detach(false); }}/>
      {leader && detached && <ReturnCamera leaderId={leader.id} leader={leader.name} onReturn={() => detach(false)}/>}
    </>,
  };
}
