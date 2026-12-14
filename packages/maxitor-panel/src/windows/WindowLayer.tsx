"use client";

import { Fragment, type CSSProperties, type ReactNode } from "react";
import type { FormPreview, WindowBox, WindowLayout } from "./contract";
import { editorLayer } from "./editorPaint";
import { paintOf } from "./contract";

export function placement(box: WindowBox): CSSProperties {
  const [left, top, width, height] = box.rect;
  return {
    boxSizing:"border-box", position:box.parent === undefined ? "fixed" : "absolute",
    margin:0, minWidth:0, minHeight:0, maxWidth:"none", maxHeight:"none",
    left:box.centered ? left + width / 2 : left, top:box.centered ? top + height / 2 : top,
    width, height, right:"auto", bottom:"auto", transform:box.centered ? "translate(-50%, -50%)" : "none",
  };
}

export function applyScroll(node: HTMLElement | null, box: WindowBox) {
  if (!node) return;
  const [x, y] = box.scroll ?? [0, 0];
  if (node.scrollLeft !== x) node.scrollLeft = x;
  if (node.scrollTop !== y) node.scrollTop = y;
}

// The wire format cannot choose a tag, class, form target, URL or event handler.
// All coordinates are local to this pane. Only the host can dismiss a preview.
export function WindowLayer({layout, fields}: {layout: WindowLayout; fields: FormPreview["fields"]}) {
  const children: number[][] = layout.boxes.map(() => []);
  const roots: number[] = [];
  layout.boxes.forEach(({parent}, i) => (parent === undefined ? roots : children[parent]).push(i));
  function render(index: number): ReactNode {
    const box = layout.boxes[index];
    if (box.kind === "native") return null;
    const root = box.parent === undefined;
    const style: CSSProperties = {
      all:"initial", display:"block", font:"inherit", color:"inherit", background:"transparent",
      border:0, padding:0, ...(box.paint === undefined ? {} : paintOf(layout.paints[box.paint]) as CSSProperties),
      ...placement(box), ...(root ? {zIndex:"var(--mx-layer-shell-pop, 35)"} : {}),
    };
    const ref = (node: HTMLElement | null) => applyScroll(node, box);
    if (box.kind === "field") {
      const field = fields[box.field!];
      const props = {style, "aria-label":field.label, disabled:box.disabled, ref};
      if (field.kind === "checkbox" || field.kind === "radio") {
        return <input key={index} {...props} type={field.kind} style={{...style, appearance:"auto"}} readOnly checked={field.value === "true"} />;
      }
      if (field.kind === "text" || field.kind === "textarea") style.willChange = editorLayer;
      if (field.kind === "textarea") return <textarea key={index} {...props} placeholder={box.placeholder} readOnly value={field.value} />;
      if (field.kind === "select") return <select key={index} {...props}><option>{field.value}</option></select>;
      return <input key={index} {...props} placeholder={box.placeholder} readOnly value={field.value} />;
    }
    const content = box.text ?? children[index].map(render);
    if (box.kind === "button") {
      return <button type="button" key={index} ref={ref} disabled={box.disabled} style={style}>{content}</button>;
    }
    if (!root) return <div key={index} ref={ref} style={style}>{content}</div>;
    return <Fragment key={index}>
      {box.scrim && <div className="mx-dialog-scrim" data-follow-preview="" inert />}
      <div ref={ref} role={box.kind === "menu" ? "menu" : "dialog"} data-follow-preview="" inert
        aria-label={box.title} style={style}>{content}</div>
    </Fragment>;
  }
  return roots.map(render);
}
