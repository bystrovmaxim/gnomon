"use client";
import { MaxitorCanvas } from "@maxitor/panel";
import { useEffect, useRef, useState, type ReactNode, type CSSProperties } from "react";

/** Start at readable 100%; content changes never silently refit the camera or resize text. */
export function AdminCanvas({ children, filters, layers = false, fullWidth = false, minWidth = 280 }: { children: ReactNode; filters: boolean; layers?: boolean; fullWidth?: boolean; minWidth?: number }) {
  const host = useRef<HTMLDivElement>(null);
  const scene = useRef<HTMLDivElement>(null);
  const [viewport, setViewport] = useState(0);
  const [bounds, setBounds] = useState({x:0, y:0, width:minWidth, height:700});
  useEffect(() => {
    if (!host.current) return;
    const element = host.current;
    const measure = () => setViewport(element.clientWidth);
    const observer = new ResizeObserver(measure);
    observer.observe(host.current); measure();
    return () => observer.disconnect();
  }, []);
  const phone = viewport <= 520;
  useEffect(() => {
    if (!scene.current) return;
    const element = scene.current;
    const measure = () => setBounds({x:0, y:0, width:element.offsetWidth, height:element.scrollHeight});
    const observer = new ResizeObserver(measure);
    observer.observe(scene.current); measure();
    return () => observer.disconnect();
  }, [Boolean(viewport)]);
  const left = filters && !phone ? 184 : 24;
  const top = layers ? (filters && phone ? 120 : 72) : filters && phone ? 72 : 24;
  const style = {
    width: `var(--mx-leader-viewport-width, ${viewport}px)`,
    "--admin-min-width": minWidth + "px",
    "--admin-max-width": fullWidth ? "100%" : "1100px",
  } as CSSProperties;
  return <div ref={host} className="admin-canvas-host">{viewport > 0 && (
    <MaxitorCanvas label="Administration canvas" bounds={bounds} initialCamera={{x:left, y:top, zoom:1}}>
      <div className="admin-layout" data-filters={filters || undefined} style={style}>
        <div ref={scene} className="admin-scene">{children}</div>
      </div>
    </MaxitorCanvas>
  )}</div>;
}
