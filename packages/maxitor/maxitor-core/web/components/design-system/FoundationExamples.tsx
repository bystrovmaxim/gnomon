"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";
import { Card, MaxitorCanvas, PanelPage, PersonDisk, StatusIcon, useCanvas, type Bounds } from "@maxitor/panel";
import { TONES } from "@maxitor/panel/protocol";
import { PHONE_MEDIA } from "@maxitor/tokens";
import { POINT, Point, toneInk, toneTint } from "../scale/Point";
import { findEntry } from "./catalog";
import type { ExampleProps } from "./scenarios";
import "./foundations.css";

const people = ["Anna Meyer", "Sam Reed", "Yuri Tan", "Linda Park", "Kim Chen", "Mia Ivanova", "Alex Kim", "Omar Ali"];
const human = (token: string) => token.replace(/^--mx-(palette-)?/, "").replaceAll("-", " ");

function swatch(token: string, value: string): CSSProperties {
  const variable = "var(" + token + ")";
  if (value && CSS.supports("color", value)) return {background: variable};
  if (token.includes("radius")) return {
    background:"var(--mx-sidebar)", borderRadius:variable, border:"var(--mx-line-width) solid var(--mx-faint)",
  };
  if (token.includes("shadow")) return {boxShadow:variable};
  if (token.includes("text")) return {fontSize:variable, minHeight:variable};
  if (token.includes("weight")) return {fontWeight:variable};
  if (token === "--mx-font" || token === "--mx-mono") return {fontFamily:variable};
  if (token === "--mx-tracking-caps") return {letterSpacing:variable};
  if (token.startsWith("--mx-space-")) return {height:variable, background:"var(--mx-palette-blue)"};
  if (token === "--mx-blur") return {backdropFilter:variable, background:"var(--mx-surface-glass)"};
  if (value && CSS.supports("width", value)) return {width:"min(100%, " + variable + ")", background:"var(--mx-sidebar)"};
  return {};
}

function Context({entry, picked, index}: {entry:string; picked:string; index:number}) {
  const tone = TONES.find(name => picked.startsWith("--mx-tone-" + name));
  const status = (["added", "removed", "changed", "unchanged"] as const).find(name => picked === "--mx-change-" + name);
  if (entry === "tokens.palette") return <>
    <PersonDisk name={people[index]} colour={human(picked)} /><strong>{people[index]}</strong>
  </>;
  if (tone) return <>
    <svg className="mx-icon" viewBox="0 0 16 16" aria-hidden><Point x={8} y={8} r={POINT} kind={{tone, look:"filled"}} /></svg>
    <strong className="mx-catalog-tone" style={{background:toneTint(tone), color:toneInk(tone)}}>Published</strong>
  </>;
  if (status) return <><StatusIcon status={status} /><strong>{human(picked)}</strong></>;
  if (entry === "tokens.stacking") return <div className="mx-catalog-stack">
    <Card>Page</Card>
    <Card style={{zIndex:"var(--mx-layer-shell)"}} aria-current={picked === "--mx-layer-shell"}>Filters</Card>
    <Card style={{zIndex:"var(--mx-layer-shell-pop)"}} aria-current={picked === "--mx-layer-shell-pop"}>Dialog</Card>
  </div>;
  if (entry === "tokens.phone") return <span>{PHONE_MEDIA}</span>;
  return <strong>{human(picked)}</strong>;
}

/** Start at actual size, even for long sets. Fit uses the full grid after the frame becomes visible. */
export function FoundationExamples({entry}: ExampleProps) {
  const definition = findEntry(entry);
  const tokens = definition?.sources.flatMap(source => source.symbols).filter(token => token.startsWith("--mx-")) ?? [];
  const page = useRef<HTMLDivElement>(null);
  const [bounds, measure] = useState<Bounds>({x: 0, y: 0, width: 0, height: 0});
  useEffect(() => {
    const node = page.current;
    if (!node) return;
    const observer = new ResizeObserver(([{contentRect: {width, height}}]) => {
      if (width && height) measure({x: node.offsetLeft, y: node.offsetTop, width, height});
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, [entry]);
  if (!definition || !tokens.length) return null;
  return <PanelPage title={definition.name}>
    <MaxitorCanvas label={definition.name} bounds={bounds} initialCamera={{x: 0, y: 0, zoom: 1}}>
      <div className="mx-catalog-token-page" ref={page}>
        <Tokens key={entry} entry={entry} tokens={tokens} bounds={bounds} />
      </div>
    </MaxitorCanvas>
  </PanelPage>;
}

function Tokens({entry, tokens, bounds}: {entry: string; tokens: string[]; bounds: Bounds}) {
  const {camera, viewport, show, toCanvas} = useCanvas();
  const palette = entry === "tokens.palette";
  const [picked, select] = useState(tokens[1] ?? tokens[0]);
  const [style, read] = useState<CSSStyleDeclaration | null>(null);
  const details = useRef<HTMLDivElement>(null);
  const [barTop, setBarTop] = useState(0);
  useEffect(() => {
    if (!viewport.width || !viewport.height) return;
    read(getComputedStyle(document.documentElement));
    const bar = details.current?.closest(".mx-shell")?.querySelector('[data-shell="bar"]');
    setBarTop(bar?.getBoundingClientRect().top ?? viewport.height);
  }, [viewport]);

  function reveal(button: HTMLButtonElement) {
    if (!button.matches(":focus-visible") || !details.current) return;
    const rect = button.getBoundingClientRect();
    const choice = details.current.getBoundingClientRect();
    const across = rect.left < 0 || rect.right > viewport.width;
    const down = rect.top < (palette ? 0 : choice.bottom) || rect.bottom > (palette ? choice.top : barTop);
    if (across || down) show(toCanvas({
      x: across ? rect.left + rect.width / 2 : viewport.width / 2,
      y: down ? rect.top + rect.height / 2 : viewport.height / 2,
    }));
  }

  // The chosen token stays inside its scene, like a list head, and the last row clears the zoom bar.
  const above = Math.max(0, -camera.y / camera.zoom - bounds.y);
  const below = barTop ? Math.max(0, bounds.y + bounds.height - (barTop - camera.y) / camera.zoom) : 0;
  const shift = palette ? -below : above;
  const choice = <div className="mx-catalog-chosen" ref={details} role="status"
    style={!bounds.height || !shift ? undefined : {
      transform: `translateY(clamp(calc(100% - ${bounds.height}px), ${shift}px, calc(${bounds.height}px - 100%)))`,
    }}>
    <Context entry={entry} picked={picked} index={tokens.indexOf(picked)} />
    <code>{picked}</code>
  </div>;

  return <>
    {!palette && choice}
    <div className={"mx-catalog-tokens" + (palette ? " palette" : "")}
      style={!palette && below ? {clipPath: `inset(0 0 ${below}px)`} : undefined}>
      {tokens.map(token => {
        const value = style?.getPropertyValue(token).trim() ?? "";
        const sample = swatch(token, value);
        return <button type="button" className="mx-catalog-token" key={token}
          title={token} aria-pressed={picked === token} onClick={() => select(token)} onFocus={event => reveal(event.currentTarget)}>
          <span style={sample}>{sample.background || sample.boxShadow ? null : token.startsWith("--mx-layer-") ? value : "Aa"}</span>
          <b>{human(token)}</b><code>{value}</code>
        </button>;
      })}
    </div>
    {palette && choice}
  </>;
}
