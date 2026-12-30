"use client";

import type { ReactNode, Ref } from "react";
import { Button, Dialog } from "@maxitor/panel";
import { Icon } from "@/components/marks";
import { colorOf, initials } from "@/lib/colors";
import type { HeaderMenu, Person, Presence } from "@/lib/presence";

export function PresenceView({presence, pop, setPop, preview, problem, seconds, takeLead, onStop, onActions, offer}: {
  presence: Presence;
  pop: HeaderMenu | null;
  setPop: (value: HeaderMenu | null) => void;
  preview?: boolean;
  problem?: string;
  seconds: number;
  takeLead?: ReactNode;
  onStop: () => void;
  onActions: () => void;
  offer: (person: Person) => ReactNode;
}) {
  const person = presence.people.find(row => pop === `person:${row.id}`);
  const showPeople = pop === "people" && presence.people.length > 0;
  const togglePerson = (id: string) => setPop(pop === `person:${id}` ? null : `person:${id}`);
  const overflowButton = (hidden: number, className: string) => hidden > 0 && (
    <button type="button" className={`mx-people-button ${className}`} aria-label="More people on this page"
      aria-expanded={showPeople} onClick={() => setPop(showPeople ? null : "people")}>+{hidden}</button>
  );
  return <>
    {presence.leader ? <>
      <span className="mx-follow-desktop">
        <span className="mx-follow-status" title={presence.leader}>Following <strong>{presence.leader}</strong></span>
        <Button title="Stop following" onClick={onStop}>Stop</Button>
        {takeLead}
      </span>
      <Button className="mx-follow-mobile" onClick={onActions} aria-haspopup="dialog"
        aria-label={`Following ${presence.leader} · actions`}>Following{seconds ? ` (${seconds}s)` : ""}<Icon.down /></Button>
    </> : null}
    {presence.blocked ? <span className="mx-presence-notice" role="status">This section is unavailable</span> : null}
    {presence.error || problem ? <span className="mx-presence-notice" role="status">{problem || presence.error}</span> : null}
    {presence.unavailable ? <span role="status" className="mx-presence-notice">Collaborative viewing is temporarily unavailable</span> : null}
    {presence.people.slice(0, 3).map((row, index) => (
      <button key={row.id} type="button" className={`mx-person${row.away ? " away" : ""}${index > 0 ? " mx-desktop-person" : ""}`}
        style={{ background: colorOf(row.id) }} title={row.name} aria-label={`View ${row.name}`}
        aria-expanded={person?.id === row.id} onClick={() => togglePerson(row.id)}>
        {initials(row.name)}<small>{row.followers}</small>
      </button>
    ))}
    {overflowButton(presence.people.length - 3, "mx-more-desktop")}
    {overflowButton(presence.people.length - 1, "mx-more-mobile")}
    {showPeople ? (
      <div className="mx-menu mx-people-list" inert={preview || undefined} role="group" aria-label="People on this page">
        <div className="mx-menu-group">People on this page</div>
        {presence.people.map(row => <button key={row.id} type="button" className="mx-menu-item" onClick={() => togglePerson(row.id)}>
          {row.name}<span className="mx-code">{row.away ? "Reconnecting" : row.id === presence.self ? "You" : ""}</span>
        </button>)}
      </div>
    ) : null}
    {person ? (
      <div className="mx-menu mx-people-list" inert={preview || undefined} role="group" aria-label={person.name}>
        <div className="mx-menu-who"><b>{person.name}{person.id === presence.self ? " · You" : ""}</b>
          {person.followers} {person.followers === 1 ? "follower" : "followers"}
        </div>
        {person.away ? <div className="mx-menu-item">Reconnecting…</div>
          : person.id === presence.self ? null
          : presence.self && presence.followSupported ? offer(person)
          : <div className="mx-menu-item" role="status">{presence.followSupported === false ? "This server does not support following." : "Connecting…"}</div>}
      </div>
    ) : null}
  </>;
}

export function FollowButton({busy, onFollow}: {busy?: boolean; onFollow: () => void}) {
  return <button type="button" className="mx-menu-item" disabled={busy} onClick={onFollow}>Follow</button>;
}

export function FollowingDialogs({leader, takeLead, leadSheet, setLeadSheet, confirmStop, setConfirmStop, stop}: {
  leader?: string | null;
  takeLead?: ReactNode;
  leadSheet: boolean;
  setLeadSheet: (value: boolean) => void;
  confirmStop: boolean;
  setConfirmStop: (value: boolean) => void;
  stop: () => void;
}) {
  return <>
    {leadSheet && leader ? <Dialog title={`Following ${leader}`} onClose={() => setLeadSheet(false)}>
      {takeLead}
      <Button onClick={() => { setLeadSheet(false); setConfirmStop(true); }}>Stop following</Button>
    </Dialog> : null}
    {confirmStop && leader ? <Dialog title="Stop following?" onClose={() => setConfirmStop(false)}>
      <Button onClick={() => { setConfirmStop(false); stop(); }}>Stop following</Button>
      <Button onClick={() => setConfirmStop(false)}>Keep following</Button>
    </Dialog> : null}
  </>;
}

export function ReturnCamera({buttonRef, leader, leaderId, onReturn}: {
  buttonRef?: Ref<HTMLButtonElement>;
  leader: string;
  leaderId?: string;
  onReturn: () => void;
}) {
  return (
    <button ref={buttonRef} type="button" className="mx-return-camera" style={{color: colorOf(leaderId ?? leader)}}
      aria-label={`Return to ${leader}’s view`} title={`Return to ${leader}’s view`} onClick={onReturn}>
      <svg viewBox="0 0 24 24" className="mx-pict" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
        <circle cx="12" cy="12" r="7" /><circle cx="12" cy="12" r="2"/><path d="M12 1v4m0 14v4M1 12h4m14 0h4"/>
      </svg>
    </button>
  );
}
