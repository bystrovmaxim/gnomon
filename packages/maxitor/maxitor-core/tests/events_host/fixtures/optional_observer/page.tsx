"use client";

import { Card, PanelPage } from "@maxitor/panel";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

export default function Page() {
  const { org } = useParams<{ org: string }>();
  const [result, setResult] = useState<{ organization: string; count: number | null }>();

  useEffect(() => {
    const request = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const refresh = async () => {
      let count: number | null = null;
      try {
        const response = await fetch(`/p/optional_observer/api/${encodeURIComponent(org)}/result`, {
          signal: request.signal, cache: "no-store", redirect: "error", credentials: "same-origin",
        });
        if (response.ok) {
          const data = await response.json();
          if (Number.isSafeInteger(data?.count) && data.count >= 0) count = data.count;
        }
      } catch {
        if (request.signal.aborted) return;
      }
      if (!request.signal.aborted) {
        setResult({ organization: org, count });
        timer = setTimeout(refresh, 2000);
      }
    };
    void refresh();
    return () => {
      request.abort();
      clearTimeout(timer);
    };
  }, [org]);

  return (
    <PanelPage title="Optional observer">
      <Card head="Optional observer" style={{ maxWidth: "var(--mx-empty-width)" }}>
        <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: "var(--mx-space-4)", flexWrap: "wrap" }}>
          <span>Events processed</span>
          <output aria-live="polite" style={{ color: "var(--mx-ink)", fontSize: "var(--mx-text-xl)", fontWeight: "var(--mx-weight-bold)", fontVariantNumeric: "tabular-nums" }}>
            {result?.organization === org ? result.count ?? "Unavailable" : "Loading…"}
          </output>
        </div>
      </Card>
    </PanelPage>
  );
}
