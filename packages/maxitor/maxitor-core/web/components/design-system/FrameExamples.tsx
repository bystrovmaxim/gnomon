"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AccountExamples } from "./AccountExamples";
import { useSamplePeople } from "./SamplePeople";
import { changeStepOfKey, stepOfKey } from "@maxitor/panel/keys";
import { PHONE_MEDIA } from "@maxitor/tokens";
import { Icon } from "@/components/marks";
import { NewOrganization } from "@/components/NewOrganization";
import { AccountMenu, TopRowView } from "@/components/frame/TopRowView";
import { ExampleTree } from "./ExampleTree";
import { TreeHead } from "@/components/frame/TreeHead";
import { useBranchView } from "@/components/frame/useBranchView";
import { Scale } from "@/components/scale/Scale";
import { ScaleContext, type Mode, type ScaleBridge } from "@/components/scale/bridge";
import { exampleHistory, exampleSmallHistory, exampleWatermark, fixtureSource } from "@/components/scale/fixtures";
import { canStep, momentOf, msOf, stepMoment } from "@/lib/moment";
import type { Milestone } from "@maxitor/panel/history";
import { colorOf } from "@/lib/colors";
import { ExampleHost } from "./ExampleHost";
import type { ExampleProps } from "./scenarios";
import "@/app/globals.css";
import "@/components/frame/frame.css";
import "./frameExamples.css";

const previous = "2026-04-14T12:00:00.000000Z";
const source = fixtureSource(exampleHistory, exampleWatermark);
const smallSource = fixtureSource(exampleSmallHistory, exampleWatermark);
const teams = ["Orchard", "Payments", "Northwind", "Moonrise"];
const ignore = () => undefined;

function openCatalog() {
  if (window.parent === window) window.location.assign("/design-system");
  else window.parent.postMessage({type: "sample.catalog"}, window.location.origin);
}

export function FrameExamples({entry, state}: ExampleProps) {
  const account = useMemo(() => ({
    account_id: "anna", name: "Anna Meyer", email: "anna@example.com",
    organizations: Array.from({length: state === "many" ? 28 : state === "new" ? 0 : 2}, (_, i) => ({
      name: teams[i % teams.length] + (state === "many" ? " " + (i + 1) : ""),
      code: teams[i % teams.length].toLowerCase() + (state === "many" ? "-" + (i + 1) : ""),
      is_admin: state === "admin",
    })),
  }), [state]);
  const [accountOpen, setAccountOpen] = useState(true);
  const people = useSamplePeople(entry);
  const [work, select] = useState(state === "new" || entry === "core.registration" ? "new"
    : state === "choose" || entry === "core.chooser" || entry === "core.invitation-choice" ? "choose" : "orchard");
  const [visible, showMenu] = useState(entry === "core.avatar");
  const [page, showPage] = useState("Published");
  const [phone, setPhone] = useState(false);
  const [drawer, showTree] = useState(false);
  const [collapsed, collapse] = useState(false);
  const tree = useRef<HTMLDivElement>(null);
  const branches = useBranchView(collapsed, false, ignore);
  useEffect(() => {
    const media = matchMedia(PHONE_MEDIA);
    const resize = () => {
      setPhone(media.matches);
      showTree(media.matches && (entry.startsWith("core.tree") || state === "drawer"));
    };
    resize();
    media.addEventListener("change", resize);
    return () => media.removeEventListener("change", resize);
  }, [entry, state]);
  function closeDrawer() {
    showTree(false);
    tree.current?.querySelector<HTMLButtonElement>(".mx-burger")?.focus();
  }

  const compare = ["core.comparison", "core.phone-side", "core.track-selection", "core.tracking-note"].includes(entry);
  const timeline = ["core.mode", "core.legend", "core.time-zoom", "core.history-card", "core.history-bars", "core.track",
      "core.bounds", "core.interval", "core.bar-tip", "core.milestone", "core.small-points", "core.milestone-tip",
      "core.milestone-summary", "core.comparison-counts"].includes(entry);
  const diff = ["core.stepper", "core.comparison-counts", "core.bounds", "core.interval"].includes(entry);
  const [mode, changeMode] = useState<Mode>(state === "side" || (state === "default" && compare) ? "side_by_side"
    : diff ? "diff" : "one");
  const [at, choose] = useState<string | null>(null);
  const [from, start] = useState(previous);
  const [counts, count] = useState<Parameters<ScaleBridge["counts"]>[0]>(null);
  const [milestones, remember] = useState<Milestone[]>([]);
  const [moments, changes] = useState<string[]>([]);
  const stepper = useRef<((delta: -1 | 1) => void) | null>(null);
  const connectStepper = useCallback<ScaleBridge["connectStepper"]>(callback => {
    stepper.current = callback;
    return () => { if (stepper.current === callback) stepper.current = null; };
  }, []);
  const small = entry === "core.small-points" && state === "default";
  const step = useCallback((direction: -1 | 1) => {
    const next = stepMoment(moments, at, exampleWatermark, direction);
    if (next === undefined) return;
    if (mode !== "one") {
      const shift = msOf(next ?? exampleWatermark) - msOf(at ?? exampleWatermark);
      start(momentOf(msOf(from) + shift));
    }
    choose(next);
  }, [moments, at, from, mode]);
  const bridge = useMemo<ScaleBridge>(() => ({
    watermark: exampleWatermark, giveHistory: ignore, counts: count, connectStepper,
    moment: {at, from: mode === "one" ? null : from, mode},
    milestoneOn: time => milestones.find(m => m.at === time)?.id ?? null,
    pressed: key => {
      if (key === "ArrowLeft" || key === "ArrowRight") step(key === "ArrowLeft" ? -1 : 1);
      else if (mode !== "one") stepper.current?.(key === "ArrowUp" ? -1 : 1);
    },
  }), [at, from, mode, milestones, step, connectStepper]);
  useEffect(() => {
    function keyboard(e: KeyboardEvent) {
      if (e.key === "Escape" && drawer) closeDrawer();
      // PanelProvider also forwards these keys to its parent. The sample has its own local scale.
      if (stepOfKey(e) !== null || changeStepOfKey(e) !== null) {
        e.preventDefault();
        bridge.pressed(e.key as Parameters<ScaleBridge["pressed"]>[0]);
      }
    }
    window.addEventListener("keydown", keyboard);
    return () => window.removeEventListener("keydown", keyboard);
  }, [drawer, bridge]);
  const welcome = work === "choose" || work === "new";
  const accountExample = accountOpen && <AccountExamples entry={entry} onClose={() => setAccountOpen(false)}
    onSelect={code => { select(code); setAccountOpen(false); }}/>;
  const organization = account.organizations.find(o => o.code === work)?.name ?? "Orchard";
  const panel = page === "Settings" ? "panel.table" : "panel.page";
  const sample = page === "Published" ? "readonly" : "default";
  return <div ref={tree} className="mx-frame mx-catalog-sample-frame">
    <TopRowView onMenu={welcome ? undefined : () => showTree(!drawer)}
      organization={welcome ? null : <button className="mx-path-link mx-org-name" onClick={() => select("choose")}>{organization}</button>}
      path={welcome ? undefined : [{title: "Notes", level: null}, {title: page, level: null}]}
      people={welcome ? undefined : people.people}
      onDismiss={visible ? () => showMenu(false) : people.dismiss}
      moment={welcome ? undefined :
        <Scale persistPreference={false} initiallyOpen={state === "scale" || state === "default" && timeline} title={page} page="/sample/published"
          at={at} from={bridge.moment.from} mode={mode} watermark={exampleWatermark}
          history={small ? exampleSmallHistory : exampleHistory} source={small ? smallSource : source}
          onChoose={choose} onMode={changeMode} onRange={range => { start(range.from); choose(range.at); }}
          onChanges={changes} counts={counts} onMilestone={m => choose(m.at)} onMilestones={remember}
          canStep={canStep(moments, at, exampleWatermark)} onStep={step}/>}>
      <AccountMenu account={account} open={visible} onOpenChange={showMenu}
        invite={state === "admin" ? {name: organization} : undefined}
        sample={{onSelect: select, onRegister: () => select("new"), onCatalog: openCatalog}}/>
    </TopRowView>
    {!welcome && <>{accountExample}{people.feedback}</>}
    {work === "new" ? <NewOrganization sample email={account.email}/> : work === "choose" ?
      <div className="pick"><div className="inner">
        <h2>Choose an organization</h2>
        <div className="sub">{account.email} works in {account.organizations.length} organizations.</div>
        {accountExample}
        {account.organizations.map(o => <button key={o.code} className="orow" onClick={() => select(o.code)}>
          <span className="oa" style={{background: colorOf(o.code)}}>{o.name[0]}</span>
          <div className="on"><b>{o.name}</b><div>/w/{o.code}</div></div>
        </button>)}
        <button className="orow add" onClick={() => select("new")}><span className="oa"><Icon.plus/></span>Register another organization</button>
      </div></div> :
      <div className="mx-body">
        {drawer && <button className="mx-scrim" aria-label="Close tree" onClick={closeDrawer}/>}
        <aside className={"mx-tree" + (drawer ? " drawer" : !phone && collapsed ? " collapsed" : "")}>
          <TreeHead collapsed={phone ? null : collapsed} onCollapse={() => collapse(!collapsed)} onBack={null}/>
          {(!collapsed || phone) && <ExampleTree entry={entry} state={state} at={at} branches={branches} page={page}
            onPage={showPage} onChosen={() => { if (phone) closeDrawer(); }}/>}
        </aside>
        <div className="mx-panel">
          <ScaleContext.Provider value={bridge}>
            <ExampleHost key={page} entry={panel} state={sample} onNow={() => { changeMode("one"); choose(null); }}/>
          </ScaleContext.Provider>
        </div>
      </div>}
  </div>;
}
