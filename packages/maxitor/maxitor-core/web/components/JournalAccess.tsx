"use client";

import { useState } from "react";
import { Button } from "@maxitor/panel";
import { useTabReadOnly } from "@maxitor/panel/collaboration";
import { Icon } from "@/components/marks";
import { canApprove, coverageLabel, grantScope } from "@/lib/eventAccess";
import { grantJournal, revokeJournal, type Details, type EventSource } from "@/lib/plugins-client";

export function Coverage({ sources }: { sources: EventSource[] }) {
  return <ul className="bul">{sources.map(source => (
    <li key={source.writer}><b>{source.writer}</b> {source.version} · {coverageLabel(source.capture)}</li>
  ))}</ul>;
}

type Props = { details: Details; code: string; onChanged?: (message: string) => void; onClose: () => void };

export function EventAccess({ details, ...props }: Props) {
  const plan = details.event_access;
  if (!plan) return null;
  if (plan.journal) return <JournalAccess key={plan.review} details={details} {...props} />;
  if (!plan.subscriptions.length) return null;
  return <section style={{ overflowWrap: "anywhere" }}>
    <h4 className="dsec">Incoming events</h4>
    {plan.subscriptions.map((rule, index) => <div key={index}>
      <b>{rule.writer}</b> · {rule.receiver}
      <div>Events · {rule.events.join(", ")}</div>
      <div>Channels · {rule.channels.join(", ")} · Levels · {rule.levels.join(", ")}</div>
      <details><summary>{rule.matches.length ? `${rule.matches.length} current matches` : "No current matches"}</summary>
        <ul className="bul">{rule.matches.map(item => <li key={item}>{item}</li>)}</ul>
      </details>
      {rule.future ? <p>Future events matching these filters will also be delivered.</p> : null}
      {rule.sensitive ? <div className="alert info"><Icon.info />This subscription includes sensitive channels.</div> : null}
    </div>)}
  </section>;
}

function JournalAccess({ details, code, onChanged, onClose }: Props) {
  const [approved, setApproved] = useState("");
  const [withdrawing, setWithdrawing] = useState(false);
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);
  const following = useTabReadOnly();
  const plan = details.event_access!;
  const { generation, installation, review, version_id } = plan;
  const ready = details.fits_core && details.extension_requirements.every(x => x.status === "compatible")
    && details.dependencies.every(d => d.installed) && !!review && !details.withdrawn;
  const digest = details.sha256;
  const blocked = following || pending || failed;
  const consent = ready && canApprove(!!approved, approved, digest);

  async function submit() {
    if (!onChanged || blocked || !(generation ? withdrawing : consent)) return;
    setPending(true);
    try {
      const result = generation
        ? await revokeJournal({ code, installation, digest, generation })
        : await grantJournal({ code, installation, digest, review, version_id, confirmed: true });
      if (result.ok) {
        onChanged(generation ? "Journal access withdrawn." : "Journal access approved for this release.");
        return;
      }
    } catch { /* A lost reply requires a new review. */ }
    setPending(false);
    setApproved("");
    setFailed(true);
  }

  return <section style={{ overflowWrap: "anywhere" }}>
    <h4 className="dsec">Organization journal · {code}</h4>
    <p>{grantScope}</p>
    <div>Events extension · {details.extension_requirements.find(r => r.extension === "events")?.installed_version ?? "Unavailable"}</div>
    <div>Release {details.version} · SHA-256 <code>{digest}</code></div>
    <details open><summary>Current coverage</summary><Coverage sources={plan.sources} /></details>
    {failed ? <p role="alert">Could not confirm the change. Close and reopen this review to check current access.</p> : null}
    {generation ? <>
      <p>Access approved for this release.</p>
      {onChanged && !withdrawing ? <Button type="button" variant="danger" disabled={blocked} onClick={() => setWithdrawing(true)}>Withdraw journal access</Button> : null}
      {withdrawing ? <>
        <p>All administrators will lose access, including open history views. Pending journal deliveries will stop.</p>
        <div className="ft">
          <Button type="button" variant="secondary" disabled={pending} onClick={() => setWithdrawing(false)}>Cancel</Button>
          <Button type="button" variant="danger" disabled={blocked} onClick={() => void submit()}>Confirm withdrawal</Button>
        </div>
      </> : null}
    </> : onChanged ? <>
      <label><input type="checkbox" checked={!!approved} disabled={blocked || !ready}
        onChange={e => setApproved(e.target.checked ? digest : "")} /> I approve this release of Event Log for all captured events in {code}.</label>
      <div className="ft">
        <Button type="button" variant="secondary" disabled={pending} onClick={onClose}>Cancel</Button>
        <Button type="button" variant="primary" disabled={blocked || !consent} onClick={() => void submit()}>
          {details.state === "enabled" ? "Grant journal access" : details.state === "disabled" ? "Approve and enable" : "Approve and install"}
        </Button>
      </div>
    </> : <p>Separate administrator approval is required.</p>}
  </section>;
}
