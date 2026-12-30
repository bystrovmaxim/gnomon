import { useEffect, useRef, useState } from "react";
import { PHONE_MEDIA } from "@maxitor/tokens";
import { Button } from "@maxitor/panel";
import { Icon } from "@/components/marks";
import { TreeMark } from "@/components/frame/treeMarks";
import { TreeHead } from "@/components/frame/TreeHead";
import core from "@/components/design-system/catalog/core.json";
import panel from "@/components/design-system/catalog/panel.json";
import drawings from "@/components/design-system/catalog/diagrams.json";

export const items = [...core.entries, ...panel.entries, ...drawings.entries];
export type Entry = typeof items[number];
const groups: Record<string,string> = {
  foundations: "Foundations", frame: "Frame", time: "Time",
  "page-controls": "Page controls", content: "Content", placement: "Placement",
};
const titles: Record<string,string> = {
  "tokens.palette": "Color palette", "tokens.phone": "Phone breakpoint", "core.avatar": "Account menu",
  "core.workspace": "Workspace", "core.chooser": "Organization chooser", "core.scale": "Time scale",
  "core.registration": "Register an organization", "panel.choice-filter": "Choice filter",
  "panel.number-filter": "Number filter", "panel.date-filter": "Date filter", "panel.text-filter": "Text filter",
  "diagram.map": "Map", "diagram.erd": "Entity relationships", "diagram.lifecycles": "Lifecycles",
  "diagram.events": "Events", "diagram.use-cases": "Use cases", "diagram.hidden-mark": "Hidden items",
};
const label = (item: Entry) => titles[item.id] ?? item.name;
const slug = (item: Entry) => item.id.replace(/^(tokens|core|panel)\./, "");
const address = (item: Entry) => "#" + item.group + "/" + slug(item);
const choices: Record<string,string> = {
  filters: "Filters", empty: "Empty", compare: "Comparison", dialog: "Open", long: "Long content",
  readonly: "Read only", loading: "Loading", error: "Error", denied: "Access denied",
  scale: "Timeline", side: "Side by side", member: "Member", admin: "Administrator",
  many: "Many organizations", choose: "Chooser", new: "No organization",
  map: "Map", erd: "ERD", "use-cases": "Use cases", lifecycles: "Lifecycles", events: "Events",
  "viewer-map": "Standalone viewer", default: "Default",
};
const states = {
  filters: "filters choice-filter text-filter number-filter date-filter paint person domain status page overlays",
  empty: "filters choice-filter text-filter number-filter date-filter paint person domain status page overlays list card table stepper note-heading versions empty",
  dialog: "date date-range calendar dialog form-preview note-tools note-warning actions overlays",
  compare: "actions page overlays list card",
  long: "list card table stepper note-heading versions note-marking dialog choice-filter person layers filters",
  readonly: "empty note-tools note-heading actions card",
  loading: "empty", error: "empty", denied: "empty",
};
function options(item: Entry) {
  if (item.id === "core.avatar") return ["member","admin","many","choose","new"];
  if (item.id.startsWith("core.")) return ["default","scale","side"];
  if (item.id.startsWith("diagram.")) {
    if (item.id === "diagram.hidden-mark") return ["viewer-map","map"];
    const families = drawings.families.filter(f => f.entry === item.id || f.controls.includes(item.id))
      .map(f => f.entry.split(".")[1]);
    return [...new Set([...(families.length ? families : ["viewer-map"]), "viewer-map", "compare"])];
  }
  return ["default",...Object.entries(states).filter(([,ids]) => ids.split(" ").some(id => item.id === "panel."+id)).map(([k])=>k)];
}
function read() {
  const fragment = location.hash.slice(1);
  const target = items.find(e=>address(e).slice(1) === fragment) ?? items.find(e=>e.group === fragment);
  return target ?? items.find(e=>e.id==="tokens.palette")!;
}
export function Catalog({ initial }: {initial: string}) {
  const [entry, setEntry] = useState(read);
  const [open, setOpen] = useState(entry.group);
  const [drawer, setDrawer] = useState(() => matchMedia(PHONE_MEDIA).matches && ["drawer","search","no-results"].includes(initial));
  const [query, setQuery] = useState(initial==="search"?"ChoiceFilter":initial==="no-results"?"sample nothing":"");
  const [collapsed, setCollapsed] = useState(false);
  const [state,setState] = useState(() => options(entry).includes(initial)?initial:options(entry)[0]);
  const [key,reset] = useState(0);
  const [expanded,expand] = useState(false);
  const menu = useRef<HTMLButtonElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const main = useRef<HTMLElement>(null);
  const close = () => { setDrawer(false); menu.current?.focus(); };
  useEffect(()=>{
    const update=()=>{
      const next = read();
      setEntry(next); setState(options(next)[0]);setOpen(next.group);setDrawer(false);setQuery("");expand(false);
      main.current?.scrollTo(0,0);
    };
    const escape=(event:KeyboardEvent)=>{
      if(event.key!=="Escape")return;
      if(expanded)expand(false);
      else if(query)setQuery("");
      else if(drawer)close();
    };
    function open(e:MessageEvent) {
      const example=document.querySelector<HTMLIFrameElement>('iframe[title="Live example"]');
      if(e.origin===location.origin && e.source===example?.contentWindow && e.data?.type==="sample.catalog")location.hash="foundations/palette";
    }
    window.addEventListener("message",open);
    window.addEventListener("hashchange",update);window.addEventListener("keydown",escape);
    return ()=>{window.removeEventListener("message",open);window.removeEventListener("hashchange",update);window.removeEventListener("keydown",escape)};
  },[expanded,query,drawer]);
  useEffect(()=>{
    if (drawer || !collapsed) document.querySelector('.mx-tree [aria-current]')?.scrollIntoView({block:"nearest"});
  },[entry,drawer,collapsed]);
  const matches = items.filter(e => (e.id+" "+e.name+" "+label(e)+" "+e.sources.flatMap(s=>s.symbols).join(" ")).toLowerCase().includes(query.trim().toLowerCase()));
  const available=options(entry);
  const related=[...core.references,...panel.references,...drawings.references].filter(r=>r.from===entry.id).map(r=>items.find(e=>e.id===r.to)!);
  const url="?surface=example&entry="+entry.id+"&state="+state;
  return <div className="mx-frame mx-catalog">
    <header className="mx-top">
      <button ref={menu} className="mx-burger" aria-label="Browse catalog" aria-expanded={drawer} onClick={()=>setDrawer(!drawer)}><Icon.menu/></button>
      <a className="mx-logo" href="#foundations/palette"><span className="mx-logo-mark">M</span><span className="mx-logo-name">Maxitor</span></a>
      <strong>Design system</strong>
      <nav className="mx-path" aria-label="Path"><span className="mx-path-sep">/</span><a href={"#"+entry.group}>{groups[entry.group]}</a><span className="mx-path-sep">/</span><span className="mx-path-step">{label(entry)}</span></nav>
      <span className="mx-catalog-total">{items.length} entries</span>
    </header>
    <div className="mx-body">
      {drawer && <button className="mx-scrim" aria-label="Close navigation" onClick={close}/>}
      <aside className={"mx-tree"+(drawer?" drawer":collapsed?" collapsed":"")}>
        <TreeHead collapsed={drawer?null:collapsed} onCollapse={()=>setCollapsed(!collapsed)} onBack={null}/>
        {(!collapsed||drawer)&&<>
          <div className="mx-catalog-find">
            <Icon.search/><input ref={field} type="search" aria-label="Search catalog" placeholder="Find a component" value={query} onChange={event=>setQuery(event.target.value)}/>
          </div>
          <nav className="mx-tree-scroll" aria-label="Components">
          {!matches.length&&<div className="mx-tree-empty">No matches. <button onClick={()=>{setQuery("");field.current?.focus()}}>Clear search</button></div>}
          {Object.entries(groups).map(([id,name])=>{
            const rows=matches.filter(e=>e.group===id);
            if(!rows.length)return null;
            const show=!!query||open===id;
            return <div key={id}>
              <button type="button" className="mx-node top" aria-expanded={show} onClick={()=>{setOpen(show&&!query?"":id);setQuery("");}}>
                <span className={"mx-node-fold"+(show?"":" shut")}><TreeMark.fold/></span><span className="mx-node-title">{name}</span><small>{rows.length}</small>
              </button>
              {show && rows.map(e=><a href={address(e)} key={e.id} title={e.name+" · "+e.owner}
                aria-current={e.id===entry.id?"page":undefined} className={"mx-node mx-catalog-item"+(e.id===entry.id?" on":"")} onClick={()=>{setDrawer(false);setQuery("");setOpen(id)}}>
                <span className="mx-node-title">{label(e)}</span>{e.id.startsWith("diagram.")&&<TreeMark.graph/>}
              </a>)}
            </div>;
          })}
          </nav>
        </>}
      </aside>
      <main className="mx-catalog-page" ref={main}>
        <article>
          <div className="mx-catalog-kicker">{groups[entry.group]}</div>
          <h1>{label(entry)}</h1>
          <p>{entry.purpose}</p>
          <section data-entry={entry.id} aria-label="Interactive example" className={"mx-catalog-demo"+(expanded?" wide":"")}>
            <div className="mx-catalog-bar">
              <strong>Preview</strong>
              {available.length>1&&<select aria-label="Example state" value={state} onChange={e=>setState(e.target.value)}>
                {available.map(id=><option key={id} value={id}>{choices[id]}</option>)}
              </select>}
              <span style={{flex:1}}/>
              <Button variant="link" onClick={()=>reset(x=>x+1)}>Reset</Button>
              <Button variant="link" onClick={()=>expand(!expanded)}>{expanded?"Close":"Expand"}</Button>
            </div>
            <iframe title="Live example" key={key} src={url} referrerPolicy="no-referrer"/>
          </section>
          <section className="mx-catalog-facts">
            <div><h2>Usage</h2><p>{"usage" in entry && typeof entry.usage==="string" ? entry.usage : entry.placement}</p>
              <h2>States</h2><p>{entry.states.join(" · ")}</p>
              {related.length>0&&<><h2>Related</h2>{related.map(e=><a key={e.id} href={address(e)}>{label(e)}</a>)}</>}
            </div>
            <div><h2>Implementation</h2><p><code>{entry.name}</code> · {entry.owner}</p>
              <details><summary>Source files ({entry.sources.length})</summary>
                {entry.sources.map(s=><p key={s.path}><code>{s.path}</code><br/>{s.symbols.join(", ")}</p>)}
              </details>
              <details><summary>Variants and consumers</summary><p>{entry.variants.join(" · ")}</p><p>{entry.consumers.join(", ")}</p></details>
            </div>
          </section>
        </article>
      </main>
    </div>
  </div>;
}
