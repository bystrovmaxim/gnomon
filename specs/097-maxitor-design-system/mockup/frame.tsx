import { useEffect, useRef, useState } from "react";
import { useSamplePeople } from "@/components/design-system/SamplePeople";
import { Field } from "@/components/fields";
import { Icon, Logo } from "@/components/marks";
import { initials, colorOf } from "@/lib/colors";
import { TreeMark } from "@/components/frame/treeMarks";
import { TreeHead } from "@/components/frame/TreeHead";
import { Scale } from "@/components/scale/Scale";
import { canStep, momentOf, msOf, stepMoment } from "@/lib/moment";
import { exampleSmallHistory, fixtureSource } from "@/components/scale/fixtures";
import type { Mode } from "@/components/scale/bridge";

const account = {name:"Anna Meyer", email:"anna@example.com"};
const previous = "2026-04-14T12:00:00.000000Z";
const watermark = "2026-04-30T12:00:00.000000Z";
const history: import("@maxitor/panel/protocol").PageHistory = {
  read:"list_test_notes", milestones:"list_test_history", card:"test_milestone_card",
  kinds: {
    published:{tone:"purple",look:"filled",lead:"solid",term:"Published",def:"The published version."},
    rollback:{tone:"red",look:"filled",lead:"solid",term:"Rolled back",def:"Restores a previous version."},
  },
  compare:["diff","side_by_side"],
};
const source = fixtureSource(history, watermark);
const smallSource = fixtureSource(exampleSmallHistory, watermark);
const noop = () => {};

function Moment({mode, changeMode, show, small}: {small:boolean, mode:Mode, changeMode:(value:Mode)=>void,show:boolean}) {
  const [at,choose] = useState<string|null>(null);
  const [from,start] = useState(previous);
  const [moments, changes]=useState<string[]>([]);
  const container=useRef<HTMLSpanElement>(null);
  useEffect(()=>{
    if(show)container.current?.querySelector<HTMLButtonElement>(".mx-pill-main")?.click();
  },[show]);
  return <span className="mx-slot mx-slot-moment" ref={container}>
    <Scale persistPreference={false} title="Published" page="/sample/published" at={at} from={mode==="one"?null:from} mode={mode}
      watermark={watermark} history={small ? exampleSmallHistory : history} source={small ? smallSource : source} onChoose={choose} onMode={changeMode}
      onRange={range=>{start(range.from);choose(range.at)}} onChanges={changes}
      counts={mode==="one"?null:{added:2,removed:1,changed:3}} onMilestone={m=>choose(m.at)}
      canStep={canStep(moments, at, watermark)} onMilestones={noop} onStep={delta=>{
        const next = stepMoment(moments, at, watermark, delta);
        if (next === undefined) return;
        if (mode !== "one") start(momentOf(msOf(from) + msOf(next ?? watermark) - msOf(at ?? watermark)));
        choose(next);
      }}/>
  </span>;
}

const teams = ["Orchard","Payments","Northwind","Moonrise"];
function Account({state, initial, openCatalog, select}:{
  state:string, initial:boolean, openCatalog:()=>void, select:(value:string)=>void,
}) {
  const [visible,show]=useState(initial);
  const button=useRef<HTMLButtonElement>(null);
  const close=()=>{show(false);button.current?.focus()};
  useEffect(()=>{
    function escape(e:KeyboardEvent){if(visible&&e.key==="Escape")close()}
    window.addEventListener("keydown",escape);
    return ()=>window.removeEventListener("keydown",escape);
  },[visible]);
  const list=state==="new"?[]:state==="many"?Array.from({length:28},(_,i)=>teams[i%4]+" "+(i+1)):teams.slice(0,2);
  return <>
    <button className={"mx-avatar"+(visible?" on":"")} style={{background:colorOf("anna")}}
      ref={button} aria-label="Anna Meyer, anna@example.com" aria-expanded={visible} onClick={()=>show(!visible)}>{initials(account.name)}</button>
    {visible&&<>
      <div className="mx-veil" onClick={close}/>
      <div className="mx-menu mx-catalog-account">
        <div className="mx-menu-who"><b>{account.name}</b>{account.email}</div>
        {list.length>0&&<><div className="mx-menu-group">Organizations</div>
          <div className="mx-catalog-teams">{list.map(team=><button type="button" className="mx-menu-item" key={team} onClick={()=>{select(team);close()}}>
            <span className="mx-menu-mark" style={{background:colorOf(team)}}>{team[0]}</span>{team}
          </button>)}</div></>}
        <button type="button" className="mx-menu-item" onClick={()=>{select("new");close()}}><Icon.plus/>Register an organization</button>
        {state==="admin"&&<button type="button" className="mx-menu-item" disabled><Icon.mail/>Invite to Orchard</button>}
        <hr/>
        <a href="?surface=catalog#foundations/palette" className="mx-menu-item" onClick={e=>{e.preventDefault();openCatalog()}}><Icon.page/>Design system</a>
        <button type="button" disabled className="mx-menu-item"><Icon.key/>Sign-in methods</button>
        <button type="button" disabled className="mx-menu-item"><Icon.out/>Sign out</button>
      </div>
    </>}
  </>;
}

function Registration(){
  const [name,update]=useState("");
  const [address,change]=useState("");
  return <div className="auth"><form className="card wide" onSubmit={e=>e.preventDefault()}>
    <Logo/><h2>Register your organization</h2>
    <div className="sub">You are signed in as <b>{account.email}</b>.</div>
    <Field label="Organization’s name" value={name} onChange={v=>{update(v);change(v.toLowerCase().replace(/ +/g,"-"))}}/>
    <Field label="Address" prefix="maxitor.aoa.run/w/" value={address} onChange={change}/>
    <button type="submit" className="btn" disabled>Register and enter</button>
  </form></div>;
}

export function FramePreview({state,entry,openCatalog}:{state:string,entry:string,openCatalog:()=>void}){
  const [work,select]=useState(state==="new"||entry==="core.registration"?"new":state==="choose"||entry==="core.chooser"?"choose":"Orchard");
  const [drawer,open]=useState((entry==="core.drawer"||entry==="core.tree")&&matchMedia("(max-width:520px)").matches);
  const people = useSamplePeople(entry);
  const trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!drawer) return;
    function dismiss(event: KeyboardEvent) {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      open(false);
      trigger.current?.focus();
    }
    window.addEventListener("keydown", dismiss);
    return () => window.removeEventListener("keydown", dismiss);
  }, [drawer]);
  const [expanded,fold]=useState(true);
  const [collapsed,collapse]=useState(false);
  const [page,show]=useState("Published");
  const [mode,changeMode]=useState<Mode>(state==="side"?"side_by_side":"one");
  const welcome = work==="choose" || work==="new";
  const switchPage=(name:string)=>{show(name);open(false)};
  const pages=["Draft","Published"];
  const [shown,flip]=useState("b");
  const panel=(sample:string,initial:string)=><iframe className="mx-panel-frame" title={sample+" "+initial} src={"?surface=example&entry="+sample+"&state="+initial} />;
  const halves=<div className="mx-halves">
    {["a","b"].map(side=><div key={side} className={"mx-half"+(side===shown?" phone-shown":"")}>
      <div className="mx-half-head">
        <span className="mx-flip" role="radiogroup" aria-label="Panel">
          {["a","b"].map(each=><button type="button" key={each} role="radio" aria-checked={shown===each} className={each+(each===shown?" on":"")} onClick={()=>flip(each)}>{each.toUpperCase()}</button>)}
        </span>
        <span className={"mx-half-side "+side}>{side.toUpperCase()}</span>
        <b>{side==="a"?"14 Apr, 12:00":"Now"}</b>
      </div>
      <div className="mx-half-body">{panel("panel.card",side==="a"?"readonly":"default")}</div>
    </div>)}
  </div>;
  return <div className="mx-frame mx-catalog-sample-frame">
    <header className="mx-top">
      {!welcome&&<button ref={trigger} className="mx-burger" aria-label="Open tree" onClick={()=>open(!drawer)}><Icon.menu/></button>}
      <span className="mx-logo"><span className="mx-logo-mark">M</span><span className="mx-logo-name">Maxitor</span></span>
      {!welcome&&<>
        <span className="mx-org"><button type="button" className="mx-path-link mx-org-name" onClick={()=>select("choose")}>{work}</button></span>
        <nav className="mx-path"><span className="mx-path-sep">/</span>Notes<span className="mx-path-sep">/</span>{page}</nav>
        <span className="mx-slot mx-people" data-slot="presence">{people.people}</span>
        <Moment mode={mode} changeMode={changeMode} small={entry==="core.small-points" && state==="default"} show={state==="scale" || entry==="core.small-points" && state==="default"}/>
      </>}
      <Account initial={entry==="core.avatar"} state={state} openCatalog={openCatalog} select={select}/>
    </header>
    {!welcome && people.feedback}
    {work==="new"?<Registration/>:work==="choose"?<div className="pick"><div className="inner">
      <h2>Choose an organization</h2><div className="sub">{account.email} works in 2 organizations.</div>
      {teams.slice(0,2).map(o=><button key={o} className="orow" onClick={()=>select(o)}>
        <span className="oa" style={{background:colorOf(o)}}>{o[0]}</span><div className="on"><b>{o}</b><div>/w/{o.toLowerCase()}</div></div>
      </button>)}
      <button className="orow add" onClick={()=>select("new")}><span className="oa"><Icon.plus/></span>Register another organization</button>
    </div></div>:<div className="mx-body">
      {drawer&&<div className="mx-scrim" onClick={()=>open(false)}/>}
      <aside className={"mx-tree"+(drawer?" drawer":collapsed?" collapsed":"")}>
        <TreeHead collapsed={collapsed} onCollapse={()=>{collapse(!collapsed);open(false)}} onBack={null}/>
        {!collapsed&&<><div className="mx-tree-scroll">
          <button type="button" className="mx-node top" onClick={()=>fold(!expanded)} aria-expanded={expanded}>
            <span className={"mx-node-fold"+(expanded?"":" shut")}><TreeMark.fold/></span>Notes
          </button>
          {expanded&&pages.map(n=><button type="button" className={"mx-node mx-catalog-item"+(n===page?" on":"")} key={n} onClick={()=>switchPage(n)}><span className="mx-node-icon"><TreeMark.page/></span>{n}</button>)}
        </div><div className="mx-tree-foot"><button className="mx-node" onClick={()=>switchPage("Settings")}><span className="mx-node-icon"><TreeMark.settings/></span>Settings</button></div></>}
      </aside>
      <div className="mx-panel">
        {mode==="side_by_side"?halves:panel(page==="Settings"?"panel.table":"panel.page",mode==="diff"?"compare":page==="Draft"?"default":"readonly")}
      </div>
    </div>}
  </div>;
}
