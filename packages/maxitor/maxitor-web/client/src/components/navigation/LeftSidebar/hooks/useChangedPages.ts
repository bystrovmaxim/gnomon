import { createRegion, type DiagramInput } from "gnomon-graph-viewer";
import { drawingReads } from "gnomon-graph-viewer/source/shared/reads.ts";
import { viewerReader } from "@/api/diagramReader";
import { viewerWorkspace } from "@/api/viewerWorkspace";
// src/components/navigation/LeftSidebar/hooks/useChangedPages.ts
import { useEffect, useState } from "react";
import { loadErdDomainsBundle } from "gnomon-graph-viewer/source/lib/loadErdDomainsBundle.ts";
import { changedDomains, narrowToChanges } from "@/lib/sidebarDiff";
import { loadUseCaseDiff } from "gnomon-graph-viewer/source/lib/useCaseDiff.ts";
import type { SidebarPayload } from "gnomon-graph-viewer/source/model/sidebar.ts";

export type ComparedRevisions = { before: string; after: string; generation: number };

/**
 * The left panel as it shows: ``sidebar``, or when comparing what of it holds a change (spec 044). The pair is read only
 * when asked, and again whenever the panel is read for another pair; until it answers the whole panel stands.
 */
export function useChangedPages(sidebar: SidebarPayload | null, comparison?: ComparedRevisions): SidebarPayload | null {
  const { before, after, generation } = comparison ?? {};
  const [narrow, setNarrow] = useState<SidebarPayload | null>(null);
  useEffect(() => {
    setNarrow(null);
    if (!before || !after || generation === undefined || !sidebar) return undefined;
    let gone = false;
    const context = (scope: DiagramInput["scope"]) => {
      const input: DiagramInput = {
        version: 1, instance: "sidebar", region: "changes", source: "viewer", generation, scope,
        revisions: { mode: "diff", before, after },
      };
      return drawingReads(createRegion(input, viewerReader(input)), viewerWorkspace);
    };
    const all = { kind: "erd", qualifier: null } as const;
    const tables = context(all);
    const actions = context({ kind: "use_case_all" });
    void Promise.all([loadErdDomainsBundle(tables, all, false), loadUseCaseDiff(actions, null)])
      .then(([erd, useCases]) => {
        if (!gone) setNarrow(narrowToChanges(sidebar, changedDomains(erd, useCases)));
      })
      .catch(() => undefined);
    return () => {
      gone = true;
      tables.region.release();
      actions.region.release();
    };
  }, [sidebar, before, after, generation]);
  return comparison && narrow ? narrow : sidebar;
}
