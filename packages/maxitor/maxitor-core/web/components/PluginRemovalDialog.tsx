"use client";

import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { Button } from "@maxitor/panel";
import { Icon } from "@/components/marks";
import { previewPluginRemoval, removePlugin, type Installed, type RemovalPreview } from "@/lib/plugins-client";
import { canConfirmRemoval, matchesRemoval, removalBlockers, removalFailure, removalScope } from "@/lib/plugin-removal";
import { AdminDialog } from "./administration/AdminDialog";
import { RemovalEffects } from "./PluginEffects";
import { EventStatus } from "./EventStatus";
import { Tile } from "./PluginTile";

type Props = {
  code: string; orgName: string; row: Installed; titles: ReadonlyMap<string, string>; readOnly: boolean;
  onClose: () => void; onAccepted: () => void; onInspect?: () => void; onRefresh?: () => void;
};
const failures = {
  access: ["Administration access lost", "Close this view and check your access to this organization."],
  changed: ["The review has changed", "Check the current installation and its dependencies before deciding again."],
  blocked: ["The review has changed", "Check the current dependencies before deciding again."],
  unknown: ["Check removal status", "The confirmation reply was lost. Check Installed before starting another review."],
  unavailable: ["Review unavailable", "Maxitor could not check this installation. Try again later."],
} as const;

function keepFocus(event: KeyboardEvent<HTMLElement>) {
  if (event.key !== "Tab") return;
  const items = event.currentTarget.querySelectorAll<HTMLElement>("button:enabled,input:enabled,a[href]");
  const first = items[0], last = items[items.length - 1];
  if (!first || (event.shiftKey && (event.target === first || event.target === event.currentTarget)) ||
      (!event.shiftKey && event.target === last)) {
    event.preventDefault();
    (event.shiftKey ? last : first)?.focus();
  }
}

/** Confirmation is local to this tab. The only shared dialog is the underlying plugin profile. */
export function PluginRemovalDialog({ code, orgName, row, titles, readOnly, onClose, onAccepted, onInspect, onRefresh }: Props) {
  const [attempt, setAttempt] = useState(0);
  const [plan, setPlan] = useState<RemovalPreview | null>(null);
  const [failure, setFailure] = useState<keyof typeof failures>();
  const [typed, setTyped] = useState("");
  const [mismatch, setMismatch] = useState(false);
  const [delivery, setDelivery] = useState(false);
  const [pending, setPending] = useState(false);
  const submitting = useRef(false);
  const generation = useRef(0);
  const { installation_id: installation, passport_id: passport } = row;

  useEffect(() => {
    const current = ++generation.current;
    if (readOnly) return;
    async function read() {
      const reply = await previewPluginRemoval(code, passport, installation);
      if (current !== generation.current) return;
      if (!reply.ok) {
        const reason = removalFailure(reply.refusal.error);
        setFailure(reason === "name" ? "changed" : reason);
      } else if (matchesRemoval(row, reply.data) && reply.data.removal.organization === orgName) {
        setPlan(reply.data);
      } else setFailure("changed");
    }
    void read().catch(() => { if (current === generation.current) setFailure("unavailable"); });
    return () => { generation.current++; };
  }, [code, passport, installation, row, orgName, readOnly, attempt]);

  function checkAgain() {
    setPlan(null);
    setTyped("");
    setFailure(undefined);
    setMismatch(false);
    setDelivery(false);
    setAttempt(value => value + 1);
  }

  const allowed = !!plan && matchesRemoval(row, plan) && canConfirmRemoval(plan, typed, readOnly, pending);
  async function submit() {
    if (!plan || !allowed || submitting.current) return;
    const current = generation.current;
    submitting.current = true;
    setPending(true);
    try {
      const reply = await removePlugin(code, passport, installation, typed, plan.review);
      if (reply.ok) { if (current === generation.current) onAccepted(); else onRefresh?.(); return; }
      if (current !== generation.current) return;
      const reason = removalFailure(reply.refusal.error);
      setTyped("");
      if (reason === "name") setMismatch(true);
      else if (reason === "blocked") checkAgain();
      else { setPlan(null); setFailure(reason); onRefresh?.(); }
    } catch {
      if (current === generation.current) { setPlan(null); setTyped(""); setFailure("unknown"); }
    } finally {
      submitting.current = false;
      setPending(false);
    }
  }

  if (readOnly) return null;
  const blockers = plan ? removalBlockers(plan) : [];
  const blocked = blockers.length > 0;
  const title = failure ? failures[failure][0] : !plan ? "Checking removal" :
    blocked ? "Cannot remove " + row.title : "Remove " + row.title + "?";
  const exact = typed === row.name;
  const invalid = mismatch || !row.name.startsWith(typed);
  const close = () => {
    if (submitting.current) return;
    if (failure === "access" || failure === "unknown") onRefresh?.();
    onClose();
  };
  return <AdminDialog title={title} onClose={close} followPrivate>
    <section className="dlg sheet plugin-removal" data-private="" data-follow-private="" tabIndex={-1}
      onKeyDown={keepFocus} aria-busy={pending} ref={focusSheet}>
      <div className="grab" />
      <div className="summary">
        <Tile title={row.title} id={passport} />
        <div><h2>{title}</h2><p className="meta">{orgName} · {row.title} {row.version}</p></div>
        <Button variant="icon" aria-label="Close dialog" disabled={pending} onClick={close}><Icon.x /></Button>
      </div>
      {failure ? <div className="alert warn" role="alert"><Icon.alert /><p>{failures[failure][1]}</p></div> :
        !plan ? <p role="status"><span className="spin" /> Checking dependencies, deliveries and links…</p> :
        <>
          {!blocked && <p className="scope">{removalScope(plan.removal)}</p>}
          <RemovalEffects plan={plan} passport={passport} titles={titles} blockers={blockers} />
          {blocked ? <>
            {onInspect && blockers.some(reason => reason.startsWith("reference_")) &&
              <Button variant="link" onClick={onInspect}>Inspect operations</Button>}
            {blockers.includes("pending_events") && (delivery ?
              <EventStatus code={code} subscriber={passport} effects={plan.event_effects} titles={titles} following={false} /> :
              <Button variant="link" onClick={() => setDelivery(true)}>Review delivery</Button>)}
            <p className="explain">Nothing has been removed. You’ll need to confirm again after this is resolved.</p>
          </> : <>
            {row.state === "disabled" && <p className="explain">The plugin is disabled. Its data is still stored.</p>}
            <div className="warning"><Icon.alert /><span>Once removal starts, it cannot be cancelled.</span></div>
            <label className="typed" htmlFor="confirm">Type <code>{row.name}</code> to confirm</label>
            <input id="confirm" data-private="" data-follow-private="" autoComplete="off" autoCorrect="off"
              spellCheck={false} autoCapitalize="off" aria-describedby="match" aria-invalid={invalid}
              value={typed} disabled={pending} onChange={event => { setTyped(event.target.value); setMismatch(false); }}
              onKeyDown={event => {
                if (event.key === "Enter" && !event.nativeEvent.isComposing) { event.preventDefault(); void submit(); }
              }} />
            <div id="match" aria-live="polite" className={exact ? "matched" : "mismatch"}>
              {exact ? <><Icon.check />Name matches</> : invalid ? "Enter the exact name shown above." : null}
            </div>
          </>}
        </>}
      <div className="ft">
        <Button disabled={pending} onClick={close}>{blocked || failure ? "Close" : "Cancel"}</Button>
        {(blocked || failure && !["access", "unknown"].includes(failure)) && <Button onClick={checkAgain}>Check again</Button>}
        {plan && !blocked && <Button variant="danger" disabled={!allowed} onClick={() => void submit()}>
          {pending ? "Confirming…" : "Remove permanently"}</Button>}
      </div>
    </section>
  </AdminDialog>;
}

function focusSheet(node: HTMLElement | null) {
  node?.focus({ preventScroll: true });
}
