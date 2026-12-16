"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@maxitor/panel";
import { Icon } from "@/components/marks";
import { Coverage } from "./JournalAccess";
import { eventStatus, operatorStatus, skipDelivery, type OperatorDelivery, type OrganizationDelivery,
  type QueueStatus, type WriterStatus } from "@/lib/plugins-client";
import { alarmLabel, queueIssue, sameHead, skipLabel, skipTarget, skipWarning, statusLabel, stoppedLabel } from "@/lib/eventStatus";

type Props = { code: string; following: boolean; initial?: never } |
  { code?: never; following?: never; initial: OperatorDelivery };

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

export function EventStatus({ code, following = false, initial }: Props) {
  const [data, setData] = useState<OrganizationDelivery | OperatorDelivery | null>(initial ?? null);
  const [loading, setLoading] = useState(!initial);
  const [decision, setDecision] = useState<QueueStatus | null>(null);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState("");
  const sequence = useRef(0);
  const refresh = useCallback(async () => {
    const id = ++sequence.current;
    try {
      const reply = code !== undefined ? await eventStatus(code) : await operatorStatus();
      if (id !== sequence.current) return;
      const status = reply.ok ? reply.data : null;
      setData(status);
      setDecision(old => old && status?.available && status.queues.some(q => sameHead(q, old) && q.attempts) ? old : null);
    } catch {
      if (id === sequence.current) { setData(null); setDecision(null); }
    } finally {
      if (id === sequence.current) setLoading(false);
    }
  }, [code]);
  useEffect(() => {
    if (!initial) void refresh();
    const timer = setInterval(() => void refresh(), 15000);
    return () => { clearInterval(timer); sequence.current++; };
  }, [refresh, initial]);
  useEffect(() => { if (following) setDecision(null); }, [following]);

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

  const queues = data?.queues ?? [];
  const total = queues.reduce((sum, q) => sum + q.depth, 0);
  const alarm = queues.some(q => q.alarms.length || q.attempts);
  return <details open={code === undefined || alarm || !!message} className="event-delivery" style={{ overflowWrap: "anywhere" }}>
    <summary>Event delivery · {loading ? "Checking…" : statusLabel(!!data?.available, total)}{alarm ? " · Needs attention" : ""}</summary>
    <Button type="button" variant="link" onClick={() => void refresh()}>Refresh status</Button>
    <div role="status">{message}</div>
    {data?.available && "sources" in data && code ? <>
      <p>Organization journal · {data.journal ? "Access granted" : "No active grant"}</p>
      <details><summary>Source coverage</summary><Coverage sources={data.sources} /></details>
    </> : null}
    {data?.available ? <>
      <p>Alert thresholds · {data.thresholds.depth} pending · {data.thresholds.age} s old · {data.thresholds.attempts} attempts</p>
      {queues.map(item => {
        const target = skipTarget(code, following, item);
        return <section key={item.organization + ":" + item.subscriber}>
          <h4>{code ?? item.organization} · {item.subscriber}</h4>
          <Alarms alarms={item.alarms} />
          <div>{item.depth} pending · oldest {item.age} s · {queueIssue(item)} · {item.attempts} attempts</div>
          <div>Position {item.position} · {item.event} · <code>{item.event_id}</code></div>
          {item.attempts > 0 ? <div>Next retry · <time>{item.next_retry}</time></div> : null}
          {target && decision && sameHead(item, decision) ? <div role="group" aria-label={skipLabel}>
            <p>{skipWarning}</p>
            <Button type="button" variant="secondary" disabled={pending} onClick={() => setDecision(null)}>Cancel</Button>
            <Button type="button" variant="danger" disabled={pending} onClick={() => void confirm(item)}>{skipLabel}</Button>
          </div> : target ? <Button type="button" variant="secondary" disabled={pending}
            onClick={() => { setMessage(""); setDecision(item); }}>{skipLabel}</Button> : null}
        </section>;
      })}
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
  </details>;
}
