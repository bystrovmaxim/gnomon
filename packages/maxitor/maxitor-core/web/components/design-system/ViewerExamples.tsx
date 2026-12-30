"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import useMediaQuery from "@mui/material/useMediaQuery";
import { useTheme } from "@mui/material/styles";
import type { DiagramSelection } from "gnomon-graph-viewer";
import { DiagramWorkspacePage } from "../../../../maxitor-web/client/src/components/pages/DiagramWorkspacePage";
import { MainLayout } from "../../../../maxitor-web/client/src/components/layout/MainLayout";
import { AppProviders } from "../../../../maxitor-web/client/src/app/providers/AppProviders";
import { LeftSidebar } from "../../../../maxitor-web/client/src/components/navigation/LeftSidebar";
import { VersionButton } from "../../../../maxitor-web/client/src/components/history/VersionButton";
import { VersionMessage } from "../../../../maxitor-web/client/src/components/history/VersionMessage";
import { VersionPicker, type PickerMode } from "../../../../maxitor-web/client/src/components/history/VersionPicker";
import { ChangeStepper } from "../../../../maxitor-web/client/src/components/diagrams/MapViewer/ChangeStepper";
import { PageSettingsProvider } from "../../../../maxitor-web/client/src/lib/pageSettings";
import { mergeSidebars } from "../../../../maxitor-web/client/src/lib/sidebarDiff";
import { stepOfKey } from "../../../../maxitor-web/client/src/lib/stepKeys";
import { shortSha, shownNameOf } from "../../../../maxitor-web/client/src/lib/versionNames";
import { useSampleRoom, roomEntry } from "./viewerRoom";
import { DiagramShell } from "gnomon-graph-viewer/source/shared/DiagramShell/index.ts";
import { loadDiagramData } from "./diagramFixtures";
import { versionsFor, viewerWorkspace, writeSidebarRail } from "./viewerData";
import type { ExampleProps } from "./scenarios";

type Samples = Awaited<ReturnType<typeof loadDiagramData>>;

// The real viewer page, tree and version picker share the two local snapshots.
function Viewer({ entry, samples, state }: { entry: string; samples: Samples; state: string }) {
  const phone = useMediaQuery(useTheme().breakpoints.down("sm"));
  const navigation = ["diagram.layout", "diagram.navigation", "diagram.footer", "diagram.service"].includes(entry);
  // Seed the iframe's in-memory preference before the temporary drawer mounts.
  const [ready, setReady] = useState(false);
  useEffect(() => {
    writeSidebarRail(phone && !navigation);
    setReady(true);
  }, [phone, navigation]);
  const [loaded, setLoaded] = useState(entry !== "diagram.service");
  const [generation, reload] = useState(0);
  const [scope, open] = useState<DiagramSelection | null>(() =>
    entry === "diagram.workspace" ? null : roomEntry(entry)
      ? { kind: "erd", qualifier: "maxitor.core.domains.OrganizationDomain" } : entry === "diagram.halves"
      ? { kind: "erd", qualifier: "maxitor.core.plugins.plugins_domain.PluginsDomain" }
      : { kind: "interchange_graph" });
  const button = useRef<HTMLButtonElement>(null);
  const [picker, setPicker] = useState(["diagram.picker", "diagram.track", "diagram.legend", "diagram.version-tip", "diagram.version-message"].includes(entry));
  const [mode, setMode] = useState<PickerMode>(state === "compare" || entry === "diagram.stepper" ? "diff" : entry === "diagram.halves" ? "split" : "one");
  const versions = useMemo(() => versionsFor(samples.points), [samples]);
  const [first, last] = versions.map(shortSha);
  const [current, choose] = useState(last);
  const pair = mode !== "one";
  const a = pair ? first : null;
  const b = pair ? last : current;
  const names = { a: shownNameOf(versions, first)!, b: shownNameOf(versions, last)! };
  const counts = viewerWorkspace.useDiffCounts();
  const halves = useMemo(() => mode === "split" ? {
    a: { side: "a" as const, name: names.a }, b: { side: "b" as const, name: names.b },
  } : null, [mode, names.a, names.b]);
  const sidebar = useMemo(() => {
    const { A, B, AB } = samples.reads;
    return pair ? mergeSidebars(A.sidebar[""], B.sidebar[""], AB.compare[""]) : (b === first ? A : B).sidebar[""];
  }, [samples, pair, first, b]);
  const room = useSampleRoom(entry, scope, sidebar, open, () => { setLoaded(false); setPicker(false); });
  useEffect(() => {
    if (!loaded || pair) return;
    function press(event: KeyboardEvent) {
      const by = stepOfKey(event);
      if (by !== null) choose(by < 0 ? first : last);
    }
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  }, [loaded, pair, first, last]);

  if (!ready) return null;
  return (
    <MainLayout sidebar={
      <LeftSidebar diagram={loaded ? scope : null} onSelectDiagram={open}
        sidebar={loaded ? sidebar : null} source={loaded ? "https://demo.invalid" : null}
        onReset={room.reset}
        onLoaded={() => { setLoaded(true); open({ kind: "interchange_graph" }); }}
        onReloadFromService={() => reload(value => value + 1)} reloading={false} reloadError={null} busy={false}
        comparison={a && loaded ? { before: "A", after: "B", generation } : undefined} />
    } overlay={room.overlay} topRow={compact => loaded && (
      <div style={{ display: "flex", alignItems: "center", gap: "var(--mx-space-4)", width: "100%", minWidth: 0 }}>
        <VersionButton ref={button} compact={phone} counts={pair ? counts : null}
          name={pair ? `A ${names.a} → B ${names.b}` : shownNameOf(versions, b)!}
          open={picker} onClick={() => setPicker(value => !value)}
          onStep={by => choose(by < 0 ? first : last)} canStep={{ older: !pair && b !== first, newer: !pair && b !== last }} />
        {pair && <ChangeStepper compact={phone} />}
        <span style={{ flex: 1 }} />
        {room.bar(compact)}
      </div>
    )}>
      <PageSettingsProvider page={JSON.stringify(scope)} room={null}>
        <DiagramWorkspacePage generation={generation} diagram={loaded ? scope : null} revisions={{ a: a ? "A" : null, b: b === first ? "A" : "B" }}
          onOpenDiagram={open} onOpenErd={() => open({ kind: "erd", qualifier: null })}
          halves={halves} />
      </PageSettingsProvider>
      <VersionPicker anchor={picker ? button : null} onClose={() => setPicker(false)} phone={phone}
        title="Maxitor" path="sample/maxitor" versions={versions} live={null} value={b}
        mode={mode} onMode={next => { choose(b); setMode(next); }} diffOffered
        onChange={choose} range={a ? { a, b } : null} onRange={range => choose(range.b)}
        older={pair ? <VersionMessage version={versions[0]} repository={null} /> : undefined}>
        <VersionMessage version={versions[b === first ? 0 : 1]} repository={null} />
      </VersionPicker>
    </MainLayout>
  );
}


export default function ViewerExamples(props: ExampleProps) {
  const [samples, setSamples] = useState<Samples | null>(null);
  const [error, fail] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    loadDiagramData().then(data => { if (active) setSamples(data); }, () => {
      if (active) fail("Could not load the sample diagrams.");
    });
    return () => { active = false; };
  }, []);
  return <AppProviders>
    <div style={{height:"100dvh"}} onClickCapture={event => {
      if ((event.target as Element).closest("a[href]")) event.preventDefault();
    }}>
      {samples ? <Viewer {...props} samples={samples} /> :
        <DiagramShell loading={!error} error={error}>{null}</DiagramShell>}
    </div>
  </AppProviders>;
}
