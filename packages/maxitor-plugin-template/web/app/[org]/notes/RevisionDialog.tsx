"use client";

import { Button, Dialog, Icon } from "@maxitor/panel";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { Alert } from "./marking";
import { inspectReferences, type ReferenceDetail } from "./notes";

/** Each visit verifies the reader again. Closing the dialog discards all titles. */
function LinkDetails({ locator, rollback, back }: { locator: string; rollback: boolean; back: () => void }) {
  const [links, setLinks] = useState<ReferenceDetail[] | null>(null);
  useEffect(() => {
    const request = new AbortController();
    void inspectReferences(locator, request.signal).then(visible => {
      if (!request.signal.aborted) setLinks(visible);
    });
    return () => request.abort();
  }, [locator]);

  return (
    <>
      {links === null ? <div role="status" className="nt-reference-muted">Reading…</div> : links.length ? (
        <>
          <ul className="nt-references" data-follow-private="">
            {links.map(({ title, plugin }, index) => (
              <li key={index}>
                <span className="nt-reference-symbol"><Icon name="note" /></span>
                <div><strong>{title}</strong><div className="nt-reference-muted">{plugin}</div></div>
              </li>
            ))}
          </ul>
          <div className="nt-reference-muted">Only links you have permission to view appear here.</div>
        </>
      ) : (
        <div className="nt-reference-notice" role="status">
          <Alert />
          <div><strong>This note is still in use</strong><div>Link details are unavailable. The note stays published.</div></div>
        </div>
      )}
      <div className="nt-reference-actions">
        <Button variant="primary" autoFocus onClick={back}>Back to {rollback ? "rollback" : "draft"}</Button>
      </div>
    </>
  );
}

function Refusal({ rollback, returning, inspect }: { rollback: boolean; returning: boolean; inspect: () => void }) {
  const notice = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = notice.current;
    (returning ? element?.querySelector("button") : element)?.focus();
  }, [returning]);

  return (
    <div tabIndex={-1} ref={notice} className="nt-reference-notice warn" role="status">
      <Alert />
      <div>
        <strong>This note is still in use.</strong>
        <div>{rollback
          ? "Rolling back would remove this note. The current revision and your draft are unchanged."
          : "The note must stay published. All changes are still in your draft."}</div>
        <Button variant="link" onClick={inspect}>View links</Button>
      </div>
    </div>
  );
}

/** The form remains in its page. Escape in the details returns to the exact refused action. */
export function RevisionDialog({ title, locator, rollback = false, onClose, children }: {
  title: string; locator: string | null; rollback?: boolean; onClose: () => void; children: ReactNode;
}) {
  const [inspection, setInspection] = useState<"initial" | "open" | "returned">("initial");
  const back = () => setInspection("returned");
  if (locator && inspection === "open") {
    return (
      <Dialog title="Where this note is used" onClose={back}>
        <LinkDetails key={locator} locator={locator} rollback={rollback} back={back} />
      </Dialog>
    );
  }
  return (
    <Dialog title={title} onClose={onClose}>
      {locator ? <Refusal rollback={rollback} returning={inspection === "returned"} inspect={() => setInspection("open")} /> : null}
      {children}
    </Dialog>
  );
}
