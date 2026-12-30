import { useEffect, useMemo, useRef, useState } from "react";
import { MaxitorCanvas, PanelPage, PersonDisk, useCanvas } from "@maxitor/panel";
import { FIT_MARGIN } from "../../../packages/maxitor-panel/src/canvas/camera";
import type { Entry } from "./catalog";

const names = ["Anna Meyer", "Sam Reed", "Yuri Tan", "Linda Park", "Kim Chen", "Mia Ivanova", "Alex Kim", "Omar Ali"];
const human = (token: string) => token.replace(/^--mx-(palette-)?/, "").replaceAll("-", " ");

export function Foundations({ entry }: { entry: Entry }) {
  const page = useRef<HTMLDivElement>(null);
  const [bounds, measure] = useState({ x: 0, y: 0, width: 0, height: 0 });
  useEffect(() => {
    const observer = new ResizeObserver(([{ contentRect: { width, height } }]) => measure({ x: 0, y: 0, width, height }));
    observer.observe(page.current!);
    return () => observer.disconnect();
  }, []);
  // Start at actual size, even for long sets. Fit uses the full extent of the token grid.
  return <PanelPage title={entry.name}>
    <MaxitorCanvas label={entry.name} bounds={bounds} initialCamera={{ x: FIT_MARGIN, y: FIT_MARGIN, zoom: 1 }}>
      <div className="mx-catalog-token-page" ref={page} style={{ width: `calc(100vw - ${FIT_MARGIN * 2}px)` }}>
        <Tokens entry={entry} height={bounds.height} />
      </div>
    </MaxitorCanvas>
  </PanelPage>;
}

function Tokens({ entry, height }: { entry: Entry; height: number }) {
  const { camera, viewport, show, toCanvas } = useCanvas();
  const tokens = useMemo(() => {
    const root = getComputedStyle(document.documentElement);
    return entry.sources.flatMap(s => s.symbols).filter(t => t.startsWith("--mx-")).map(token => ({
      token, value: root.getPropertyValue(token).trim(),
    }));
  }, [entry]);
  const [picked, select] = useState(tokens.length > 1 ? 1 : 0);
  const palette = entry.id === "tokens.palette";
  const details = useRef<HTMLDivElement>(null);
  const [barTop, setBarTop] = useState(0);
  useEffect(() => {
    const bar = details.current?.closest(".mx-shell")?.querySelector('[data-shell="bar"]');
    setBarTop(bar?.getBoundingClientRect().top ?? viewport.height);
  }, [viewport]);
  if (!tokens.length) return <div>{entry.states.join(" · ")}</div>;

  function reveal(button: HTMLButtonElement) {
    if (!button.matches(":focus-visible")) return;
    const rect = button.getBoundingClientRect();
    const choice = details.current!.getBoundingClientRect();
    const across = rect.left < 0 || rect.right > viewport.width;
    const down = rect.top < (palette ? 0 : choice.bottom) || rect.bottom > (palette ? choice.top : barTop);
    if (across || down) show(toCanvas({
      x: across ? rect.left + rect.width / 2 : viewport.width / 2,
      y: down ? rect.top + rect.height / 2 : viewport.height / 2,
    }));
  }

  // As in the panel's long lists, the head follows the viewport within the scene.
  const above = Math.max(0, -camera.y / camera.zoom);
  const below = barTop ? Math.max(0, height - (barTop - camera.y) / camera.zoom) : 0;
  const shift = palette ? -below : above;
  const token = tokens[picked].token;
  const choice = <div className="mx-catalog-chosen" ref={details} role="status"
    style={!height || !shift ? undefined : { transform: `translateY(clamp(calc(100% - ${height}px), ${shift}px, calc(${height}px - 100%)))` }}>
    {palette && <PersonDisk name={names[picked]} colour={human(token)} />}
    <strong>{palette ? names[picked] : human(token)}</strong>
    <code>{token}</code>
  </div>;

  return <>
    {!palette && choice}
    <div className={"mx-catalog-tokens" + (palette ? " palette" : "")}
      style={!palette && below ? { clipPath: `inset(0 0 ${below}px)` } : undefined}>
      {tokens.map(({ token, value }, i) => {
        const color = CSS.supports("color", value);
        const style = color ? { background: value } : token.includes("radius") ? { background: "var(--mx-sidebar)", borderRadius: value, border: "var(--mx-line-width) solid var(--mx-faint)" } :
          token.includes("shadow") ? { background: "var(--mx-surface)", boxShadow: value } :
          token.includes("space") ? { background: "var(--mx-palette-blue)", height: value } :
          token.includes("text") ? { fontSize: value, minHeight: value } : token.includes("weight") ? { fontWeight: value } :
          token === "--mx-font" || token === "--mx-mono" ? { fontFamily: value } : {};
        return <button type="button" className="mx-catalog-token" key={token} title={token} aria-pressed={picked === i}
          onClick={() => select(i)} onFocus={event => reveal(event.currentTarget)}>
          <span style={style}>{color || token.includes("radius") || token.includes("shadow") || token.includes("space") ? null : "Aa"}</span>
          <b>{human(token)}</b><code>{value}</code>
        </button>;
      })}
    </div>
    {palette && choice}
  </>;
}
