"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Button, EmptyState, PanelPage, useMoment, useWatermark } from "@maxitor/panel";

import { JOURNAL_HISTORY } from "./history";
import { queryAt, readScope, sourceLabel, viewState, type Entries } from "./journal";
import { EventFeed } from "./EventFeed";

export function EventLogView({ organization }: { organization: string }) {
  const { at } = useMoment();
  return <EventList key={at ?? "live"} organization={organization} at={at} />;
}

function EventList({ organization, at }: { organization: string; at: string | null }) {
  const [watermark, setWatermark] = useState<string | null>(null);
  const [page, setPage] = useState<Entries | null>(null);
  const [status, setStatus] = useState<number | null>(null);
  const [busy, setBusy] = useState(true);
  const [scope] = useState(readScope);
  const pending = useRef<AbortController | null>(null);
  useWatermark(setWatermark);
  const moment = queryAt(at, watermark);

  const load = useCallback(async (cursor: string | null = null) => {
    pending.current?.abort();
    const request = new AbortController();
    pending.current = request;
    const token = scope.start();
    setBusy(true);
    setStatus(null);
    const params = new URLSearchParams();
    if (moment) params.set("at", moment);
    if (cursor) params.set("cursor", cursor);
    try {
      const response = await fetch(`/p/event_log/api/${encodeURIComponent(organization)}/entries?${params}`, {
        signal: request.signal, cache: "no-store", credentials: "same-origin", redirect: "error",
      });
      if (!scope.current(token)) return;
      if (!response.ok) {
        scope.clear();
        setPage(null);
        setBusy(false);
        setStatus(response.status);
        return;
      }
      const data: Entries = await response.json();
      if (!scope.current(token)) return;
      setPage((current) => cursor && current
        ? { ...data, entries: [...current.entries, ...data.entries] }
        : data);
    } catch {
      if (scope.current(token)) {
        setPage(null);
        setStatus(500);
      }
    } finally {
      if (scope.current(token)) setBusy(false);
    }
  }, [organization, moment, scope]);

  useEffect(() => {
    void load();
    return () => {
      scope.clear();
      pending.current?.abort();
    };
  }, [load, scope]);

  const state = viewState(page?.entries ?? null, status);
  const more = page?.cursor;
  const actions = more && !busy ? [{ title: "Load older events", onClick: () => void load(more) }] : [];

  return (
    <PanelPage title="Event Log" history={JOURNAL_HISTORY} actions={actions}>
      {state === "loading" && <EmptyState title="Loading events…" />}
      {state === "denied" && <EmptyState title="Event Log access is unavailable">
        You need administrator access and current approval for this organization.
        <Button onClick={() => void load()}>Check access</Button>
      </EmptyState>}
      {state === "retry" && <EmptyState title="Events could not be loaded">
        <Button onClick={() => void load()}>Retry</Button>
      </EmptyState>}
      {page && page.gaps.length > 0 && <div role="status">
        Event capture is unavailable for {page.gaps.map(sourceLabel).join(", ")}.
      </div>}
      {state === "empty" && <EmptyState title={at ? "No events at this moment" : "Waiting for the first organization event"} />}
      {state === "ready" && page && <EventFeed entries={page.entries} more={!!more} />}
    </PanelPage>
  );
}
