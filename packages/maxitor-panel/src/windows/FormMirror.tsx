"use client";

import { useLayoutEffect } from "react";
import { createPortal } from "react-dom";
import type { FormPreview, WindowBox } from "./contract";
import { paintOf, validLayout } from "./contract";
import { WindowLayer, applyScroll, placement } from "./WindowLayer";

// The existing application may already draw an authorized, inert copy of the dialog.
// Project values only into those passive controls. Never fire events or invoke page actions.
export function FormMirror({doc, preview}: {doc?: Document | null; preview?: FormPreview}) {
  const layout = preview?.layout && validLayout(preview.layout, preview.fields) ? preview.layout : undefined;
  useLayoutEffect(() => {
    if (!doc || !preview || preview.kind !== "fields" && !layout?.boxes.some(box => box.kind === "native")) return;
    const previous = new Map<HTMLElement, {style:string; scroll:[number, number]}>();
    const place = (node: HTMLElement, box: WindowBox) => {
      if (!previous.has(node)) previous.set(node, {style:node.style.cssText, scroll:[node.scrollLeft, node.scrollTop]});
      if (box.viewport) node.dataset.followSize = box.viewport <= 520 ? "phone" : box.viewport <= 600 ? "narrow" : "desktop";
      if (box.extent) node.style.setProperty("--mx-dialog-content-height", box.extent + "px");
      const paint = box.paint === undefined || !layout ? {} : paintOf(layout.paints[box.paint]);
      for (const [key, value] of Object.entries({border:"none", ...paint, ...placement(box)})) {
        Reflect.set(node.style, key, typeof value === "number" ? value + "px" : value);
      }
      applyScroll(node, box);
    };
    const apply = () => {
      const windows = Array.from(doc.querySelectorAll<HTMLElement>('[role="dialog"]'))
        .filter(element => element.querySelector("[data-follow-renderer]"));
      layout?.boxes.filter(box => box.kind === "native").forEach((box, i) => {
        if (windows[i]) place(windows[i], box);
      });
      if (preview.kind !== "fields" || (layout && !windows.some(element => element.querySelector("[data-follow-fields]")))) return;
      const inputs = doc.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>(
        '[role="dialog"] [inert] input[aria-label], [role="dialog"] [inert] textarea[aria-label]'
      );
      for (const input of inputs) {
        const dialog = input.closest('[role="dialog"]');
        if (dialog?.getAttribute("aria-label") !== preview.title ||
            dialog.querySelector('[data-follow-fields="controlled"]')) continue;
        const field = preview.fields.find(item => item.label === input.getAttribute("aria-label"));
        if (!field) {
          if (["text", "email", "textarea"].includes(input.type)) input.value = "";
          continue;
        }
        if ((field.kind === "checkbox" || field.kind === "radio") && input.type === field.kind) {
          (input as HTMLInputElement).checked = field.value === "true";
        } else if (["text", "email", "textarea"].includes(input.type)) {
          input.value = field.value;
        }
      }
    };
    const observer = new MutationObserver(apply);
    observer.observe(doc.body, {subtree:true, childList:true, attributes:true, attributeFilter:["value", "checked"]});
    apply();
    return () => {
      observer.disconnect();
      for (const [node, saved] of previous) {
        delete node.dataset.followSize;
        node.style.cssText = saved.style;
        [node.scrollLeft, node.scrollTop] = saved.scroll;
      }
    };
  }, [doc, preview, layout]);

  if (!doc || !preview) return null;
  if (layout) return createPortal(<WindowLayer layout={layout} fields={preview.fields} />, doc.body);
  if (preview.kind === "fields") return null;
  // Backward-compatible rendering for peers that send controls alone.
  const inline = preview.kind === "editor";
  return createPortal(<>
    {!inline && <div className="mx-dialog-scrim" data-follow-preview="" />}
    <div role="dialog" className="mx-dialog" data-follow-preview="" aria-label={preview.title} inert
      style={inline ? {top:"auto", bottom:"var(--mx-space-7)", transform:"translateX(-50%)", left:"50%"} : undefined}>
      <b className="mx-dialog-title">{preview.title}</b>
      {preview.fields.map((field, index) => {
        const toggle = field.kind === "checkbox" || field.kind === "radio";
        return <label key={index} style={{display:toggle ? "flex" : "grid", gap:"var(--mx-space-2)"}}>
          {field.label !== preview.title && field.label}
          {toggle ? <input type={field.kind} checked={field.value === "true"} readOnly /> :
            field.kind === "textarea" ? <textarea aria-label={field.label} value={field.value} readOnly rows={5} /> :
            <input aria-label={field.label} value={field.value} readOnly />}
        </label>;
      })}
      {preview.actions.length > 0 && <div style={{display:"flex", flexWrap:"wrap", gap:"var(--mx-space-3)", justifyContent:"flex-end"}}>
        {preview.actions.map((label, index) => <button key={index} type="button" disabled>{label}</button>)}
      </div>}
    </div>
  </>, doc.body);
}
