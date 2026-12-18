"use client";

import { Button, Card, EmptyState, useMoment, usePageUnavailable, usePanelPath, useWatermark } from "@maxitor/panel";
import { useCallback, useEffect, useState } from "react";

type Read = { status: "loading" | "unavailable" | "retry" } | { status: "ready"; title: string };

export function ItemTitle({ organization, initialKey }: { organization: string; initialKey: string }) {
  const path = usePanelPath();
  const item = path.match(/^\/items\/([^/]+)$/)?.[1] ?? initialKey;
  const { at } = useMoment();
  const query = new URLSearchParams({ item_id: item });
  if (at) query.set("at", at);
  const url = `/p/dashboard/api/${encodeURIComponent(organization)}/item?${query}`;
  return <Title key={url} item={item} url={url} live={!at} />;
}

function Title({ item, url, live }: { item: string; url: string; live: boolean }) {
  const unavailable = usePageUnavailable();
  const [read, setRead] = useState<Read>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((previous) => previous + 1), []);
  useWatermark(useCallback(() => { if (live) retry(); }, [live, retry]));

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      try {
        const response = await fetch(url, { signal, cache: "no-store", redirect: "error", credentials: "same-origin" });
        if (signal.aborted) return;
        if ([401, 403, 404].includes(response.status)) {
          setRead({ status: "unavailable" });
          unavailable({ item_id: item });
          return;
        }
        if (!response.ok) throw new Error();
        const result = await response.json();
        if (result.key !== item || typeof result.title !== "string") throw new Error();
        if (!signal.aborted) setRead({ status: "ready", title: result.title });
      } catch {
        if (!signal.aborted) setRead({ status: "retry" });
      }
    }
    void load();
    return () => controller.abort();
  }, [attempt, item, unavailable, url]);

  if (read.status === "ready") return <Card head="Dashboard"><h1>{read.title}</h1></Card>;
  if (read.status === "unavailable") return <EmptyState title="Item unavailable" />;
  if (read.status === "retry") return (
    <EmptyState title="Page temporarily unavailable">
      <Button onClick={() => { setRead({ status: "loading" }); retry(); }}>Retry</Button>
    </EmptyState>
  );
  return <EmptyState title="Loading item…" />;
}
