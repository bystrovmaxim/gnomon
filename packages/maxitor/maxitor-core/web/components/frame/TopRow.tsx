// packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx
// The frame's top row (spec 077, FR-004, and spec 085, FR-011): the organization with its switch, the crumbs of the
// entered levels and the open page, the time scale (spec 079), the place of who is on the page (#76), and the
// person's icon with its menu. A crumb of an entered level steps the panel out to that level.
"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { signOut } from "@/app/actions";
import { InviteDialog } from "@/components/InviteDialog";
import { SignInMethods } from "@/components/SignInMethods";
import { Icon } from "@/components/marks";
import { colorOf, initials } from "@/lib/colors";
import type { Me } from "@/lib/core";

import type { Presence } from "@/lib/presence";

type Pop = "people" | "me" | "orgs" | "methods" | "invite" | null;

export function TopRow({
  presence,
  account,
  current,
  path,
  onCrumb,
  methods,
  switchTo,
  onMenu,
  moment,
}: {
  presence: Presence;
  account: Me;
  current: { code: string; name: string; isAdmin: boolean; mayInvite: boolean };
  /** The entered levels of the panel, the deepest last, and the open page: the crumbs of the top row. */
  path: { title: string; level: number | null }[];
  /** A crumb of an entered level was clicked: the panel steps out to it. */
  onCrumb: (level: number) => void;
  /** The sign-in methods dialog to open on arrival, as the address asks after linking a way in. */
  methods: string | null;
  /** The address of the same page in another organization. */
  switchTo: (code: string) => string;
  onMenu: () => void;
  /** The time scale of the open page: its pill, and the card hanging from it. */
  moment: ReactNode;
}) {
  const [pop, setPop] = useState<Pop>(methods ? "methods" : null);
  const orgs = account.organizations;

  const orgItems = orgs.map((o) => (
    <Link key={o.code} className="mx-menu-item" href={switchTo(o.code)} onClick={() => setPop(null)}>
      <span className="mx-menu-mark" style={{ background: colorOf(o.code) }}>{o.name[0]}</span>
      {o.name}
      {current.code === o.code ? <span className="mx-tick"><Icon.check /></span> : <span className="mx-code">/w/{o.code}</span>}
    </Link>
  ));

  return (
    <>
      <div className="mx-top">
        <button type="button" className="mx-burger" aria-label="The organization's tree" onClick={onMenu}>
          <Icon.menu />
        </button>
        <span className="mx-logo"><span className="mx-logo-mark">M</span><span className="mx-logo-name">Maxitor</span></span>
        <span className="mx-org">
          <Link title={current.name} className="mx-org-name" href={`/w/${current.code}`}><span className="mx-org-kind">org</span>{current.name}</Link>
          {orgs.length > 1 ? (
            <button type="button" className="mx-org-switch" title="Your organizations" aria-label="Your organizations" onClick={() => setPop(pop === "orgs" ? null : "orgs")}>
              <Icon.down />
            </button>
          ) : null}
        </span>
        <nav className="mx-path" aria-label="Path">
          {path.map((step, index) => (
            <span key={`${index}-${step.title}`} style={{ display: "contents" }}>
              <span className="mx-path-sep">›</span>
              {step.level === null ? (
                <span title={step.title} className="mx-path-step">{step.title}</span>
              ) : (
                <button type="button" className="mx-path-step mx-path-link" onClick={() => onCrumb(step.level as number)} title={`${step.title} — Step the panel out to this level`}>
                  {step.title}
                </button>
              )}
            </span>
          ))}
        </nav>
        <span className="mx-slot mx-slot-moment" data-slot="moment">{moment}</span>
        <span className="mx-slot mx-people" data-slot="presence">
          {presence.unavailable ? <span role="status" className="mx-presence-notice">Collaborative viewing is temporarily unavailable</span> : null}
          {presence.people.length > 0 ? (
            <button type="button" className="mx-people-button" aria-expanded={pop === "people"} aria-label={`People on this page (${presence.people.length})`}
              onClick={() => setPop(pop === "people" ? null : "people")}>
              {presence.people.slice(0, 3).map(person => (
                <span key={person.id} className={`mx-person${person.away ? " away" : ""}`} style={{ background: colorOf(person.id) }} title={person.name}>
                  {initials(person.name)}<small>{person.followers}</small>
                </span>
              ))}
              {presence.people.length > 3 ? <span className="mx-more-desktop">+{presence.people.length - 3}</span> : null}
              {presence.people.length > 1 ? <span className="mx-more-mobile">+{presence.people.length - 1}</span> : null}
            </button>
          ) : null}
          {pop === "people" && presence.people.length > 0 ? (
            <div className="mx-menu mx-people-list" aria-label="People on this page">
              <div className="mx-menu-group">People on this page</div>
              {presence.people.map(person => <div key={person.id} className="mx-menu-item"><span>{person.name}</span>
                <span className="mx-code">{person.away ? "Reconnecting · " : ""}{person.followers} followers</span></div>)}
            </div>
          ) : null}
        </span>
        <button
          type="button"
          className={`mx-avatar${pop === "me" ? " on" : ""}`}
          style={{ background: colorOf(account.account_id) }}
          title={`${account.name}\n${account.email}`}
          aria-label={`${account.name}, ${account.email}`}
          onClick={() => setPop(pop === "me" ? null : "me")}
        >
          {initials(account.name)}
        </button>
        {pop === "me" ? (
          <div className="mx-menu">
            <div className="mx-menu-who"><b>{account.name}</b>{account.email}</div>
            <div className="mx-menu-group">Organizations</div>
            {orgItems}
            <a className="mx-menu-item" href="/new"><Icon.plus />Register an organization</a>
            {current.mayInvite ? (
              <button type="button" className="mx-menu-item" onClick={() => setPop("invite")}><Icon.mail />Invite to {current.name}</button>
            ) : null}
            <hr />
            <button type="button" className="mx-menu-item" onClick={() => setPop("methods")}><Icon.key />Sign-in methods</button>
            <button type="button" className="mx-menu-item" onClick={() => void signOut()}><Icon.out />Sign out</button>
          </div>
        ) : null}
        {pop === "orgs" ? (
          <div className="mx-menu left">
            <div className="mx-menu-group">Your organizations</div>
            {orgItems}
          </div>
        ) : null}
      </div>
      {pop === "me" || pop === "orgs" || (pop === "people" && presence.people.length > 0) ? <div className="mx-veil" onClick={() => setPop(null)} /> : null}
      {pop === "methods" ? <SignInMethods account={account} back={`/w/${current.code}`} notice={methods} onClose={() => setPop(null)} /> : null}
      {pop === "invite" ? <InviteDialog code={current.code} organization={current.name} admin={current.isAdmin} onClose={() => setPop(null)} /> : null}
    </>
  );
}
