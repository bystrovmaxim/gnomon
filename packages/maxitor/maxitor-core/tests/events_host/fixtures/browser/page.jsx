"use client";

import { useCallback, useEffect, useLayoutEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { setTabContext } from "@maxitor/panel/collaboration";
import { EventAccess } from "@/components/JournalAccess";
import { EventStatus } from "@/components/EventStatus";
import { Scale } from "@/components/scale/Scale";
import { gatewaySource } from "@/components/scale/source";
import { TabPresence } from "@/lib/presence";
import { EventLogView } from "./EventLogView";
import { JOURNAL_HISTORY } from "./history";

const source = gatewaySource("event_log", "atlas", JOURNAL_HISTORY, {}, {});
const ignore = () => {};
const tick = () => new Date(Date.now() + 1).toISOString().replace("Z", "000Z");

function Journal() {
  const [watermark, setWatermark] = useState(null);
  const [points, updatePoints] = useState([]);
  const query = useSearchParams();
  const at = query.get("at");
  const measuring = query.has("measure");
  useLayoutEffect(() => {
    if (!measuring) return;
    window.measuredHistory = points;
    return () => { delete window.measuredHistory; };
  }, [measuring, points]);
  useEffect(() => {
    const update = () => {
      const time = tick();
      setWatermark(time);
      window.postMessage({ type: "panel.watermark", at: time }, location.origin);
    };
    update();
    window.addEventListener("fixture-commit", update);
    return () => window.removeEventListener("fixture-commit", update);
  }, []);
  const choose = useCallback((moment) => {
    const url = new URL(location.href);
    if (moment) url.searchParams.set("at", moment);
    else url.searchParams.delete("at");
    window.history.pushState(null, "", url);
  }, []);
  return <>
    <header style={{position:"fixed", top:0, right:8, zIndex:100}}>
      {!measuring && <output hidden data-history={JSON.stringify(points.map(p => p.id))} />}
      <Scale at={at} watermark={watermark} title="Event Log" page="/event_log" history={JOURNAL_HISTORY}
        source={source} mode="one" from={null} counts={null} canStep={{older:false,newer:false}}
        onStep={ignore} onChoose={choose} onRange={ignore} onMode={null} onMilestone={m => choose(m.at)}
        onChanges={ignore} onMilestones={updatePoints} />
    </header>
    <EventLogView organization="atlas" />
  </>;
}

function Review({ following }) {
  const [generation, grant] = useState(null);
  const [revision, reload] = useState(0);
  useEffect(() => setTabContext({ binding: "tab-1", revision: 1, readOnly: following }), [following]);
  const details = { sha256: "a".repeat(64), fits_core: true, state: "enabled", version: "1.0.0",
    extension_requirements: [{extension: "events", installed_version: "1.3.0", status:"compatible"}],
    dependencies: [], event_access: { journal:true, installation:"fixture", version_id:"test",
      review: String(revision), generation, sources: [{writer:"core", capture:true}] } };
  return <main style={{overflow:"auto",height:"100vh",padding:12}}>
    <EventAccess details={details} code="atlas" onChanged={() => {
      grant(generation ? null : "active");
      reload(n => n + 1);
    }} onClose={ignore} />
    <EventStatus code="atlas" following={following} />
  </main>;
}

export default function Page() {
  const params = useSearchParams();
  const [presence, setPresence] = useState({});
  const review = params.has("review");
  useEffect(() => {
    if (review) return;
    const tab = new TabPresence("atlas", setPresence, { context: ignore, lost: ignore, go: ignore });
    tab.navigate("/event_log");
    void tab.connect();
    return () => tab.stop();
  }, [review]);
  if (review) return <Review following={params.has("following")} />;
  return presence.journalReadable && !presence.checkingAccess
    ? <Journal key={presence.accessRevision} /> : <p role="status">Checking journal access</p>;
}
