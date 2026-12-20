"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@maxitor/panel";
import { Icon } from "@/components/marks";
import { eventStatus, operatorStatus, skipDelivery, type OperatorDelivery, type OrganizationDelivery,
  type EventEffect, type QueueStatus, type WriterStatus } from "@/lib/plugins-client";
import { sourceName } from "@/lib/eventAccess";
import { alarmLabel, deliveryScope, eventTime, queueIssue, receiverOffline, resolutionLabel, sameHead, skipLabel,
  skipTarget, skipWarning, statusLabel, stoppedLabel, waitingBehind } from "@/lib/eventStatus";
import "./plugin-review.css";

type Props = ({ code: string; subscriber: string; following: boolean; initial?: never } |
  { code?: never; subscriber?: never; following?: never; initial: OperatorDelivery }) & {
  effects?: EventEffect[]; titles?: ReadonlyMap<string, string>;
};

function Alarms({ alarms }: { alarms: string[] }) {
  if (!alarms.length) return null;
  return <div className="alert bad"><Icon.alert /><span>{alarms.map(alarmLabel).join(" · ")}</span></div>;
}

function Writer({ item }: { item: WriterStatus }) {
  return <section>
    <h4>{item.writer} · {item.process}</h4>
    <Alarms alarms={item.alarms} />
    <div>{item.pending_bytes} unconfirmed bytes {item.oldest_pending_at ? "· oldest " + item.oldest_pending_at : ""}</div>
    <div>{item.failures} failed writes · {item.limit_refusals} limit refusals · {item.refusals} final refusals</div>
    <div>Last report · <time>{item.reported_at}</time></div>
  </section>;
}

export function EventStatus({ code, subscriber, following = false, initial, effects = [], titles }: Props) {
  const [data, setData] = useState<OrganizationDelivery | OperatorDelivery | null>(initial ?? null);
  const [decision, setDecision] = useState<QueueStatus | null>(null);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(!initial);
  const sequence = useRef(0);
  const refresh = useCallback(async () => {
    const id = ++sequence.current;
    try {
      const reply = code !== undefined ? await eventStatus(code) : await operatorStatus();
      if (id !== sequence.current) return;
      const status = reply.ok ? reply.data : null;
      setData(status);
      setDecision(old => old && status?.available &&
        status.queues.some(q => sameHead(q, old) && q.can_skip && skipTarget(code, false, q)) ? old : null);
    } catch {
      if (id === sequence.current) { setData(null); setDecision(null); }
    } finally { if (id === sequence.current) setLoading(false); }
  }, [code]);
  useEffect(() => {
    if (!initial) void refresh();
    const timer = setInterval(() => void refresh(), 15000);
    return () => { clearInterval(timer); sequence.current++; };
  }, [refresh, initial]);
  useEffect(() => { if (following) setDecision(null); }, [following]);
  useEffect(() => {
    if (!decision) return;
    const cancel = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      if (!pending) setDecision(null);
    };
    window.addEventListener("keydown", cancel, true);
    return () => window.removeEventListener("keydown", cancel, true);
  }, [decision, pending]);

  async function confirm(item: QueueStatus) {
    const target = skipTarget(code, following, item);
    if (!target || !decision || !sameHead(item, decision) || pending) return;
    setPending(true);
    const unknown = "Could not confirm the outcome. Check the current queue.";
    try {
      const reply = await skipDelivery(target);
      setMessage(reply.ok && reply.data.stopped ? stoppedLabel :
        reply.status === 409 ? "The queue changed. Review the current event." : unknown);
    } catch { setMessage(unknown); }
    setDecision(null);
    await refresh();
    setPending(false);
  }

  const { queues, resolutions } = deliveryScope(data, subscriber, effects);
  const total = queues.reduce((sum, q) => sum + q.depth, 0);
  return <section className="plugin-access">
    <div className="plugin-fact"><strong>Event delivery</strong>
      <Button type="button" variant="link" onClick={() => void refresh()}>Refresh status</Button>
    </div>
    <div role="status">{message}</div>
    {loading ? <p>Checking delivery…</p> : !data?.available ?
      <div className="alert bad" role="alert"><Icon.alert />
        <span>{statusLabel(false, 0)}. Try again when the service recovers.</span>
      </div> : null}
    {data?.available ? <>
      {(!code || !queues.length) && <p>{statusLabel(true, total)}</p>}
      {!code && <p>Alert thresholds · {data.thresholds.depth} pending · {data.thresholds.age} s old · {data.thresholds.attempts} attempts</p>}
      {following && <div className="alert info"><Icon.info /><span>This tab is read-only.</span></div>}
      {queues.map(item => {
        const target = skipTarget(code, following, item);
        const writer = sourceName(item.writer, titles);
        const waiting = effects.filter(effect => waitingBehind(item, effect));
        return <section key={item.organization + ":" + item.subscriber}>
          <p>{!code && item.organization + " · "}{sourceName(item.subscriber, titles)} · {statusLabel(true, item.depth)}</p>
          <Alarms alarms={item.alarms} />
          {!!waiting.length && <div className="alert info"><Icon.info />
            <span>{waiting.map(effect => sourceName(effect.writer, titles)).join(", ")} deliveries are waiting behind an event from {writer}. Resolve that first event before continuing.</span>
          </div>}
          <dl className="plugin-fields">
            <dt>First event</dt><dd>{item.event} · <span title={item.writer}>{writer}</span></dd>
            <dt>Position</dt><dd>{item.position}</dd>
            <dt>Event ID</dt><dd><code>{item.event_id}</code></dd>
            <dt>Oldest pending</dt><dd>{item.age >= 60 ? Math.floor(item.age / 60) + " min " : ""}{item.age % 60} s</dd>
            <dt>Attempts</dt><dd>{item.attempts}</dd>
            <dt>Status</dt><dd>{queueIssue(item)}</dd>
            {!item.in_flight && item.attempts > 0 && <>
              <dt>Next retry</dt><dd><time dateTime={item.next_retry}>{eventTime(item.next_retry)}</time></dd>
            </>}
          </dl>
          {item.in_flight && <p>The last request may have completed. The queue waits for confirmation.</p>}
          {receiverOffline(item) && <p>Delivery resumes when the receiver is available.</p>}
          {target && decision && sameHead(item, decision) ? <div role="group" aria-label={skipLabel}>
            <p>{skipWarning}</p>
            <div className="ft">
              <Button type="button" variant="secondary" autoFocus disabled={pending} onClick={() => setDecision(null)}>Cancel</Button>
              <Button type="button" variant="danger" disabled={pending} onClick={() => void confirm(item)}>{skipLabel}</Button>
            </div>
          </div> : target ? <Button type="button" variant="secondary" disabled={pending}
            onClick={() => { setMessage(""); setDecision(item); }}>{skipLabel}</Button> : null}
        </section>;
      })}
      {resolutions.map(item => <section key={item.subscriber + ":" + item.writer}>
        <h5>Recent outcomes · {sourceName(item.writer, titles)}
          {item.subscriber !== subscriber && " → " + sourceName(item.subscriber, titles)}</h5>
        <dl className="plugin-fields" aria-label={resolutionLabel(item)}>
          <dt>Delivered</dt><dd>{item.delivered}</dd>
          <dt>Skipped</dt><dd>{item.skipped}</dd>
          <dt>Access revoked</dt><dd>{item.revoked}</dd>
          <dt>Access period ended</dt><dd>{item.ineligible}</dd>
        </dl>
        {(item.revoked > 0 || item.ineligible > 0) &&
          <p>These deliveries will not restart if access returns. Earlier attempts may have already saved changes.</p>}
      </section>)}
      {!code && "writers" in data ? <>
        {data.refusals.length ? <section>
          <h3>Recent final refusals</h3>
          <ul>{data.refusals.map(row => <li key={row.writer + ":" + row.event_id}>
            <time>{row.refused_at}</time> · {row.writer} · <code>{row.event_id}</code> · {alarmLabel(row.reason)}
          </li>)}</ul>
        </section> : null}
        <h3>Writer health</h3>
        <p>Alert at {data.thresholds.pending_bytes} bytes or after {data.thresholds.stale} s without a report.</p>
        {data.writers.length ? data.writers.map(item => <Writer key={item.writer + ":" + item.process} item={item} />) : <p>No writer reports yet</p>}
      </> : null}
    </> : null}
  </section>;
}
