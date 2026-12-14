// The outer frame and each embedded document keep their own in-memory copy.
import { useEffect, useRef, useSyncExternalStore } from "react";

export type TabContext = { binding: string; revision: number; readOnly: boolean };
const empty: TabContext = { binding: "", revision: 0, readOnly: false };
let context = empty;
const listeners = new Set<() => void>();
export function tabContext() { return context; }
export function setTabContext(next: TabContext) {
  if (context.binding === next.binding && context.revision === next.revision && context.readOnly === next.readOnly) return;
  context = next;
  listeners.forEach(listener => listener());
}
export function watchTab(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}
export function useTabReadOnly() {
  return useSyncExternalStore(watchTab, () => context.readOnly, () => false);
}
export function tabWriteHeaders() {
  return { "x-maxitor-tab": context.binding, "x-maxitor-tab-revision": String(context.revision) };
}

type Editor = { save: () => Promise<boolean>; discard: () => void };
const editors = new Set<Editor>();
export function useFollowEditor(dirty: boolean, save: Editor["save"], discard: Editor["discard"]) {
  const current = useRef({save, discard});
  current.current = {save, discard};
  useEffect(() => {
    if (!dirty) return;
    const editor = {save: () => current.current.save(), discard: () => current.current.discard()};
    editors.add(editor);
    return () => { editors.delete(editor); };
  }, [dirty]);
}
export type EditorChoice = "probe" | "save" | "discard";
export async function resolveFollowEditors(choice: EditorChoice): Promise<"clean" | "dirty" | "failed"> {
  if (choice === "probe") return editors.size ? "dirty" : "clean";
  for (const editor of [...editors]) {
    if (choice === "discard") editor.discard();
    else if (!await editor.save()) return "failed";
  }
  return "clean";
}
