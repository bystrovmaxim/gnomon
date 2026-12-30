import { lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { PanelProvider } from "../../../packages/maxitor-panel/src/PanelProvider";
import "@maxitor/tokens/tokens.css";
import "@/app/globals.css";
import "@/components/frame/frame.css";
import "@maxitor/panel/panel.css";
import "../../../packages/maxitor-panel/src/compare/marks.css";
import "../../../packages/maxitor-panel/src/compare/compare.css";
import { Catalog, items } from "./catalog";

import { Foundations } from "./foundations";
import { initExample } from "./navigation";
import scenarios from "./scenarios.json";
import "./preview.css";

const FramePreview = lazy(()=>import("./frame").then(m=>({default:m.FramePreview})));
const Panel = lazy(()=>import("./panel").then(m=>({default:m.PanelPreview})));
const Drawing = lazy(()=>import("./drawings").then(m=>({default:m.DrawingPreview})));
const params=new URLSearchParams(location.search);
const scenario=scenarios.find(c=>c.id===params.get("scenario"))??scenarios[0];

function Review() {
  const size=scenario.viewports.includes(params.get("size")??"desktop")?params.get("size")??"desktop":"phone";
  function view(id:string,viewport:string) {
    location.search="?scenario="+id+"&size="+viewport;
  }
  return <div className="mx-catalog-review">
    <header>
      <label>Preview <select aria-label="Scenario" value={scenario.id} onChange={event=>view(event.target.value,size)}>
        {scenarios.map(c=><option key={c.id} value={c.id}>{c.title}</option>)}
      </select></label>
      <div>{["desktop","phone"].map(w=><button type="button" key={w} disabled={!scenario.viewports.includes(w)} aria-pressed={size===w} onClick={()=>view(scenario.id,w)}>{w==="desktop"?"Desktop":"Phone"}</button>)}</div>
    </header>
    <iframe title="Maxitor" className={size} src={"?surface="+scenario.subject+"&scenario="+scenario.id+"#"+link(scenario.entry)}/>
  </div>;
}
function link(id:string) {
  const entry=items.find(e=>e.id===id)!;
  return entry.group+"/"+id.replace(/^(tokens|core|panel)\./,"");
}

function Example() {
  const entry=items.find(e=>e.id===params.get("entry"));
  const state=params.get("state")??"default";
  if (!entry) return <p>Unknown example</p>;
  if (entry.id.startsWith("core."))return <FramePreview entry={entry.id} state={state} openCatalog={()=>{
    window.parent.postMessage({type:"sample.catalog"},location.origin);
  }}/>;
  return <PanelProvider build="sample" prefixSegments={1} draftRecovery={false}>
    <Suspense fallback={<div className="mx-page">Loading example…</div>}>
      {entry.group==="foundations"?<Foundations entry={entry}/>:
        entry.id.startsWith("diagram.")?<Drawing entry={entry} state={state}/>:<Panel entry={entry} state={state}/>}
    </Suspense>
  </PanelProvider>;
}

function App(){
  switch(params.get("surface")){
    case "example": return <Example/>;
    case "account": return <FramePreview state={scenario.state} entry="core.avatar" openCatalog={()=>location.assign("?surface=catalog#foundations/palette")}/>;
    case "catalog": return <Catalog initial={scenario.state}/>;
    default: return <Review/>;
  }
}
if(params.get("surface")==="example"){
  document.body.className="mx-panel-document";
  initExample(params.get("entry")??"",params.get("state")??"default");
}
createRoot(document.getElementById("root")!).render(<Suspense fallback={null}><App/></Suspense>);
