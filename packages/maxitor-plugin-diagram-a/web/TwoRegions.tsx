"use client";

import { usePanelRouter, useTabReadOnly } from "@maxitor/panel";
import { destination } from "./links";
import { memo, useMemo } from "react";
import dynamic from "next/dynamic";
import { type PanelWorkspace } from "./vendor/gnomon-graph-viewer/src/panel/index";
import type { DiagramInput } from "./vendor/gnomon-graph-viewer/src";
import { diagramReader } from "./app/[org]/reader";

const DiagramPanel = dynamic(() => import("./vendor/gnomon-graph-viewer/src/panel/index").then(viewer => viewer.DiagramPanel), { ssr: false });

export const Drawing = memo(function Drawing({ input, workspace, active }: {
  input: DiagramInput; workspace: PanelWorkspace; active: boolean;
}) {
  const read = useMemo(() => diagramReader(input.source, workspace), [input.source, workspace]);
  const router = usePanelRouter();
  const readOnly = useTabReadOnly();
  function open(scope: DiagramInput["scope"]) {
    const path = destination(scope);
    if (!readOnly && path) router.push({ path, query: {} });
  }
  return <DiagramPanel input={input} read={read} workspace={workspace} active={active}
    onOpen={open} onOpenErd={() => open({ kind: "erd", qualifier: null })} />;
});

/** Only enabled by the isolation exercise. Both readers use the same page and data. */
export function TwoRegions({ main, second, region, activate }: {
  main: { input: DiagramInput; workspace: PanelWorkspace };
  second: { input: DiagramInput; workspace: PanelWorkspace };
  region: string; activate: (region: string) => void;
}) {
  return <div style={{ height: "100%", display: "grid", gridTemplateColumns: "1fr 1fr" }}>
    {[main, second].map(({ input, workspace }) => (
      <section key={input.region} aria-label={input.region} onFocusCapture={() => activate(input.region)}
        onPointerDownCapture={() => activate(input.region)}
        style={{ position: "relative", minWidth: 0, overflow: "hidden" }}>
        <Drawing active={region === input.region} input={input} workspace={workspace} />
      </section>
    ))}
  </div>;
}
