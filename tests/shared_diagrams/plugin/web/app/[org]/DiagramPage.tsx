"use client";

import { useEffect, useId, useMemo, useState } from "react";
import { PanelPage, useMoment, usePanelPath, usePanelQuery, type PageHistory } from "@maxitor/panel";
import { release, type DiagramInput } from "../../vendor/gnomon-graph-viewer/src";
import { createPanelWorkspace, useDiagramControls, revisionsFor, useDiagramPage } from "../../vendor/gnomon-graph-viewer/src/panel/index";
import { Drawing, TwoRegions } from "../../TwoRegions";
import { scopeAt } from "../../links";
import { api } from "./reader";

// Bookmarks from the first release still open the corresponding view.
const bookmarks = new Map([
  ["status", "/organization-domain/invitation-core-entity"],
  ["roles", "/organization-domain/use-cases"],
  ["events", "/organization-domain/events"],
  ["domain", "/organization-domain/erd"],
  ["map", "/applications/map"],
]);

// Report the native shell on the first commit, before loading any browser drawing.
export function DiagramPage({ organization }: { organization: string }) {
  const page = useDiagramContent(organization, "/");
  return <PanelPage {...page} />;
}

export function useDiagramContent(organization: string, initialPath: string) {
  const instance = useId();
  const { at, against, side } = useMoment();
  const revisions = useMemo(() => revisionsFor({ at, against, side, milestone: null }), [at, against, side]);
  const query = usePanelQuery();
  const two = query.regions === "two";
  const [focused, activate] = useState("main");
  const region = two ? focused : "main";
  const bookmark = bookmarks.has(query.diagram) ? query.diagram : "status";
  const current = usePanelPath();
  const path = scopeAt(current) ? current : initialPath;
  const target = scopeAt(path);
  const scope = target ?? scopeAt(bookmarks.get(bookmark)!)!;
  const prefix = target ? path.slice(1).replaceAll("/", "-") : bookmark;
  const main = useMemo(() => ({
    input: { version: 1, instance, region: "main", source: organization, scope, revisions, generation: 0 } satisfies DiagramInput,
    workspace: createPanelWorkspace(prefix),
  }), [scope, prefix, instance, organization, revisions]);
  const second = useMemo(() => ({
    input: { ...main.input, region: "second" },
    workspace: createPanelWorkspace(prefix + "-second"),
  }), [main, prefix]);
  const { workspace } = region === "second" ? second : main;
  const controls = useDiagramControls(workspace, scope, revisions);
  const stepper = useDiagramPage(workspace, revisions);
  const [pair, setPair] = useState<boolean | null>(null);
  useEffect(() => {
    const request = new AbortController();
    const range = new URLSearchParams({ from_at: "2000-01-01T00:00:00.000000Z", to_at: "2100-01-01T00:00:00.000000Z" });
    void fetch(api(organization) + "/history/list_diagram_milestones?" + range, {
      signal: request.signal, cache: "no-store", credentials: "same-origin", redirect: "error",
    }).then(async response => {
      const allowed = response.ok && (await response.json()).milestones.length === 2;
      if (!request.signal.aborted) setPair(allowed);
    }).catch(() => { if (!request.signal.aborted) setPair(false); });
    return () => request.abort();
  }, [organization]);
  const history = useMemo<PageHistory>(() => ({
    milestones: "list_diagram_milestones",
    compare: pair ? ["diff", "side_by_side"] : [],
    kinds: { snapshot: { tone: "blue", look: "filled", lead: "solid", term: "Revision", def: "One captured graph revision." } },
  }), [pair]);
  const children = (
    <div data-renderer={release.version} data-sha256={release.sha256} style={{ position: "relative", height: "100dvh" }}>
      {two ? <TwoRegions main={main} second={second} region={region} activate={activate} />
        : <Drawing key={prefix} {...main} active />}
    </div>
  );
  return { ...controls, children, readCard: workspace.anchors.readCard,
    title: "Diagrams __TITLE__", history: pair === null ? null : history, stepper };
}
