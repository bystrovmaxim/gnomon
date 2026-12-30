"use client";

import { createContext, useContext, useEffect, useRef, useState } from "react";
import { usePanel } from "../PanelProvider";
import { cameraScope, type DialogFields, type DialogInput, type SharedCard } from "../protocol";
import { Card } from "./Card";
import { besideBox } from "../compare/place";

export type CardDetails = {
  title: string;
  detail?: string;
  /** The drawing renders its own interactive card. Share its anchor without a second local tooltip. */
  inline?: boolean;
};
export type CardReader = (anchor: string, kind: SharedCard["kind"]) => CardDetails | null;
export const CardsContext = createContext<{
  enabled: boolean;
  setEnabled: (enabled: boolean) => void;
  pin: (anchor: string | null) => void;
} | null>(null);

/** Respect the page's personal card switch in a drawing with interactive details. */
export function usePersonalCards() {
  return useContext(CardsContext);
}

/** Readers that let the shell draw the switch only need the current preference. */
export function usePersonalCardsEnabled(): boolean {
  return usePersonalCards()?.enabled ?? true;
}

export const SharedDialogContext = createContext<{
  publish: (anchor: string | null) => void;
  remote: string | null;
  fields: DialogFields | undefined;
  inputs?: DialogInput[];
  setFields: (snapshot: {anchor:string; fields:DialogFields} | undefined) => void;
} | null>(null);

/** Publish only the local dialog identity and resolve the leader's identity against local page data. */
export function useSharedDialog(anchor: string | null) {
  const context = useContext(SharedDialogContext);
  const publish = context?.publish;
  useEffect(() => {
    publish?.(anchor);
    return () => publish?.(null);
  }, [publish, anchor]);
  return context?.remote ?? null;
}

/** Only explicitly declared non-credential fields are eligible for a passive preview. */
export function useSharedDialogFields(anchor: string, fields?: DialogFields) {
  const context = useContext(SharedDialogContext);
  const publish = context?.setFields;
  const encoded = JSON.stringify(fields);
  useEffect(() => {
    publish?.(encoded ? {anchor, fields:JSON.parse(encoded)} : undefined);
    return () => publish?.(undefined);
  }, [publish, anchor, encoded]);
  return context?.remote === anchor ? context.fields : undefined;
}

/** Render approved text without putting it in local drafts or the outgoing card. */
export function useSharedDialogInputs(anchor: string) {
  const context = useContext(SharedDialogContext);
  return context?.remote === anchor ? context.inputs : undefined;
}

export function useAnchoredCards(read?: CardReader, switchable = true) {
  const {path, query, at, context, send, onCore, persistCardPreference} = usePanel();
  const scope = cameraScope(path, query, at, context.side);
  const [preference, setLocalEnabled] = useState(true);
  const enabled = !switchable || preference;
  useEffect(() => {
    if (!persistCardPreference) return;
    const restore = () => setLocalEnabled(sessionStorage.getItem("maxitor.personalCards") !== "off");
    restore();
    const sync = (event: StorageEvent) => { if (event.storageArea === sessionStorage && event.key === "maxitor.personalCards") restore(); };
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, [persistCardPreference]);
  const setEnabled = (on: boolean) => {
    setLocalEnabled(on);
    if (persistCardPreference) sessionStorage.setItem("maxitor.personalCards", on ? "on" : "off");
  };
  const [tapped, tap] = useState<string | null>(null);
  const [hovered, hover] = useState<string | null>(null);
  const [snapshot, setFields] = useState<{anchor:string; fields:DialogFields}>();
  const [dialog, publishDialog] = useState<string | null>(null);
  const [pinned, pin] = useState<string | null>(null);
  const fields = snapshot?.anchor === dialog ? snapshot?.fields : undefined;
  const [leader, setLeader] = useState<{scope: string; card: SharedCard | null; inputs?: DialogInput[]} | null>(null);
  const reader = useRef(read);
  reader.current = read;
  const supported = Boolean(read);
  useEffect(() => {
    hover(null);
    tap(null);
    if (!supported) return;
    const identify = (target: EventTarget | null) => {
      if (!(target instanceof Element) || target.closest("form, [contenteditable=true], [role=dialog], textarea, input")) return null;
      for (let node = target.closest("[data-room-anchor]"); node; node = node.parentElement?.closest("[data-room-anchor]") ?? null) {
        const key = node.getAttribute("data-room-anchor")!;
        if (reader.current?.(key, "tooltip")) return key;
      }
      return null;
    };
    let touchStart: {x:number; y:number} | null = null;
    let touchInput = false;
    const keyboard = () => { touchInput = false; tap(null); };
    const enter = (e: PointerEvent) => { if (e.pointerType !== "touch") hover(identify(e.target)); };
    const leave = (e: PointerEvent) => { if (e.pointerType !== "touch") hover(identify(e.relatedTarget)); };
    const down = (e: PointerEvent) => { touchInput = e.pointerType === "touch";
      if (!touchInput) tap(null);
      touchStart = touchInput ? {x:e.clientX, y:e.clientY} : null; };
    const up = (e: PointerEvent) => {
      if (touchStart && Math.hypot(e.clientX-touchStart.x, e.clientY-touchStart.y) < 6) {
        tap(identify(document.elementFromPoint(e.clientX, e.clientY)));
        hover(null);
      }
      touchStart = null;
    };
    const click = (e: PointerEvent) => {
      if (e.pointerType === "touch") tap(identify(document.elementFromPoint(e.clientX, e.clientY)));
    };
    const focus = (e: FocusEvent) => {
      if (!touchInput && e.target instanceof Element && e.target.matches(":focus-visible")) hover(identify(e.target));
    };
    const blur = (e: FocusEvent) => { if (!touchInput) hover(identify(e.relatedTarget)); };
    document.addEventListener("pointerover", enter);
    document.addEventListener("pointerout", leave);
    document.addEventListener("pointerdown", down, true);
    document.addEventListener("pointerup", up, true);
    document.addEventListener("click", click, true);
    document.addEventListener("keydown", keyboard, true);
    document.addEventListener("focusin", focus);
    document.addEventListener("focusout", blur);
    return () => {
      document.removeEventListener("pointerover", enter);
      document.removeEventListener("pointerout", leave);
      document.removeEventListener("pointerdown", down, true);
      document.removeEventListener("pointerup", up, true);
      document.removeEventListener("click", click, true);
      document.removeEventListener("keydown", keyboard, true);
      document.removeEventListener("focusin", focus);
      document.removeEventListener("focusout", blur);
    };
  }, [scope, supported]);
  const anchor = pinned ?? tapped ?? hovered;
  const kind = pinned ? "card" : "tooltip";
  const details = enabled && anchor ? read?.(anchor, kind) : null;
  const own = details ? anchor : null;
  useEffect(() => {
    send({type:"panel.card", scope, card:dialog ? {anchor:dialog, kind:"dialog", ...(fields ? {fields} : {})} : own ? {anchor:own, kind} : null});
  }, [scope, dialog, fields, own, kind, send]);
  useEffect(() => onCore(message => {
    if (message.type === "panel.leaderCard" && scope === message.scope) setLeader(message);
  }), [onCore, scope]);
  const remote = scope === leader?.scope ? leader.card : null;
  const local = own && !pinned && !details?.inline ? {anchor:own, kind} as SharedCard : null;
  return {enabled, setEnabled, pin, local, remote:remote?.kind === "dialog" ? null : remote,
    dialogs:{publish:publishDialog, setFields, inputs:remote?.kind === "dialog" ? leader?.inputs : undefined,
      fields:remote?.kind === "dialog" ? remote.fields : undefined, remote:remote?.kind === "dialog" ? remote.anchor : null}};
}

/** Keep passive overlays beside the viewer's rendered record as the canvas moves. */
export function AnchoredDetail({card, read, leader, offset}: {
  card: SharedCard; read: CardReader; leader: boolean; offset: boolean;
}) {
  const host = useRef<HTMLDivElement>(null);
  const details = read(card.anchor, card.kind);
  const {hidden} = usePanel();
  useEffect(() => {
    let frame: number;
    const place = () => {
      const overlay = host.current;
      const element = document.querySelector(`[data-room-anchor="${CSS.escape(card.anchor)}"]`);
      const box = element?.getBoundingClientRect();
      if (overlay) {
        const visible = box && !hidden().has(card.anchor) && box.width > 0 && box.height > 0
          && box.right > 0 && box.bottom > 0 && box.left < innerWidth && box.top < innerHeight;
        overlay.style.visibility = visible ? "visible" : "hidden";
        if (visible) {
          const pos = besideBox({left:0,top:0,right:innerWidth,bottom:innerHeight}, box, overlay.offsetWidth, overlay.offsetHeight);
          const top = offset ? Math.min(innerHeight - overlay.offsetHeight, pos.y + (overlay.parentElement?.querySelector<HTMLElement>('[data-card-source="personal"]')?.offsetHeight ?? 0) + 6) : pos.y;
          overlay.style.transform = `translate(${pos.x}px,${top}px)`;
        }
      }
      frame = requestAnimationFrame(place);
    };
    place();
    return () => cancelAnimationFrame(frame);
  }, [card.anchor, hidden, offset, Boolean(details)]);
  if (!details) return null;
  return <div ref={host} data-card-source={leader ? "leader" : "personal"} className="mx-anchor-detail" role="tooltip" aria-label={leader ? "Leader’s card" : "Your card"}>
    <Card head={<><small>{leader ? "Leader’s card" : "Your card"}</small>{details.title}</>}>{details.detail}</Card>
  </div>;
}
