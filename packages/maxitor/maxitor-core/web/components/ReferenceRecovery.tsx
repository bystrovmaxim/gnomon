"use client";

import { Button } from "@maxitor/panel";
import { useTabReadOnly } from "@maxitor/panel/collaboration";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { inspectReferences, repairReference, retryReference } from "@/lib/plugins-client";
import {
  beginReview, cancellationResult, confirmation, type Decision, type Receipt,
  type RecoveryFailure, type ReferenceOperation, type ReferenceReport, type Review,
} from "@/lib/referenceRecovery";
import { Icon } from "./marks";
import { AdminDialog } from "./administration/AdminDialog";
import "./plugin-review.css";

type Screen =
  | { stage: "loading" }
  | { stage: "pending"; report: ReferenceReport }
  | { stage: "complete"; operation: ReferenceOperation; receipt: Receipt }
  | RecoveryFailure | Review | Decision;

type Props = {
  code: string; orgName: string; owner: string; installation: string;
  titles: ReadonlyMap<string, string>; onClose: () => void;
};

function Notice({ title, children, tone = "info" }: {
  title: string; children?: ReactNode; tone?: "info" | "warn" | "ok";
}) {
  return <div className={`alert ${tone}`} role={tone === "warn" ? "alert" : "status"}>
    {tone === "warn" ? <Icon.alert /> : tone === "ok" ? <Icon.check /> : <Icon.info />}
    <div><strong>{title}</strong>{children && <div>{children}</div>}</div>
  </div>;
}

function Recorded({ value }: { value: string }) {
  const date = new Date(value);
  return <time dateTime={value}>{Number.isFinite(date.getTime())
    ? date.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" }) + " UTC"
    : "Unavailable"}</time>;
}

function Evidence({ item, source, owner, released = false }: {
  item: ReferenceOperation; source: string; owner: string; released?: boolean;
}) {
  const cancelled = item.decision === "cancelled";
  return <dl className="plugin-fields reference-evidence">
    <dt>Source</dt><dd>{source}</dd>
    <dt>Target</dt><dd>{owner}</dd>
    <dt>Operation</dt><dd><code>{item.operation_id}</code></dd>
    <dt>Attachment</dt><dd><code>{item.generation}</code></dd>
    <dt>Protection</dt><dd>{released ? "Released" : item.decision === "live" ? "Confirmed" : "Reserved"}</dd>
    <dt>Last result</dt><dd>{cancelled ? `Save cancelled by ${source}` : item.decision === "live" ? "Active link" :
      item.decision === "missing" ? "No final record" : "No confirmation received"}</dd>
    <dt>Last attempt</dt><dd><Recorded value={item.attempted_at} /></dd>
  </dl>;
}

function heading(screen: Screen) {
  switch (screen.stage) {
    case "denied": return "Inspection unavailable";
    case "verify": return "Verify cancellation";
    case "retry": return "Retry this operation?";
    case "repair": return "Release this reservation?";
    case "complete": return screen.receipt.outcome === "repaired" ? "Reservation released" : "Retry scheduled";
    case "missing": case "live": case "stale": return "Repair refused";
    case "pending": return screen.report.operations.length === 1 ? "Pending operation" : "Pending operations";
    default: return "Pending operations";
  }
}

/** The owner is fixed by the selected details panel. Operator evidence never enters a shared dialog payload. */
export function ReferenceRecovery({ code, orgName, owner, installation, titles, onClose }: Props) {
  const locked = useTabReadOnly();
  const sequence = useRef(0);
  const [screen, setScreen] = useState<Screen>({ stage: "loading" });
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const read = useCallback(async (review?: Review) => {
    if (locked || submitting.current) return;
    const id = ++sequence.current;
    setReason("");
    setScreen({ stage: "loading" });
    try {
      const reply = await inspectReferences(code, installation, review && {
        operation_id: review.operation.operation_id, generation: review.operation.generation,
      });
      if (sequence.current !== id) return;
      if (!reply.ok) setScreen(reply.failure);
      else if (review) setScreen(cancellationResult(review, reply.data));
      else setScreen({ stage: "pending", report: reply.data });
    } catch {
      if (sequence.current === id) setScreen({ stage: "offline" });
    }
  }, [code, installation, locked]);

  useEffect(() => {
    void read();
    return () => { sequence.current++; };
  }, [read]);

  const title = heading(screen);
  const command = confirmation(screen.stage === "retry" || screen.stage === "repair" ? screen : null, reason);
  async function submit() {
    if (!command || locked || submitting.current || (screen.stage !== "repair" && screen.stage !== "retry")) return;
    const id = ++sequence.current;
    submitting.current = true;
    setBusy(true);
    try {
      const reply = command.action === "repair"
        ? await repairReference(code, installation, command.target, command.reason)
        : await retryReference(code, installation, command.target);
      if (id !== sequence.current) return;
      if (!reply.ok) setScreen(reply.failure);
      else if (reply.data.outcome !== (command.action === "repair" ? "repaired" : "scheduled")) setScreen({ stage: "stale" });
      else setScreen({ stage: "complete", operation: screen.operation, receipt: reply.data });
    } catch {
      if (id === sequence.current) setScreen({ stage: "offline" });
    } finally {
      submitting.current = false;
      if (id === sequence.current) setBusy(false);
    }
  }

  const refresh = () => void read();
  const review = screen.stage === "retry" || screen.stage === "verify" || screen.stage === "repair";
  const close = () => { if (!submitting.current) { if (review) refresh(); else onClose(); } };
  const source = (item: ReferenceOperation) => titles.get(item.consumer) ?? item.consumer;
  const refreshButton = <Button variant="primary" onClick={refresh}>Inspect again</Button>;
  const complete = screen.stage === "complete" ? screen.receipt : null;
  const focusHeading = useCallback((element: HTMLHeadingElement | null) => element?.focus(), []);

  return <AdminDialog title={title} onClose={close}>
    <div className="dlg sheet plugin-access reference-recovery" data-follow-private="" aria-busy={busy} inert={locked || undefined}>
      <h3 key={screen.stage} tabIndex={-1} ref={focusHeading}>{title}</h3>
      <p className="reference-caption">{orgName} · {owner} · Link recovery</p>
      {screen.stage === "loading" && <>
        <Notice title="Checking current status…" />
        <div className="ft"><Button onClick={refresh}>Refresh</Button></div>
      </>}
      {screen.stage === "denied" && <>
        <Notice title="Permission required" tone="warn">Ask an authorized operator for help with this installation.</Notice>
        <div className="ft"><Button onClick={close}>Close</Button></div>
      </>}
      {screen.stage === "offline" && <>
        <Notice title="Can’t reach the plugin" tone="warn">The outcome is unknown. Existing protections stay in place.</Notice>
        <div className="ft"><Button onClick={close}>Close</Button><Button variant="primary" onClick={refresh}>Check again</Button></div>
      </>}
      {screen.stage === "stale" && <>
        <Notice title="Review expired" tone="warn">The operation changed after review. Inspect the current decision before trying again.</Notice>
        <div className="ft">{refreshButton}</div>
      </>}
      {screen.stage === "pending" && <>
        {!screen.report.operations.length ? <>
          <Notice tone="ok" title="No pending operations" />
          <div className="ft"><Button onClick={close}>Done</Button></div>
        </> : <>
          <Notice title="Confirmation pending" tone="warn">The reservation still protects its target. Wait for automatic retries to finish before retrying manually.</Notice>
          {screen.report.operations.map(item => {
            const verify = beginReview(screen.report, item, "verify");
            const retry = beginReview(screen.report, item, "retry");
            return <section key={item.operation_id + item.generation} aria-label={`Operation ${item.operation_id}`}>
              <Evidence item={item} source={source(item)} owner={owner} />
              {verify || retry ? <div className="ft">
                {verify && <Button onClick={() => setScreen(verify)}>Verify cancellation</Button>}
                {retry && <Button variant="primary" onClick={() => setScreen(retry)}>Retry</Button>}
              </div> : <>
                <Notice title="Inspection only">You need additional permission to retry or repair.</Notice>
                <div className="ft"><Button onClick={close}>Close</Button></div>
              </>}
            </section>;
          })}
        </>}
      </>}
      {(screen.stage === "missing" || screen.stage === "live") && <>
        <Notice title="No protection was removed" tone="warn">{screen.stage === "live"
          ? `${source(screen.operation)} confirmed that the link is active. Its protection stays in place.`
          : `${source(screen.operation)} has no final record of this save. The reservation stays in place.`}</Notice>
        <Evidence item={screen.operation} source={source(screen.operation)} owner={owner} />
        <div className="ft">{refreshButton}</div>
      </>}
      {review && <>
        {screen.stage === "verify" ? <p>Ask {source(screen.operation)} to verify that this exact save was cancelled and can no longer finish.</p>
          : screen.stage === "retry" ? <Notice title="Check the existing operation again">The original edit will never be repeated.</Notice>
          : <Notice title={`${source(screen.operation)} verified the cancellation`} tone="ok">
            This save can no longer complete. {owner} will check the decision again before releasing.
          </Notice>}
        <Evidence item={screen.operation} source={source(screen.operation)} owner={owner} />
        {screen.stage === "repair" && <label>Reason for repair
          <textarea rows={2} maxLength={256} required value={reason} disabled={busy} onChange={event => setReason(event.currentTarget.value)} />
        </label>}
        <div className="ft">
          <Button disabled={busy} onClick={close}>Cancel</Button>
          {screen.stage === "verify" ? <Button variant="primary" onClick={() => void read(screen)}>Verify</Button>
            : <Button variant="primary" disabled={!command || busy || locked} onClick={() => void submit()}>
              {screen.stage === "repair" ? "Release reservation" : "Schedule retry"}
            </Button>}
        </div>
      </>}
      {screen.stage === "complete" && complete && <>
        {complete.outcome === "repaired"
          ? <Notice title="Cancellation verified" tone="ok">Only the abandoned reservation was released.</Notice>
          : <Notice title={`${source(screen.operation)} will retry the confirmation`}>The original edit will never be repeated.</Notice>}
        {complete.audit && <>
          <h4>Audit record</h4>
          <dl className="plugin-fields">
            <dt>Operator</dt><dd>{complete.audit.operator}</dd>
            <dt>Decision</dt><dd>Released</dd>
            <dt>Reason</dt><dd>{complete.audit.reason}</dd>
            <dt>Recorded</dt><dd><Recorded value={complete.audit.recorded_at} /></dd>
          </dl>
        </>}
        <Evidence item={screen.operation} source={source(screen.operation)} owner={owner} released={complete.outcome === "repaired"} />
        <div className="ft"><Button variant="primary" onClick={complete.outcome === "repaired" ? refresh : close}>Done</Button></div>
      </>}
    </div>
  </AdminDialog>;
}
