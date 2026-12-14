"use client";

import { useEffect, useRef, type RefObject } from "react";
import { usePanelOrNull } from "../PanelProvider";
import type { AnchorPoint, PeerPoint } from "../protocol";
import { ANCHOR_ATTRIBUTE, fractionAt } from "./anchors";

export function GroupPointers({field, scope}: {field: RefObject<HTMLDivElement | null>; scope: string}) {
  const layer = useRef<HTMLDivElement>(null);
  const panel = usePanelOrNull();
  const send = panel?.send, listen = panel?.onCore;
  useEffect(() => {
    const canvas = field.current, overlay = layer.current;
    if (!canvas || !overlay || !listen || !send) return;
    let enabled = false, frame = 0, timer = 0, lastSent = -Infinity;
    let next: AnchorPoint | null = null, previous: string | undefined;
    let expiry = 0;
    const peers = new Map<string, {row: PeerPoint; node: HTMLSpanElement; expires: number}>();

    function clear() {
      overlay!.replaceChildren();
      peers.clear();
      window.clearTimeout(expiry);
      window.clearTimeout(timer);
      timer = 0;
      previous = undefined;
      cancelAnimationFrame(frame);
      frame = 0;
    }
    function paint() {
      frame = 0;
      window.clearTimeout(expiry);
      if (!peers.size) return;
      const now = performance.now();
      let deadline = Infinity;
      const origin = canvas!.getBoundingClientRect();
      const geometry = new Map<string, DOMRect | undefined>();
      for (const [id, peer] of peers) {
        if (now >= peer.expires) {
          peer.node.remove(); peers.delete(id); continue;
        }
        deadline = Math.min(deadline, peer.expires);
        const point = peer.row.point!;
        if (!geometry.has(point.anchor)) {
          const element = canvas!.querySelector(`[${ANCHOR_ATTRIBUTE}="${CSS.escape(point.anchor)}"]`);
          geometry.set(point.anchor, element?.getBoundingClientRect());
        }
        const rect = geometry.get(point.anchor);
        const x = rect ? rect.left - origin.left + rect.width * point.x : -1;
        const y = rect ? rect.top - origin.top + rect.height * point.y : -1;
        peer.node.hidden = !rect?.width || !rect.height || x < 0 || y < 0 || x >= origin.width || y >= origin.height;
        if (!peer.node.hidden) {
          peer.node.style.transform = `translate(${x}px,${y}px)`;
          const sequence = String(peer.row.seq);
          if (peer.node.dataset.sequence !== sequence) peer.node.dataset.sequence = sequence;
        }
      }
      if (Number.isFinite(deadline)) expiry = window.setTimeout(schedule, Math.ceil(deadline - now));
    }
    function schedule() {
      if (peers.size && !frame) frame = requestAnimationFrame(paint);
    }
    const unwatch = listen(message => {
      if (message.type !== "panel.peers" || message.scope !== scope) return;
      enabled = message.enabled;
      if (message.reset || !enabled) clear();
      if (!enabled) return;
      for (const row of message.rows) {
        const was = peers.get(row.id);
        if (was && was.row.seq >= row.seq) continue;
        if (!row.point) { was?.node.remove(); peers.delete(row.id); continue; }
        const node = was?.node ?? document.createElement("span");
        if (!was) {
          node.className = "mx-peer-pointer";
          node.dataset.person = row.id;
          node.textContent = row.name ?? "";
          let hue = 0;
          for (const c of row.id) hue = (31 * hue + c.charCodeAt(0)) >>> 0;
          node.style.setProperty("--peer-color", `hsl(${hue % 360} 67% 36%)`);
          overlay.append(node);
        }
        peers.set(row.id, {row, node, expires:performance.now() + (row.ttl ?? 0)});
      }
      schedule();
    });
    function flush() {
      timer = 0;
      const key = JSON.stringify(next);
      if (!enabled || key === previous) return;
      previous = key; lastSent = performance.now();
      send!({type:"panel.motion", scope, point:next});
    }
    function move(event: PointerEvent) {
      if (!enabled) return;
      const target = event.type === "pointerleave" ? null : document.elementFromPoint(event.clientX, event.clientY);
      const el = target?.closest(`[${ANCHOR_ATTRIBUTE}]`);
      const anchor = el?.getAttribute(ANCHOR_ATTRIBUTE);
      const xy = el && canvas!.contains(el) && !target?.closest("input,textarea,[contenteditable=true]")
        ? fractionAt(el.getBoundingClientRect(), event.clientX, event.clientY) : null;
      next = anchor && xy ? {anchor,...xy} : null;
      if (!timer) timer = window.setTimeout(flush, Math.max(0, lastSent + 50 - performance.now()));
    }
    const scene = canvas.querySelector(".mx-canvas-scene");
    const layout = new MutationObserver(schedule);
    const size = new ResizeObserver(schedule);
    size.observe(canvas);
    if (scene) {
      size.observe(scene);
      layout.observe(scene, {attributes:true, childList:true, subtree:true, characterData:true});
    }
    canvas.addEventListener("scroll", schedule, true);
    canvas.addEventListener("pointermove", move);
    canvas.addEventListener("pointerdown", move);
    canvas.addEventListener("pointerleave", move);
    return () => {
      unwatch(); clear();
      size.disconnect(); layout.disconnect();
      canvas.removeEventListener("scroll", schedule, true);
      canvas.removeEventListener("pointermove", move);
      canvas.removeEventListener("pointerdown", move);
      canvas.removeEventListener("pointerleave", move);
    };
  }, [field, scope, send, listen]);
  return <div ref={layer} aria-hidden="true" className="mx-peer-layer" />;
}
