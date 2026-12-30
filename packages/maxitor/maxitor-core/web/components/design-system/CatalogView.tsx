"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@maxitor/panel";
import { PHONE_MEDIA } from "@maxitor/tokens";
import { Icon } from "@/components/marks";
import { TreeMark } from "@/components/frame/treeMarks";
import { TreeHead } from "@/components/frame/TreeHead";
import { catalog, findEntry, groups, label, lookup, matches } from "./catalog";
import { scenariosFor, statesFor } from "./scenarios";
import { ExampleHost } from "./ExampleHost";

const home = findEntry("tokens.palette")!;

export function CatalogView() {
  const [entry, setEntry] = useState(home);
  const [open, setOpen] = useState<string>(home.group);
  const [query, setQuery] = useState("");
  const [drawer, setDrawer] = useState(false);
  const [phone, setPhone] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [state, setState] = useState("default");
  const [ready, setReady] = useState(false);
  const [key, reset] = useState(0);
  const [expanded, expand] = useState(false);
  const menu = useRef<HTMLButtonElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const main = useRef<HTMLElement>(null);

  function close() { setDrawer(false); menu.current?.focus(); }
  useEffect(() => {
    const media = matchMedia(PHONE_MEDIA);
    function size() {
      setPhone(media.matches);
      if (!media.matches) setDrawer(false);
    }
    function navigate() {
      const next = lookup(location.hash) ?? home;
      if (location.hash && next === home && !lookup(location.hash)) {
        history.replaceState(history.state, "", location.pathname);
      }
      setEntry(next);
      setState(statesFor(next)[0]);
      setOpen(next.group);
      setDrawer(false);
      setQuery("");
      expand(false);
      main.current?.scrollTo(0, 0);
    }
    function fromExample(event: MessageEvent) {
      const example = main.current?.querySelector<HTMLIFrameElement>('iframe[title="Live example"]');
      if (event.origin === location.origin && example && event.source === example.contentWindow &&
          event.data?.type === "sample.catalog") location.hash = home.anchor;
    }
    size();
    navigate();
    setReady(true);
    media.addEventListener("change", size);
    window.addEventListener("hashchange", navigate);
    window.addEventListener("message", fromExample);
    return () => {
      media.removeEventListener("change", size);
      window.removeEventListener("hashchange", navigate);
      window.removeEventListener("message", fromExample);
    };
  }, []);
  useEffect(() => {
    function escape(event: Event) {
      if (event instanceof KeyboardEvent && (event.key !== "Escape" || event.defaultPrevented)) return;
      if (expanded) expand(false);
      else if (query) setQuery("");
      else if (drawer) close();
    }
    window.addEventListener("keydown", escape);
    window.addEventListener("maxitor:panel-escape", escape);
    return () => {
      window.removeEventListener("keydown", escape);
      window.removeEventListener("maxitor:panel-escape", escape);
    };
  }, [expanded, query, drawer]);
  useEffect(() => {
    if (drawer || !collapsed) document.querySelector(".mx-tree [aria-current]")?.scrollIntoView({block: "nearest"});
  }, [entry, drawer, collapsed]);

  const results = catalog.filter(e => matches(e, query));
  const available = scenariosFor(entry).filter(s => s.viewports.includes(phone ? "phone" : "desktop"));
  const active = available.find(s => s.id === state) ?? available[0];
  const related = entry.related.map(id => findEntry(id)!);
  return <div className="mx-frame mx-catalog">
    <header className="mx-top">
      <button ref={menu} className="mx-burger" aria-label="Browse catalog" aria-expanded={drawer} onClick={() => setDrawer(!drawer)}><Icon.menu/></button>
      <a className="mx-logo" href={home.anchor}><span className="mx-logo-mark">M</span><span className="mx-logo-name">Maxitor</span></a>
      <strong>Design system</strong>
      <nav className="mx-path" aria-label="Path">
        <span className="mx-path-sep">/</span><a href={"#" + entry.group}>{groups[entry.group]}</a>
        <span className="mx-path-sep">/</span><span className="mx-path-step">{label(entry)}</span>
      </nav>
      <span className="mx-catalog-total">{catalog.length} entries</span>
    </header>
    <div className="mx-body">
      {drawer && <button className="mx-scrim" aria-label="Close navigation" onClick={close}/>}
      <aside className={"mx-tree" + (drawer ? " drawer" : collapsed ? " collapsed" : "")}>
        <TreeHead collapsed={drawer ? null : collapsed} onCollapse={() => setCollapsed(!collapsed)} onBack={null}/>
        {(!collapsed || drawer) && <>
          <div className="mx-catalog-find">
            <Icon.search/>
            <input ref={field} type="search" aria-label="Search catalog" placeholder="Find a component"
              value={query} onChange={event => setQuery(event.target.value)}/>
          </div>
          <nav className="mx-tree-scroll" aria-label="Components">
            {!results.length && <div className="mx-tree-empty">No matches. <button onClick={() => {setQuery(""); field.current?.focus();}}>Clear search</button></div>}
            {Object.entries(groups).map(([id, name]) => {
              const rows = results.filter(e => e.group === id);
              if (!rows.length) return null;
              const show = !!query || open === id;
              return <div key={id}>
                <button type="button" className="mx-node top" aria-expanded={show} onClick={() => {setOpen(show && !query ? "" : id); setQuery("");}}>
                  <span className={"mx-node-fold" + (show ? "" : " shut")}><TreeMark.fold/></span>
                  <span className="mx-node-title">{name}</span><small>{rows.length}</small>
                </button>
                {show && rows.map(e => <a href={e.anchor} key={e.id} title={e.name + " · " + e.owner}
                  aria-current={e.id === entry.id ? "page" : undefined} className={"mx-node mx-catalog-item" + (e.id === entry.id ? " on" : "")}
                  onClick={() => {setDrawer(false); setQuery(""); setOpen(id);}}>
                  <span className="mx-node-title">{label(e)}</span>{e.id.startsWith("diagram.") && <TreeMark.graph/>}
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
          <section data-entry={entry.id} aria-label="Interactive example" className={"mx-catalog-demo" + (expanded ? " wide" : "")}>
            <div className="mx-catalog-bar">
              <strong>Preview</strong>
              {available.length > 1 && <select aria-label="Example state" value={active.id} onChange={e => setState(e.target.value)}>
                {available.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>}
              <span style={{flex:1}}/>
              <Button variant="link" onClick={() => reset(x => x + 1)}>Reset</Button>
              <Button variant="link" onClick={() => expand(!expanded)}>{expanded ? "Close" : "Expand"}</Button>
            </div>
            <div className="mx-catalog-region">
              {ready && <ExampleHost key={[entry.id,active.id,key].join("/")} entry={entry.id} state={active.id}/>}
            </div>
          </section>
          <section className="mx-catalog-facts">
            <div>
              <h2>Usage</h2><p>{entry.usage}</p>
              <h2>States</h2><p>{entry.states.join(" · ")}</p>
              {related.length > 0 && <><h2>Related</h2>{related.map(e => <a key={e.id} href={e.anchor}>{label(e)}</a>)}</>}
            </div>
            <div>
              <h2>Implementation</h2><p><code>{entry.name}</code> · {entry.owner}</p>
              <details><summary>Source files ({entry.sources.length})</summary>
                {entry.sources.map(s => <p key={s.path}><code>{s.path}</code><br/>{s.symbols.join(", ")}</p>)}
              </details>
              <details><summary>Variants and consumers</summary><p>{entry.variants.join(" · ")}</p><p>{entry.consumers.join(", ")}</p></details>
            </div>
          </section>
        </article>
      </main>
    </div>
  </div>;
}
