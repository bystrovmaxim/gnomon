"use client";

import { PluginEffects } from "./PluginEffects";
import { useState } from "react";
import "./plugin-review.css";
import { Button } from "@maxitor/panel";
import { useTabReadOnly } from "@maxitor/panel/collaboration";
import { Icon } from "@/components/marks";
import { canApprove, coverageLabel, grantScope, groupSubscriptions, ruleStatus, sourceName } from "@/lib/eventAccess";
import { eventTime } from "@/lib/eventStatus";
import { grantJournal, revokeJournal, type Details, type EventSource, type EventSubscription } from "@/lib/plugins-client";

type Titles = ReadonlyMap<string, string>;

function Coverage({ sources, titles }: { sources: EventSource[]; titles?: Titles }) {
  return <ul className="plugin-sources">
    {sources.map(source => (
      <li key={source.writer}>
        <span className="plugin-source-name" title={source.writer}>
          <strong>{sourceName(source.writer, titles)}</strong>
          <span className="ver">{source.version}</span>
        </span>
        <span className={source.capture ? "plugin-sending" : "plugin-gap"}>
          {source.capture ? <Icon.check /> : <Icon.info />}{coverageLabel(source.capture)}
        </span>
      </li>
    ))}
  </ul>;
}

type Props = {
  details: Details;
  code: string;
  titles?: Titles;
  reviewingEffects?: boolean;
  onChanged?: (message: string) => void;
  onClose: () => void;
};

export function EventAccess({ details, reviewingEffects = false, ...props }: Props) {
  const plan = details.event_access;
  if (!plan) return null;
  const incoming = groupSubscriptions((plan.subscriptions ?? []).filter(rule => !reviewingEffects || !rule.optional));
  const subscribers = reviewingEffects ? [] : (plan.event_effects ?? []).filter(effect => effect.writer === details.passport_id);
  return <>
    {plan.journal && <JournalAccess key={plan.review} details={details} {...props} />}
    {!!incoming.size && <section className="plugin-access">
      <h4>Incoming events</h4>
      {[...incoming].map(([writer, rules]) =>
        <Rules key={writer} peer={writer} rules={rules} titles={props.titles} />)}
    </section>}
    {!!subscribers.length && <section className="plugin-access">
      <h4>Event subscribers</h4>
      {subscribers.map(effect =>
        <Rules key={effect.subscriber} peer={effect.subscriber} rules={effect.before} titles={props.titles} />)}
    </section>}
  </>;
}

function Rules({ peer, rules, titles }: { peer: string; rules: EventSubscription[]; titles?: Titles }) {
  if (!rules.length) return null;
  return <section>
    <h5>{sourceName(peer, titles)} · {rules[0].optional ? "Optional" : "Required"}</h5>
    <code>{peer}</code>
    {rules.map(rule => {
      const active = rule.status === "active";
      return <div className="plugin-rule" key={rule.ordinal}>
        <div className="plugin-fact">
          <strong>{rule.events.includes("any") ? "Any event" : rule.events.join(", ")}</strong>
          <span className={active ? "plugin-sending" : "plugin-gap"}>
            {active ? <Icon.check /> : <Icon.info />}{active ? "Active" : "Inactive"}
          </span>
        </div>
        {!active && <p>{ruleStatus(rule)}</p>}
        <dl className="plugin-fields">
          <dt>Channels</dt><dd>{rule.channels.join(", ")}</dd>
          <dt>Levels</dt><dd>{rule.levels.join(", ")}</dd>
          <dt>Receiver</dt><dd><code>{rule.receiver}</code></dd>
          <dt>Matches</dt><dd>{rule.matches.length ? rule.matches.map(match => {
            const start = rule.starts[match];
            const [name, channel, level] = match.split("/");
            return <div key={match}>{name} · {channel} / {level}
              {start && <div><time dateTime={start}>Since {eventTime(start)}</time></div>}
            </div>;
          }) : "No current matches"}</dd>
        </dl>
        {rule.future && <p>Includes future events matching these filters.</p>}
        {rule.sensitive && <div className="alert info"><Icon.info />
          <span>This subscription includes sensitive channels{rule.events.includes("any") ? " and all public fields" : ""}.</span>
        </div>}
      </div>;
    })}
  </section>;
}

function JournalAccess({ details, code, titles, onChanged, onClose }: Props) {
  const [approved, setApproved] = useState("");
  const [withdrawing, setWithdrawing] = useState(false);
  const [renewing, setRenewing] = useState(false);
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
    if (!onChanged || blocked || !(withdrawing ? generation : consent)) return;
    setPending(true);
    try {
      const result = generation && withdrawing
        ? await revokeJournal({ code, installation, digest, generation })
        : await grantJournal({ code, installation, digest, review, version_id, confirmed: true });
      if (result.ok) {
        onChanged(withdrawing ? "Journal access withdrawn." : "Journal access approved for this release.");
        return;
      }
    } catch { /* A lost reply requires a new review. */ }
    setPending(false);
    setApproved("");
    setFailed(true);
  }

  return <section className="plugin-access">
    <h4>Journal access</h4>
    <p>{grantScope}</p>
    <p>Only administrators of <strong>{code}</strong> can read the journal. Earlier events are not imported.</p>
    <h4>Event sources</h4>
    <Coverage sources={plan.sources} titles={titles} />
    {failed ? <p className="alert bad" role="alert">Could not confirm the change. Reopen the plugin to check its access.</p> : null}
    {!withdrawing && (!generation || renewing) && <PluginEffects effects={plan.effects} titles={titles} queued={!details.state || details.state === "failed"} />}
    {generation && !renewing ? <>
      <p>Access approved for this release.</p>
      {onChanged && !withdrawing && <Button type="button" variant="secondary" disabled={blocked} onClick={() => setRenewing(true)}>Renew access</Button>}
      {onChanged && !withdrawing ? <Button type="button" variant="danger" disabled={blocked} onClick={() => setWithdrawing(true)}>Withdraw journal access</Button> : null}
      {withdrawing ? <>
        <PluginEffects effects={plan.withdrawal} titles={titles} />
        <p>All administrators will lose access, including open history views. Pending journal deliveries will stop.</p>
        <div className="ft">
          <Button type="button" variant="secondary" disabled={pending} onClick={() => setWithdrawing(false)}>Cancel</Button>
          <Button type="button" variant="danger" disabled={blocked} onClick={() => void submit()}>Confirm withdrawal</Button>
        </div>
      </> : null}
    </> : onChanged ? <>
      <label className="plugin-consent"><input type="checkbox" checked={!!approved} disabled={blocked || !ready}
        onChange={e => setApproved(e.target.checked ? digest : "")} />
        <span>Allow <strong>{details.title} {details.version}</strong> to receive all events in <strong>{code}</strong>.</span>
      </label>
      <div className="ft">
        <Button type="button" variant="secondary" disabled={pending} onClick={onClose}>Cancel</Button>
        <Button type="button" variant="primary" disabled={blocked || !consent} onClick={() => void submit()}>
          {renewing ? "Approve renewal" : details.state === "enabled" ? "Grant journal access" : details.state === "disabled" ? "Approve and enable" : "Approve and install"}
        </Button>
      </div>
    </> : <p>An administrator must approve access during installation.</p>}
  </section>;
}
