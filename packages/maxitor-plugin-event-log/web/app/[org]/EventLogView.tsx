"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button, DataTable, EmptyState, PanelPage, useMoment, useWatermark, type Column } from "@maxitor/panel";

import { JOURNAL_HISTORY } from "./history";
import { describe, queryAt, readScope, viewState, type Entries, type Entry } from "./journal";

const rowKey = (row: Entry) => row.id;

export function EventLogView({ organization }: { organization: string }) {
  const { at, milestone } = useMoment();
  return <EventList key={at ?? "live"} organization={organization} at={at} selected={milestone} />;
}

function EventList({ organization, at, selected }: { organization: string; at: string | null; selected: string | null }) {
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

  const columns = useMemo<Column<Entry>[]>(() => [
    { title: "Written · UTC", width: 1.1, value: row => (
      <time dateTime={row.written_at} title={`Written ${row.written_at} · Saved ${row.saved_at}`}>
        {row.written_at.slice(0, 19).replace("T", " ")}
      </time>
    ) },
    { title: "Source", width: 1.25, value: row => <span title={row.writer}>{row.writer}</span> },
    { title: "Event", width: 1.25, value: row => row.id === selected
      ? <strong aria-current="true">{row.event}</strong> : row.event },
    { title: "Detail", width: 1.4, value: row => <span title={describe(row)}>{describe(row)}</span> },
  ], [selected]);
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
        Event capture is unavailable for {page.gaps.join(", ")}.
      </div>}
      {state === "empty" && <EmptyState title={at ? "No events at this moment" : "Waiting for the first organization event"} />}
      {state === "ready" && page && <DataTable name="Organization events" columns={columns} rows={page.entries}
        rowKey={rowKey} anchor={rowKey} />}
    </PanelPage>
  );
}
