import type { CameraPane, DialogInput } from "../protocol";

export type Surface = CameraPane | "header";
export type Field = DialogInput & {
  kind: "text" | "textarea" | "checkbox" | "radio" | "select";
};

export type FormPreview = {
  kind: "dialog" | "menu" | "editor" | "fields";
  title: string;
  anchor?: string;
  fields: Field[];
  actions: string[];
  layout?: WindowLayout;
};
export type Previews = Partial<Record<Surface, FormPreview>>;

// Positions are CSS pixels in the sending pane, or in a parent's scrollable padding box.
export type Rect = [number, number, number, number];
export type WindowBox = {
  rect: Rect;
  parent?: number;
  scroll?: [number, number];
  paint?: number;
  kind: "dialog" | "menu" | "editor" | "native" | "box" | "button" | "field";
  title?: string;
  text?: string;
  field?: number;
  placeholder?: string;
  disabled?: boolean;
  scrim?: boolean;
  centered?: boolean;
  viewport?: number;
  extent?: number;
};
export type WindowLayout = {version: 1; boxes: WindowBox[]; paints: Paint[]};

// Never pass a remote object to React as style. These are longhands with no image,
// resource, content, positioning, custom property or selector syntax.
const lengths = /^(?:normal|auto|(?:-?\d{1,5}(?:\.\d+)?(?:px|%)? ?){1,4})$/;
const color = /^rgba?\([\d., ]{1,64}\)$/;
const line = /^\d{1,3}(?:\.\d+)?px (?:solid|dotted|dashed|double) rgba?\([\d., ]{1,64}\)$/;
const overflow = /^(?:hidden|auto|scroll|visible|clip)$/;
const properties = {
  color, backgroundColor: color, borderTop: line, borderRight: line, borderBottom: line, borderLeft: line,
  borderRadius: lengths, padding: lengths, lineHeight: lengths, letterSpacing: lengths,
  fontSize: lengths, fontWeight: /^\d{1,4}$/, fontStyle: /^(?:normal|italic|oblique)$/,
  fontFamily: /^[\w, '"-]{1,200}$/, textAlign: /^(?:start|end|left|center|right|justify)$/,
  whiteSpace: /^(?:normal|pre|pre-wrap|pre-line|nowrap|break-spaces)$/,
  overflowWrap: /^(?:normal|break-word|anywhere)$/, overflowX: overflow, overflowY: overflow,
  textTransform: /^(?:uppercase|lowercase|capitalize|none)$/, opacity: /^(?:0(?:\.\d+)?|1)$/,
  boxShadow: /^(?:rgba?\([\d., ]+\)(?: -?[\d.]+px){2,4}(?: inset)?(?:, |$)){1,4}$/,
  outline: /^(?:rgba?\([\d., ]{1,64}\)) (?:auto|solid|dotted|dashed|double) \d{1,3}(?:\.\d+)?px$/,
  appearance: /^(?:none|auto)$/, outlineOffset: lengths, resize: /^(?:none|both|horizontal|vertical)$/,
};
export type Paint = Partial<Record<keyof typeof properties, string>>;
const keys = Object.keys(properties) as Array<keyof Paint>;

export function paintOf(style: CSSStyleDeclaration | Paint): Paint {
  const result: Paint = {};
  for (const key of keys) {
    const value = style[key];
    if (!value || typeof value !== "string" || value.length > 200 || !properties[key].test(value)) continue;
    if ((key === "backgroundColor" && /^rgba\(\d+,\s*\d+,\s*\d+,\s*0(?:\.0+)?\)$/.test(value)) ||
        (key === "opacity" && value === "1") || (key === "outlineOffset" && !result.outline)) continue;
    result[key] = value;
  }
  return result;
}

export const MAX_BOXES = 192;
export const MAX_PAINTS = 64;
export const MAX_WINDOWS = 12;
export const MAX_DEPTH = 24;

function bounded(value: number) {
  return Number.isFinite(value) && Math.abs(value) <= 1_000_000;
}

export function validLayout(layout: WindowLayout, fields: Field[]): boolean {
  if (layout?.version !== 1 || !Array.isArray(layout.boxes) || !layout.boxes.length || layout.boxes.length > MAX_BOXES ||
      !Array.isArray(layout.paints) || layout.paints.length > MAX_PAINTS) return false;
  const depths: number[] = [];
  let roots = 0;
  for (const box of layout.boxes) {
    if (!box || !Array.isArray(box.rect) || box.rect.length !== 4 || !box.rect.every(bounded) ||
        box.rect[2] < 0 || box.rect[3] < 0 || box.rect[2] > 32768 || box.rect[3] > 32768) return false;
    if (box.scroll && (!Array.isArray(box.scroll) || box.scroll.length !== 2 || !box.scroll.every(bounded))) return false;
    if (box.paint !== undefined && (!Number.isInteger(box.paint) || !layout.paints[box.paint])) return false;
    if (box.kind === "field" ? !Number.isInteger(box.field) || !fields[box.field!] : box.field !== undefined) return false;
    if (box.parent === undefined) {
      if (!["native","dialog","menu","editor"].includes(box.kind) || ++roots > MAX_WINDOWS) return false;
      depths.push(1);
    } else {
      const depth = depths[box.parent];
      if (!Number.isInteger(box.parent) || !depth || depth >= MAX_DEPTH ||
          !["box","field","button"].includes(box.kind) ||
          ["field","native"].includes(layout.boxes[box.parent].kind)) return false;
      depths.push(depth + 1);
    }
  }
  return true;
}

export function windowScope(url: URL) {
  const params = new URLSearchParams(url.search);
  params.sort();
  return url.origin + url.pathname.replace(/\/$/, "") + "?" + params.toString();
}
