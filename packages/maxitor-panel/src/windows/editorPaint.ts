// A live control and an inert one can have identical computed outlines but be
// rasterized differently. Keep each shared editor in its own layer and represent
// the browser's automatic focus ring as an ordinary, measurable shadow.
// A transform layer can re-sample the fractional offset of a centred dialog
// when text changes. An opacity layer isolates paint without moving the field.
export const editorLayer = "opacity";

const marker = "data-mx-window-editor";

export function sharedEditors(doc: Document) {
  const sheet = doc.createElement("style");
  sheet.textContent = `
    [${marker}] { will-change: ${editorLayer}; }
    [${marker}="ring"]:focus { outline: initial; }
  `;
  const managed = new Set<HTMLElement>();
  let ring: HTMLElement | null = null;

  function prepare(node: HTMLElement) {
    if (!sheet.isConnected) doc.head.appendChild(sheet);
    if (!managed.has(node)) {
      managed.add(node);
      node.setAttribute(marker, "");
    }
    if (node === ring && node !== doc.activeElement) {
      ring = null;
      node.setAttribute(marker, "");
    }
    if (node !== doc.activeElement || node === ring) return;
    const win = doc.defaultView;
    if (!win || win.matchMedia("(forced-colors: active)").matches) return;
    const style = win.getComputedStyle(node);
    if (style.outlineStyle !== "auto" || style.boxShadow !== "none") return;
    const rule = sheet.sheet?.cssRules[1] as CSSStyleRule | undefined;
    if (!rule) return;
    // Keep the browser's focus colour. Only the local document supplies this value.
    rule.style.boxShadow = `0 0 0 var(--mx-ring, 2px) ${style.outlineColor}`;
    if (ring) ring.setAttribute(marker, "");
    ring = node;
    node.setAttribute(marker, "ring");
  }

  function releaseMissing(visible?: Set<Element>) {
    for (const node of managed) {
      if (visible?.has(node)) continue;
      node.removeAttribute(marker);
      managed.delete(node);
      if (node === ring) ring = null;
    }
    if (!managed.size) sheet.remove();
  }

  return {prepare, releaseMissing};
}

// React owns the value of a controlled field. Restore the visible segment after
// React commits that value, without moving focus or sending a synthetic event.
export function passiveInput(following: boolean, focusScroll?: [number, number]) {
  if (!following) return {};
  return {
    readOnly:true,
    "data-follow-focus":focusScroll ? "" : undefined,
    ref(node: HTMLInputElement | HTMLTextAreaElement | null) {
      if (!node) return;
      const [x, y] = focusScroll ?? [0, 0];
      if (node.scrollLeft !== x) node.scrollLeft = x;
      if (node.scrollTop !== y) node.scrollTop = y;
    },
  };
}
