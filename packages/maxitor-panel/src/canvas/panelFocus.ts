import { DRAG_DISTANCE } from "./anchors";
import type { PanelFocus } from "../protocol";

// Use the existing anchor contract. Never serialize a selector, a caption or a
// record from the document. The core checks each selection under both grants.
const record = "[data-room-anchor]";
const privateArea = '[data-private], [data-follow-private], [data-follow-preview], [hidden], [inert], [aria-hidden="true"]';
const chosen = '[aria-selected="true"], [data-selected="true"], [data-selected=""], [data-state="selected"]';
const legendControl = 'details[data-follow-legend], details[aria-label="Legend" i], details[aria-label="Легенда" i], [aria-controls][data-follow-legend], [aria-controls][aria-label="Legend" i], [aria-controls][aria-label="Легенда" i]';

function publicAnchor(node: Element | null) {
  if (!node || node.closest(privateArea)) return;
  const anchor = node.closest(record)?.getAttribute("data-room-anchor");
  if (anchor && /^[a-zA-Z0-9_.:-]{1,200}$/.test(anchor)) return anchor;
}

function legend(doc: Document) {
  const control = doc.querySelector(legendControl) ?? Array.from(doc.querySelectorAll("details")).find(details =>
    /^(legend|легенда)$/i.test(details.querySelector(":scope > summary")?.textContent?.trim() ?? ""));
  if (!control || control.closest(privateArea + ", " + record)) return;
  const native = control.tagName === "DETAILS";
  const node = native ? control : doc.getElementById(control.getAttribute("aria-controls") ?? "");
  const protectedArea = "[data-private],[data-follow-private],[data-follow-preview]," + record;
  if (!node || node.closest(protectedArea) || node.querySelector(protectedArea)) return;
  return {node, open:native ? control.hasAttribute("open") : control.getAttribute("aria-expanded") === "true"};
}

function changes(doc: Document, update: () => void) {
  const observer = new MutationObserver(records => {
    if (records.some(r => !r.target.parentElement?.closest(".mx-peer-layer") &&
        !(r.target as Element).closest?.(".mx-peer-layer"))) update();
  });
  observer.observe(doc.body, {subtree:true, childList:true, attributes:true, attributeFilter:[
    "data-room-anchor", "data-private", "data-follow-private", "aria-selected", "data-selected", "data-state",
    "aria-expanded", "aria-controls", "aria-label", "data-follow-legend", "hidden", "aria-hidden", "inert", "open",
  ]});
  return () => observer.disconnect();
}

// Ordinary anchored rows have no native selection styling. Use the same
// outline on both sides without changing the page's own selection or focus.
function highlight(doc: Document, attribute: string) {
  const style = doc.createElement("style");
  style.textContent = `[${attribute}] { outline: var(--mx-ring) solid var(--mx-palette-violet) !important; outline-offset: calc(-1 * var(--mx-ring)); }`;
  doc.head.append(style);
  let marked: Element | null = null;
  function mark(item: Element | null) {
    if (marked === item) return;
    marked?.removeAttribute(attribute);
    marked = item;
    item?.setAttribute(attribute, "");
  }
  return {mark, dispose: () => { mark(null); style.remove(); }};
}

export function observePanelFocus(doc: Document, publish: (value: PanelFocus | null) => void) {
  const outline = highlight(doc, "data-mx-shared-selection");
  let picked: Element | null = null;
  let previous = "";
  function update() {
    if (!picked?.isConnected || !publicAnchor(picked)) picked = null;
    const selected = Array.from(doc.querySelectorAll(chosen)).find(el => publicAnchor(el));
    const item = selected ?? picked;
    const selection = publicAnchor(item);
    outline.mark(selection ? item?.closest(record) ?? null : null);
    const state = legend(doc);
    const next = selection || state ? {selection, legend:state?.open} : null;
    const key = JSON.stringify(next);
    if (key === previous) return;
    previous = key;
    publish(next);
  }
  // MaxitorCanvas captures pointerup and click for panning. Remember the
  // actual press target and never turn a drag, pinch or cancel into a choice.
  let press: {id:number; x:number; y:number; target:Element; dragged:boolean} | undefined;
  function down(event: PointerEvent) {
    if (!event.isPrimary) {
      if (press) press.dragged = true;
    } else if (event.button === 0) {
      press = {id:event.pointerId, x:event.clientX, y:event.clientY, target:event.target as Element, dragged:false};
    }
  }
  function move(event: PointerEvent) {
    if (press && press.id === event.pointerId && Math.hypot(event.clientX - press.x, event.clientY - press.y) >= DRAG_DISTANCE) {
      press.dragged = true;
    }
  }
  function cancel() { press = undefined; }
  function choose(event: MouseEvent) {
    const start = event.detail ? press : undefined;
    cancel();
    if (start?.dragged) return;
    const target = start?.target ?? event.target as Element | null;
    if (event.button !== 0 || !target?.closest || target.closest(privateArea + ", input, textarea, select, [contenteditable]")) return;
    if (!target.closest(record + ", .mx-canvas-scene") && !target.matches(".mx-canvas")) return;
    const item = target.closest(record);
    // A semantic selection belongs to the page. Plain anchored rows also work
    // in installed panels which have no separate selection API.
    picked = item?.matches("[aria-selected], [data-selected], [data-state]") ? null : item;
    update();
  }
  const abort = new AbortController();
  const options = {capture:true, passive:true, signal:abort.signal};
  doc.addEventListener("pointerdown", down, options);
  doc.addEventListener("pointermove", move, options);
  doc.addEventListener("pointerup", move, options);
  doc.addEventListener("pointercancel", cancel, options);
  doc.addEventListener("click", choose, options);
  const stop = changes(doc, update);
  update();
  return () => {
    stop();
    abort.abort();
    outline.dispose();
    publish(null);
  };
}

// Only decorate the viewer's own authorized elements. Never click a control,
// change a page's selection, set details.open, or dispatch a toggle event.
export function reflectPanelFocus(doc: Document, focus: PanelFocus) {
  const style = doc.createElement("style");
  style.textContent = `
    details[data-mx-leader-legend="open"]::details-content { content-visibility: visible !important; }
    details[data-mx-leader-legend="closed"]::details-content { content-visibility: hidden !important; }
    details[data-mx-leader-legend="open"] > summary { list-style-type: disclosure-open; }
    details[data-mx-leader-legend="closed"] > summary { list-style-type: disclosure-closed; }
    [data-mx-leader-legend="closed"]:not(details) { display: none !important; }
    [data-mx-leader-legend="open"]:not(details) { display: revert !important; }
  `;
  doc.head.append(style);
  const outline = highlight(doc, "data-mx-leader-selection");
  let key: Element | null = null;
  function update() {
    const item = focus.selection && doc.querySelector(`[data-room-anchor="${CSS.escape(focus.selection)}"]`);
    outline.mark(item && publicAnchor(item) === focus.selection ? item : null);
    const panel = focus.legend === undefined ? null : legend(doc)?.node ?? null;
    if (panel !== key) {
      key?.removeAttribute("data-mx-leader-legend");
      key = panel;
      key?.setAttribute("data-mx-leader-legend", focus.legend ? "open" : "closed");
    }
  }
  const stop = changes(doc, update);
  update();
  return () => {
    stop();
    outline.dispose();
    key?.removeAttribute("data-mx-leader-legend");
    style.remove();
  };
}
