// packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx
// The frame's top row (spec 077, FR-004, and spec 085, FR-011): the organization with its switch, the crumbs of the
// entered levels and the open page, the people on the page (#76), the time scale (spec 079), and the
// person's icon with its menu. A crumb of an entered level steps the panel out to that level.
"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";

import { FormMirror, watchForm, type FormPreview, type Surface } from "@maxitor/panel/windows";
import { signOut } from "@/app/actions";
import { InviteDialog } from "@/components/InviteDialog";
import { SignInMethods } from "@/components/SignInMethods";
import { Icon } from "@/components/marks";
import { waitForPanels } from "./PageFrame";
import { colorOf, initials } from "@/lib/colors";
import type { Me } from "@/lib/core";

import { resolveFollowEditors, type EditorChoice } from "@maxitor/panel/collaboration";
import { Dialog, Button } from "@maxitor/panel";
import type { HeaderMenu, Presence, ShellView } from "@/lib/presence";

type Pop = HeaderMenu | null;

export function TopRow({
  presence,
  owner,
  installation,
  account,
  current,
  path,
  onCrumb,
  methods,
  switchTo,
  onMenu,
  moment,
}: {
  presence: Presence & {observePreview: (surface: Surface, value: FormPreview | null) => void; observeShell: (update: ShellView) => void; takeLead: () => void; command: (target: string | null) => void};
  owner: string | null;
  installation?: string | null;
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
  const [localPop, setPop] = useState<Pop>(methods ? "methods" : null);
  const {observeShell, observePreview, shell} = presence;
  useEffect(() => {
    if (localPop === "invite" && !presence.leader) {
      return watchForm(document, "header", !!presence.sharingPreview, value => observePreview("header", value));
    }
  }, [localPop, presence.leader, presence.sharingPreview, observePreview]);
  useEffect(() => {
    const menu = localPop?.startsWith("person:") ? "person" : localPop as ShellView["menu"];
    observeShell({menu:menu || undefined, person:menu === "person" ? localPop?.slice(7) : undefined});
  }, [localPop, observeShell]);
  const remotePop: Pop = shell?.menu === "person" ? (shell.person ? `person:${shell.person}` : null) : shell?.menu ?? null;
  const pop = localPop ?? remotePop;
  const preview = !localPop && !!remotePop;
  const [target, setTarget] = useState<string | null>(null);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmStop, setConfirmStop] = useState(false);
  useEffect(() => {
    const escape = (event: Event) => {
      if (event instanceof KeyboardEvent && (event.key !== "Escape" || event.defaultPrevented)) return;
      if (document.querySelector('[role="dialog"], dialog[open], [aria-haspopup][aria-expanded="true"]')) return;
      if (pop) { setPop(null); return; }
      if (presence.leader && !target) setConfirmStop(true);
    };
    window.addEventListener("keydown", escape);
    window.addEventListener("maxitor:panel-escape", escape);
    return () => {
      window.removeEventListener("keydown", escape);
      window.removeEventListener("maxitor:panel-escape", escape);
    };
  }, [pop, presence.leader, target]);
  const prepare = async (person: string, choice: EditorChoice) => {
    if (busy) return;
    setBusy(true);
    setProblem("");
    try {
      const address = window.location.href;
      const frames = Array.from(document.querySelectorAll<HTMLIFrameElement>("iframe.mx-panel-frame"));
      const changed = () => address !== window.location.href || frames.some(frame => !frame.isConnected);
      const ready = await waitForPanels(frames);
      if (!ready || changed()) {
        setTarget(null);
        setProblem(changed() ? "The page changed. Choose the person again." : "The page is still loading. Try following again.");
        return;
      }
      const answers = await Promise.all([resolveFollowEditors(choice), ...frames.map(frame => new Promise<string>(resolve => {
        const pipe = new MessageChannel();
        const finish = (value: string) => { clearTimeout(timeout); pipe.port1.close(); resolve(value); };
        const timeout = setTimeout(() => finish("unsupported"), choice === "save" ? 30000 : 2000);
        pipe.port1.onmessage = event => finish(event.data);
        frame.contentWindow?.postMessage({type:"panel.followEditor",choice}, window.location.origin,[pipe.port2]);
      }))]);
      if (changed()) {
        setTarget(null);
        setProblem("The page changed. Choose the person again.");
        return;
      }
      if (answers.every(result => result === "clean")) { setTarget(null); setPop(null); presence.command(person); }
      else if (answers.includes("unsupported")) { setTarget(null); setProblem("This page needs an update before you can follow."); }
      else { setTarget(person); if (answers.includes("failed")) setProblem("Changes could not be saved. Your editor is still open."); }
    } catch { setTarget(person); setProblem("Changes could not be saved. Your editor is still open."); }
    finally { setBusy(false); }
  };
  const person = presence.people.find(row => pop === `person:${row.id}`);
  const showPeople = pop === "people" && presence.people.length > 0;
  const togglePerson = (id: string) => setPop(pop === `person:${id}` ? null : `person:${id}`);
  const overflowButton = (hidden: number, className: string) => hidden > 0 && (
    <button type="button" className={`mx-people-button ${className}`} aria-label="More people on this page"
      aria-expanded={showPeople} onClick={() => setPop(showPeople ? null : "people")}>+{hidden}</button>
  );
  const [leadSheet, setLeadSheet] = useState(false);
  const cooldownUntil = presence.cooldownUntil ?? 0;
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    setNow(Date.now());
    if (cooldownUntil <= Date.now()) return;
    const timer = window.setInterval(() => {
      setNow(Date.now());
      if (Date.now() >= cooldownUntil) window.clearInterval(timer);
    }, 200);
    return () => window.clearInterval(timer);
  }, [cooldownUntil]);
  const seconds = Math.min(3, Math.max(0, Math.ceil((cooldownUntil - now) / 1000)));
  const takeLead = presence.takeLeadSupported && presence.leader ? (
    <Button disabled={seconds > 0 || !presence.canTakeLead}
      title={presence.canTakeLead ? undefined : "The leader’s page does not support draft recovery."}
      onClick={() => { setLeadSheet(false); presence.takeLead(); }}>
      {seconds ? `Take lead (${seconds}s)` : "Take lead"}
    </Button>
  ) : null;
  const orgs = preview ? account.organizations.filter(o => o.code === current.code) : account.organizations;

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
        <span className="mx-slot mx-people" data-slot="presence">
          {presence.leader ? <>
            <span className="mx-follow-desktop">
              <span className="mx-follow-status" title={presence.leader}>Following <strong>{presence.leader}</strong></span>
              <Button title="Stop following" onClick={() => setConfirmStop(true)}>Stop</Button>
              {takeLead}
            </span>
            <Button className="mx-follow-mobile" onClick={() => setLeadSheet(true)} aria-haspopup="dialog"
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
                : presence.self && presence.followSupported ? <FollowOffer key={JSON.stringify([current.code, owner, installation, person.id])} owner={owner} installation={installation} organization={current.code} busy={busy} onFollow={() => void prepare(person.id, "probe")} />
                : <div className="mx-menu-item" role="status">{presence.followSupported === false ? "This server does not support following." : "Connecting…"}</div>}
            </div>
          ) : null}
        </span>
        <span className="mx-slot mx-slot-moment" data-slot="moment">{moment}</span>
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
          <div className="mx-menu" inert={preview || undefined}>
            <div className="mx-menu-who"><b>{preview ? presence.leader : account.name}</b>{!preview && account.email}</div>
            <div className="mx-menu-group">Organizations</div>
            {orgItems}
            <a className="mx-menu-item" href="/new"><Icon.plus />Register an organization</a>
            {current.mayInvite && !presence.leader ? (
              <button type="button" className="mx-menu-item" onClick={() => setPop("invite")}><Icon.mail />Invite to {current.name}</button>
            ) : null}
            <hr />
            {account.event_operator && !preview && !presence.leader ? (
              <a className="mx-menu-item" href="/events"><Icon.info />Event delivery</a>
            ) : null}
            <button type="button" className="mx-menu-item" onClick={() => setPop("methods")}><Icon.key />Sign-in methods</button>
            <button type="button" className="mx-menu-item" onClick={() => void signOut()}><Icon.out />Sign out</button>
          </div>
        ) : null}
        {pop === "orgs" ? (
          <div className="mx-menu left" inert={preview || undefined}>
            <div className="mx-menu-group">Your organizations</div>
            {orgItems}
          </div>
        ) : null}
      </div>
      {pop === "me" || pop === "orgs" || showPeople || person ? <div className="mx-veil" onClick={() => setPop(null)} /> : null}
      {leadSheet && presence.leader ? <Dialog title={`Following ${presence.leader}`} onClose={() => setLeadSheet(false)}>
        {takeLead}
        <Button onClick={() => { setLeadSheet(false); setConfirmStop(true); }}>Stop following</Button>
      </Dialog> : null}
      {confirmStop && presence.leader ? <Dialog title="Stop following?" onClose={() => setConfirmStop(false)}>
        <Button onClick={() => { setConfirmStop(false); presence.command(null); }}>Stop following</Button>
        <Button onClick={() => setConfirmStop(false)}>Keep following</Button>
      </Dialog> : null}
      {target ? <Dialog title="Unsaved changes" onClose={() => setTarget(null)}><p>Save or discard your changes before following.</p>
        <Button disabled={busy} onClick={() => void prepare(target,"save")}>Save and follow</Button>
        <Button disabled={busy} onClick={() => void prepare(target,"discard")}>Discard and follow</Button>
        <Button disabled={busy} onClick={() => setTarget(null)}>Cancel</Button></Dialog> : null}
      {pop === "methods" && preview ? <Dialog title="Sign-in methods" onClose={() => {}}><p>{presence.leader} is viewing their sign-in methods.</p></Dialog> : null}
      {pop === "methods" && !preview ? <SignInMethods account={account} back={`/w/${current.code}`} notice={methods} onClose={() => setPop(null)} /> : null}
      {pop === "invite" && current.mayInvite && preview && <FormMirror doc={document} preview={presence.previews?.header} />}
      {pop === "invite" && current.mayInvite && (!presence.leader || preview) ? <InviteDialog preview={preview} headerPreview={preview ? presence.previews?.header : undefined} code={current.code} organization={current.name} admin={current.isAdmin} onClose={() => setPop(null)} /> : null}
    </>
  );
}


// Check only when a person opens a card. The core rechecks access and the contract on Follow.
function FollowOffer({ owner, installation, organization, busy, onFollow }: {
  installation?: string | null;
  owner: string | null;
  organization: string;
  busy: boolean;
  onFollow: () => void;
}) {
  const plugin = owner && owner !== "core" ? owner : null;
  const [status, setStatus] = useState<"checking" | "ready" | "unsupported" | "unavailable">(plugin ? "checking" : "ready");
  useEffect(() => {
    if (!plugin) return;
    const controller = new AbortController();
    async function check(name: string) {
      try {
        const reply = await fetch(`/p/${encodeURIComponent(name)}/api/${encodeURIComponent(organization)}/follow-contract`, {
          headers: installation ? {"x-maxitor-installation": installation} : undefined,
          cache: "no-store", signal: AbortSignal.any([controller.signal, AbortSignal.timeout(3000)]), redirect: "error",
        });
        let next: typeof status = "unavailable";
        if (reply.status === 404) next = "unsupported";
        if (reply.ok) {
          const contract = await reply.json();
          next = contract?.version === 1 && Object.keys(contract).length === 1 ? "ready" : "unsupported";
        }
        if (!controller.signal.aborted) setStatus(next);
      } catch {
        if (!controller.signal.aborted) setStatus("unavailable");
      }
    }
    void check(plugin);
    return () => controller.abort();
  }, [plugin, organization, installation]);

  if (status === "ready") return <button type="button" className="mx-menu-item" disabled={busy} onClick={onFollow}>Follow</button>;
  const message = status === "checking" ? "Checking whether you can follow…"
    : status === "unsupported" ? "This plugin version does not support following."
    : "Following is temporarily unavailable on this page.";
  return <div className="mx-menu-item" role="status">{message}</div>;
}
