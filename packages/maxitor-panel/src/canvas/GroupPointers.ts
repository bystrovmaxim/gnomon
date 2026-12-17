import { CANVAS_BACKGROUND, PANEL_VIEWPORT, type AnchorPoint, type PeerPoint } from "../protocol";
import { initials } from "../content/list";
import { ANCHOR_ATTRIBUTE, fractionAt, pointerPlacement } from "./anchors";

// A press is projected just like the pointer but stays at its own point when
// the mouse moves. Match the ERD's two 44 px rings and reduced-motion cue.
function ripple(doc: Document, node: HTMLElement, ttl: number) {
  const reduced = doc.defaultView!.matchMedia("(prefers-reduced-motion: reduce)").matches;
  for (const delay of [0, 120]) {
    const ring = doc.createElement("span");
    ring.style.cssText = "position:absolute;box-sizing:border-box;left:calc(-1 * var(--mx-control-sm));top:calc(-1 * var(--mx-control-sm));width:calc(2 * var(--mx-control-sm));height:calc(2 * var(--mx-control-sm));border:var(--mx-ring) solid var(--peer-color);border-radius:50%;opacity:0";
    node.append(ring);
    if (reduced) ring.style.opacity = "0.5";
    else {
      const animation = ring.animate([
        {transform:"scale(0.2)", opacity:0.7}, {transform:"scale(1)", opacity:0},
      ], {duration:700 - delay, delay, easing:"ease-out", fill:"forwards"});
      animation.currentTime = 700 - ttl;
    }
  }
}

// The core attaches this to the same-origin document while this pane participates.
// Capture at the document so crossing a child, portal or fixed toolbar is not a leave.
export function watchGroupPointers(
  doc: Document,
  send: (point: AnchorPoint | null, click?: boolean) => void,
  colourOf: (person: string) => string = () => "var(--mx-palette-violet)",
) {
  const win = doc.defaultView!;
  const overlay = doc.createElement("div");
  overlay.className = "mx-peer-layer";
  overlay.ariaHidden = "true";
  overlay.inert = true;
  overlay.style.cssText = "position:fixed;inset:0;pointer-events:none;overflow:hidden;z-index:calc(var(--mx-layer-shell-pop, 35) + 1)";
  doc.body.append(overlay);
  const peers = new Map<string, {row: PeerPoint; node: HTMLSpanElement; expires: number}>();
  let frame = 0, expiry = 0, timer = 0, renew = 0, lastSent = -Infinity;
  let pointer: {x: number; y: number} | null = null;
  let previous: string | undefined;
  const abort = new AbortController();

  function scene() {
    return doc.querySelector<HTMLElement>('.mx-canvas[data-active-projection="true"] > .mx-canvas-scene')
      ?? doc.querySelector<HTMLElement>(".mx-canvas:not([data-active-projection]) > .mx-canvas-scene");
  }
  function location(): AnchorPoint | null {
    if (!pointer) return null;
    const {x, y} = pointer;
    const target = doc.elementFromPoint(x, y);
    if (!target || target.closest('[data-follow-private], [data-private], input[type=password], [autocomplete=one-time-code]')) return null;
    if (target.closest('.mx-canvas[data-active-projection="false"]')) return null;
    const record = target.closest(`[${ANCHOR_ATTRIBUTE}]`);
    if (record) {
      const anchor = record.getAttribute(ANCHOR_ATTRIBUTE);
      const part = fractionAt(record.getBoundingClientRect(), x, y);
      // Never downgrade a protected or malformed record to page coordinates.
      return anchor && part ? {anchor, ...part} : null;
    }
    const canvas = target.closest(".mx-canvas");
    const picture = scene();
    if (canvas && picture && (target === canvas || picture.contains(target))) {
      const rect = canvas.getBoundingClientRect();
      const matrix = new DOMMatrix(win.getComputedStyle(picture).transform).inverse();
      const point = matrix.transformPoint({x:x - rect.left, y:y - rect.top});
      return {anchor:CANVAS_BACKGROUND, x:point.x, y:point.y};
    }
    return {anchor:PANEL_VIEWPORT, x, y};
  }

  function flush() {
    timer = 0;
    const point = location();
    const key = JSON.stringify(point);
    if (key === previous && (!point || performance.now() - lastSent < 3900)) return;
    previous = key;
    lastSent = performance.now();
    send(point);
    window.clearTimeout(renew);
    // Re-resolve the hit and its access grant before the ten-second stale-report deadline.
    if (point) renew = window.setTimeout(report, 4000);
  }
  function report() {
    if (!timer) timer = window.setTimeout(flush, Math.max(0, Math.ceil(lastSent + 50 - performance.now())));
  }
  function move(event: PointerEvent) {
    pointer = {x:event.clientX, y:event.clientY};
    report();
  }
  function press(event: PointerEvent) {
    move(event);
    if (event.button !== 0 || event.pointerType === "touch") return;
    const point = location();
    if (point) send(point, true);
  }
  function leave() {
    pointer = null;
    report();
  }

  function paint() {
    frame = 0;
    window.clearTimeout(expiry);
    const now = performance.now();
    let deadline = Infinity;
    const picture = scene();
    const canvas = picture?.closest(".mx-canvas")?.getBoundingClientRect();
    const transform = picture && new DOMMatrix(win.getComputedStyle(picture).transform);
    const geometry = new Map<string, DOMRect | undefined>();
    for (const [id, peer] of peers) {
      if (now >= peer.expires) {
        peer.node.remove();
        peers.delete(id);
        continue;
      }
      deadline = Math.min(deadline, peer.expires);
      const point = peer.row.point!;
      let x = point.x, y = point.y;
      if (point.anchor === CANVAS_BACKGROUND) {
        if (!canvas || !transform) { peer.node.hidden = true; continue; }
        x = canvas.left + transform.e + transform.a * point.x;
        y = canvas.top + transform.f + transform.d * point.y;
      } else if (point.anchor !== PANEL_VIEWPORT) {
        if (!geometry.has(point.anchor)) {
          const element = doc.querySelector(`[${ANCHOR_ATTRIBUTE}="${CSS.escape(point.anchor)}"]`);
          geometry.set(point.anchor, element?.getBoundingClientRect());
        }
        const rect = geometry.get(point.anchor);
        if (!rect?.width || !rect.height) { peer.node.hidden = true; continue; }
        x = rect.left + rect.width * point.x;
        y = rect.top + rect.height * point.y;
      }
      const at = pointerPlacement(x, y, win.innerWidth, win.innerHeight);
      const {node, row} = peer;
      if (row.click) {
        if (node.hidden !== (at.angle !== null)) node.hidden = at.angle !== null;
        node.style.transform = `translate(${x}px,${y}px)`;
        continue;
      }
      if (node.hidden) node.hidden = false;
      node.style.transform = `translate(${at.x}px,${at.y}px)`;
      // Keep the same pointer node through edge transitions. Point the production
      // glyph outwards and keep the initials upright, towards the viewport centre.
      if (at.angle !== null) {
        const label = node.firstElementChild as HTMLElement;
        if (!node.hasAttribute("data-edge")) {
          node.dataset.edge = "";
          label.textContent = initials(row.name ?? "");
          label.style.cssText = "position:absolute;left:0;top:0;display:grid;place-items:center;width:var(--mx-control-sm);height:var(--mx-control-sm);border-radius:var(--mx-radius-round);background:var(--peer-color);color:var(--mx-on-ink);text-shadow:none;box-shadow:var(--mx-shadow-float)";
        }
        node.style.transform += ` rotate(${at.angle + 135}deg)`;
        label.style.transform = `translate(var(--mx-space-2),var(--mx-space-2)) rotate(${-at.angle - 135}deg)`;
      } else if (node.hasAttribute("data-edge")) {
        delete node.dataset.edge;
        const label = node.firstElementChild as HTMLElement;
        label.style.cssText = "";
        label.textContent = row.name ?? "";
      }
      if (node.dataset.sequence !== String(row.seq)) node.dataset.sequence = String(row.seq);
    }
    if (Number.isFinite(deadline)) expiry = window.setTimeout(schedule, Math.ceil(deadline - now));
  }
  function schedule() {
    if (peers.size && !frame) frame = requestAnimationFrame(paint);
  }
  function receive(rows: PeerPoint[]) {
    if (abort.signal.aborted) return;
    for (const row of rows) {
      const key = row.click ? `click:${row.id}` : row.id;
      const was = peers.get(key);
      if (was && was.row.seq >= row.seq) continue;
      if (!row.point) { was?.node.remove(); peers.delete(key); continue; }
      if (row.click) was?.node.remove();
      const node = !row.click && was ? was.node : doc.createElement("span");
      if (!was || row.click) {
        // Do not flash at the origin before the first projection.
        node.hidden = true;
        if (row.click) {
          node.className = "mx-peer-click";
          node.style.cssText = "position:absolute;top:0;left:0;pointer-events:none";
          ripple(doc, node, row.ttl!);
        } else {
          node.className = "mx-peer-pointer";
          const label = doc.createElement("span");
          label.textContent = row.name ?? "";
          node.append(label);
        }
        node.dataset.person = row.id;
        // Compositing a rotated edge marker into a fractional dialog boundary
        // changes that boundary's pixels. Move only the marker's own layer.
        node.style.willChange = "transform";
        node.style.transformOrigin = "0 0";
        node.style.setProperty("--peer-color", colourOf(row.id));
        overlay.append(node);
      }
      peers.set(key, {row, node, expires:performance.now() + (row.ttl ?? 0)});
    }
    schedule();
  }
  function layoutChanged() {
    if (pointer) report();
    schedule();
  }
  const layout = new MutationObserver(records => {
    if (records.some(record => !overlay.contains(record.target))) layoutChanged();
  });
  layout.observe(doc.body, {childList:true, subtree:true, characterData:true, attributes:true,
    attributeFilter:["style", "class", "hidden", "open", "data-room-anchor", "data-private", "data-follow-private"]});
  const options = {capture:true, passive:true, signal:abort.signal};
  win.addEventListener("resize", layoutChanged, options);
  doc.addEventListener("scroll", layoutChanged, options);
  doc.addEventListener("pointermove", move, options);
  doc.addEventListener("pointerdown", press, options);
  doc.addEventListener("pointercancel", leave, options);
  doc.addEventListener("pointerleave", leave, {signal:abort.signal});

  function dispose() {
    abort.abort();
    window.clearTimeout(timer);
    window.clearTimeout(renew);
    window.clearTimeout(expiry);
    cancelAnimationFrame(frame);
    layout.disconnect();
    peers.clear();
    overlay.remove();
  }
  return {receive, dispose};
}
