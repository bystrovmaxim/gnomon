import { MAX_BOXES, MAX_DEPTH, MAX_PAINTS, MAX_WINDOWS, paintOf, validLayout, windowScope } from "./contract";
import type { Field, FormPreview, Rect, Surface, WindowBox, WindowLayout } from "./contract";
import { sharedEditors } from "./editorPaint";
import { publicCaptions } from "./captions";

// Keep provenance across reconnects without retaining field values or removed nodes.
const blank = new WeakSet<Element>();
const sensitive = new WeakSet<Element>();
const privateLabel = /pass(?:word|code|phrase|wd)|(?:^|[^a-z])(?:pin|otp|totp|cvv|cvc|code|2fa|mfa)(?:$|[^a-z])|verification|one.?time|secret|token|api.?key|парол|код|секрет/i;
const secretValue = /:\/\/[^/\s]*@|[?&](?:password|token|key|code|signature|auth|access_token)=|bearer\s+/i;
const controls = 'input, textarea, select, [contenteditable="true"], [contenteditable=""]';
const popups = '[data-follow-window], [role="tooltip"]:not(.mx-anchor-detail), dialog[open], [role="dialog"], [role="alertdialog"], [role="menu"], [role="listbox"], [popover]:popover-open, .mx-bar-menu, .mx-filters:not(.folded)';
const privateArea = '[data-follow-preview], [data-private], [data-follow-private], [aria-hidden="true"], [hidden], [inert]';

function labelOf(element: HTMLElement) {
  const label = (element as HTMLInputElement).labels?.[0] ?? element.closest("label");
  const named = element.getAttribute("aria-labelledby")?.split(/\s+/)
    .map(id => {
      const node = element.ownerDocument.getElementById(id);
      return node && !node.closest(privateArea) && !node.querySelector(privateArea) ? node.textContent : "";
    }).join(" ");
  const text = label && Array.from(label.childNodes).find(node => node.nodeType === 3)?.textContent;
  return (element.getAttribute("aria-label") || named || text || element.getAttribute("placeholder") || element.getAttribute("name") || "").trim().slice(0, 160);
}

function fieldOf(element: HTMLElement, anchored: boolean): Field | null {
  if (element.closest(privateArea) || element.querySelector(privateArea)) return null;
  const label = labelOf(element);
  const identifiers = [label, (element as HTMLInputElement).labels?.[0]?.innerText, element.id, element.getAttribute("name"), element.getAttribute("autocomplete"),
    element.getAttribute("placeholder"), element.getAttribute("aria-labelledby")].join(" ");
  if (privateLabel.test(identifiers) || /authcode|securitycode|pincode|verifycode|accesscode|oneTimeCode/i.test(identifiers)) {
    sensitive.add(element);
  }
  if (sensitive.has(element) || secretValue.test(label)) return null;
  if (element.matches(':autofill, [autocomplete*="cc-"], [autocomplete="webauthn"]')) return null;
  const input = element as HTMLInputElement;
  if (element.tagName === "INPUT") {
    if (input.type === "password") sensitive.add(element);
    if (input.type === "checkbox" || input.type === "radio") {
      return {kind:input.type, label, value:String(input.checked)};
    }
    if (!["text", "email", "search", "tel", "url", "number", "date", "time"].includes(input.type)) return null;
  }
  if (element.tagName === "SELECT") {
    const value = (element as HTMLSelectElement).selectedOptions[0]?.label ?? "";
    return value.length <= 512 && !secretValue.test(value) ? {kind:"select", label, value} : null;
  }
  const value = element.isContentEditable ? element.innerText : input.value;
  if (typeof value !== "string") return null;
  if (!value) blank.add(element);
  // Never copy a prefilled private editor. A record editor requires a grant at both ends.
  if (!blank.has(element) && !anchored) return null;
  if (value.length > 20000 || Array.from(value).length > 10000) return null;
  if (secretValue.test(value)) return null;
  const kind = element.tagName === "TEXTAREA" || element.isContentEditable ? "textarea" : "text";
  return {kind, label, value};
}

const actions = 'button, [role=menuitem], [role=option]';
const skip = 'script, style, link, meta, template, noscript, svg, iframe, object, embed, video, audio, img, canvas';
function anchorOf(element: HTMLElement) {
  return element.closest<HTMLElement>("[data-room-anchor]")?.dataset.roomAnchor;
}

function titleOf(root: HTMLElement) {
  // The receiving record renderer gets names only from its own authorized page.
  if (root.querySelector("[data-follow-renderer]") && !root.querySelector("[data-follow-fields]")) return "Dialog";
  const heading = root.querySelector<HTMLElement>(".mx-dialog-title, h2, h3");
  const headingText = heading && visible(heading) && !heading.querySelector(privateArea) &&
    anchorOf(heading) === anchorOf(root) ? heading.textContent : null;
  const text = (root.getAttribute("aria-label") || headingText
    || (root.matches(controls) ? labelOf(root) : "") || (root.matches('dialog,[role=dialog]') ? "Dialog" : "Menu")).trim();
  return privateLabel.test(text) || secretValue.test(text) ? "" : text.slice(0, 160);
}

function visible(node: HTMLElement) {
  return !node.closest(privateArea) && node.getClientRects().length > 0 &&
    node.checkVisibility({visibilityProperty:true, opacityProperty:true});
}

function rectOf(rect: DOMRect, parent?: HTMLElement): Rect {
  if (!parent) return [rect.x, rect.y, rect.width, rect.height];
  const origin = parent.getBoundingClientRect();
  return [rect.x - origin.x + parent.scrollLeft - parent.clientLeft,
    rect.y - origin.y + parent.scrollTop - parent.clientTop, rect.width, rect.height];
}

function windowKind(root: HTMLElement) {
  if (root.querySelector("[data-follow-renderer]")) return "native";
  if (root.matches(controls)) return "editor";
  return root.matches('dialog, [role=dialog], [role=alertdialog], [data-follow-window="dialog"]') ? "dialog" : "menu";
}

function snapshot(doc: Document, header: boolean, changed: () => void, bounds: Set<Element>,
  editors: ReturnType<typeof sharedEditors>): FormPreview | null {
  const win = doc.defaultView;
  if (!win) return null;
  const windows = Array.from(doc.querySelectorAll<HTMLElement>(header ? ".mx-dialog" : popups))
    .filter(node => !node.matches(".mx-diff-card") && visible(node));
  const layer = (node: HTMLElement) => node.matches(":modal, :popover-open") ? Infinity : Number(win.getComputedStyle(node).zIndex) || 0;
  windows.sort((a, b) => a.contains(b) ? -1 : b.contains(a) ? 1 : layer(a) - layer(b));
  const focused = doc.activeElement as HTMLElement | null;
  if (!windows.length && !header && focused?.matches(controls) && visible(focused) &&
      !(focused.matches('input[type="search"]') && focused.closest(".directory-toolbar"))) windows.push(focused);
  const top = windows.at(-1);
  if (!top) return null;
  const title = titleOf(top);
  if (!title) return null;
  const anchor = anchorOf(top);
  const kind = windowKind(top);
  if (header && kind !== "native") return null;
  const result: FormPreview = {kind:kind === "native" ? "fields" : kind, title, anchor, fields:[], actions:[]};
  const layout: WindowLayout = {version:1, boxes:[], paints:[]};
  const paints = new Map<string, number>();
  let full = true;
  let captions: Set<string> | undefined;

  function paint(style: CSSStyleDeclaration) {
    const description = paintOf(style);
    const id = JSON.stringify(description);
    const existing = paints.get(id);
    if (existing !== undefined) return existing;
    if (paints.size >= MAX_PAINTS) { full = false; return undefined; }
    paints.set(id, layout.paints.length);
    return layout.paints.push(description) - 1;
  }

  function fieldIndex(element: HTMLElement) {
    if (result.fields.length >= 32 || anchorOf(element) !== anchor || !visible(element)) return undefined;
    const field = fieldOf(element, !!anchor);
    if (field) return result.fields.push(field) - 1;
  }

  function caption(element: HTMLElement, raw: string) {
    if (!raw.trim() || raw.length > 512 || privateLabel.test(raw) || secretValue.test(raw)) return;
    if (element.matches(actions + ", .mx-dialog-title, label, legend, [data-follow-text]") ||
        element.closest(actions)) return raw;
    captions ??= publicCaptions(doc, changed);
    if (captions.has(raw)) return raw;
  }

  function measure(node: HTMLElement, index: number, depth: number) {
    const box = layout.boxes[index];
    const style = win!.getComputedStyle(node);
    if (box.parent === undefined && style.transform !== "none") {
      // Retain centring as a transform so half a layout unit survives browser rounding.
      const matrix = new DOMMatrixReadOnly(style.transform);
      if (matrix.a === 1 && matrix.d === 1 && Math.abs(matrix.e + box.rect[2] / 2) < .01 &&
          Math.abs(matrix.f + box.rect[3] / 2) < .01) box.centered = true;
    }
    if (node.scrollTop || node.scrollLeft) box.scroll = [node.scrollLeft, node.scrollTop];
    if (box.kind === "native") {
      box.paint = paint(style);
      box.viewport = win!.innerWidth;
      box.extent = node.querySelector("[data-follow-renderer]")!.getBoundingClientRect().height;
      // The local renderer already supplies all authorized record values and actions.
      if (header || node.querySelector("[data-follow-fields]")) {
        for (const input of node.querySelectorAll<HTMLElement>(controls)) {
          const index = fieldIndex(input);
          if (index === undefined || input !== focused) continue;
          const field = result.fields[index];
          if (field.kind === "text" || field.kind === "textarea") field.focusScroll = [input.scrollLeft, input.scrollTop];
        }
      }
      return;
    }
    if (node.matches(controls)) {
      const field = fieldIndex(node);
      if (field === undefined) {
        delete box.scroll;
        return;
      }
      const {kind} = result.fields[field];
      if (kind === "text" || kind === "textarea") editors.prepare(node);
      const target: WindowBox = {kind:"field", rect:box.rect, paint:paint(style), scroll:box.scroll, field};
      if (node.matches(":disabled")) target.disabled = true;
      const placeholder = node.getAttribute("placeholder");
      if (placeholder && placeholder.length <= 160 && !secretValue.test(placeholder)) target.placeholder = placeholder;
      if (box.kind === "editor") {
        delete box.scroll;
        target.parent = index;
        target.rect = [0, 0, box.rect[2], box.rect[3]];
        layout.boxes.push(target);
      } else Object.assign(box, target);
      bounds.add(node);
      return;
    }
    box.paint = paint(style);
    if (node.matches(actions) && box.parent !== undefined) {
      box.kind = "button";
      if (node.matches(':disabled, [aria-disabled="true"]')) box.disabled = true;
      const label = (node.getAttribute("aria-label") || node.innerText).trim();
      if (label && label.length <= 100 && !privateLabel.test(label) && !secretValue.test(label) &&
          !node.querySelector(privateArea + ", [data-room-anchor], " + controls) && result.actions.length < 80) {
        result.actions.push(label);
      }
    }
    if (node.childNodes.length === 1 && node.firstChild?.nodeType === 3) {
      box.text = caption(node, node.firstChild.textContent ?? "");
      return;
    }
    for (const child of node.childNodes) {
      if (layout.boxes.length >= MAX_BOXES || depth >= MAX_DEPTH) { full = false; return; }
      if (child.nodeType === 3) {
        const text = caption(node, child.textContent ?? "");
        if (!text) continue;
        const range = doc.createRange();
        range.selectNodeContents(child);
        layout.boxes.push({kind:"box", parent:index, rect:rectOf(range.getBoundingClientRect(), node), text});
        continue;
      }
      if (!(child instanceof win!.HTMLElement) || child.matches(skip) || windows.includes(child) ||
          anchorOf(child) !== anchor || !visible(child)) continue;
      const childBox: WindowBox = {kind:"box", parent:index, rect:rectOf(child.getBoundingClientRect(), node)};
      measure(child, layout.boxes.push(childBox) - 1, depth + 1);
    }
  }

  for (const root of windows.slice(-MAX_WINDOWS)) {
    if (anchorOf(root) !== anchor || !titleOf(root)) continue;
    if (layout.boxes.length >= MAX_BOXES) { full = false; break; }
    bounds.add(root);
    const entry: WindowBox = {kind:windowKind(root), title:titleOf(root), rect:rectOf(root.getBoundingClientRect())};
    if (root.previousElementSibling?.matches(".mx-dialog-scrim") || root.matches(":modal")) entry.scrim = true;
    measure(root, layout.boxes.push(entry) - 1, 1);
  }
  if (kind === "editor" && !result.fields.length) {
    bounds.clear();
    return null;
  }
  if (full && validLayout(layout, result.fields)) result.layout = layout;
  return result;
}

// The host owns the same-origin document for old and new panels alike. No plugin
// listener, remote command or synthetic input is required.
export function watchForm(doc: Document, surface: Surface, active: boolean,
  publish: (value: FormPreview | null) => void, expected?: string) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  let previous = "";
  const abort = new AbortController();
  const resize = new ResizeObserver(schedule);
  const editors = sharedEditors(doc);
  let observed = new Set<Element>();
  const scope = expected && doc.location ? windowScope(new URL(expected, doc.location.origin)) : null;
  function update() {
    timer = undefined;
    // A frame can still contain the old page while panel.location is in flight.
    const bounds = new Set<Element>();
    const ready = !scope || (doc.location && scope === windowScope(new URL(doc.location.href)));
    const value = ready ? snapshot(doc, surface === "header", schedule, bounds, editors) : null;
    editors.releaseMissing(bounds);
    for (const node of observed) if (!bounds.has(node)) resize.unobserve(node);
    for (const node of bounds) if (!observed.has(node)) resize.observe(node);
    observed = bounds;
    const key = JSON.stringify(value);
    if (key !== previous) {
      previous = key;
      publish(value);
    }
  }
  function schedule() {
    if (active && !abort.signal.aborted && timer === undefined) timer = setTimeout(update, 45);
  }
  function remember(event: Event) {
    const element = event.target as HTMLInputElement;
    if (element.type === "password" || element.autocomplete === "one-time-code") sensitive.add(element);
    if (element.matches?.(controls) && !sensitive.has(element) && !element.closest(privateArea)
        && !(element.isContentEditable ? element.innerText : element.value)) blank.add(element);
    schedule();
  }
  const observer = new MutationObserver(records => {
    // Do not collect a new layout for every movement of a cursor on the canvas.
    if (records.some(record => record.attributeName !== "style" ||
        (record.target as Element).closest(popups) || observed.has(record.target as Element))) schedule();
  });
  if (active) {
    observer.observe(doc.body, {childList:true, subtree:true, characterData:true, attributes:true,
      attributeFilter:["open","aria-expanded","aria-hidden","aria-label","aria-disabled","hidden","inert",
        "class","style","disabled","type","autocomplete","placeholder","aria-labelledby","data-room-anchor","data-private","data-follow-private","data-follow-window"]});
    doc.defaultView?.addEventListener("resize", schedule, {signal:abort.signal});
    for (const name of ["scroll","transitionend","animationend","toggle"]) {
      doc.addEventListener(name, schedule, {capture:true, signal:abort.signal});
    }
  }
  for (const type of ["focusin", "focusout", "beforeinput", "input", "change"]) {
    doc.addEventListener(type, remember, {capture:true, signal:abort.signal});
  }
  if (active) update();
  return () => {
    clearTimeout(timer);
    abort.abort();
    observer.disconnect();
    resize.disconnect();
    editors.releaseMissing();
    if (active) publish(null);
  };
}
