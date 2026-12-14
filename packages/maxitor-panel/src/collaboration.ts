// The outer frame and each embedded document keep their own in-memory copy.
import { useEffect, useRef, useSyncExternalStore } from "react";

export type TabContext = { binding: string; revision: number; readOnly: boolean };
const empty: TabContext = { binding: "", revision: 0, readOnly: false };
let context = empty;
const listeners = new Set<() => void>();
export function tabContext() { return context; }
export function setTabContext(next: TabContext) {
  if (context.binding === next.binding && context.revision === next.revision && context.readOnly === next.readOnly) return;
  if (context.binding && context.binding !== next.binding && window.parent === window) {
    shelf().saved.delete(context.binding);
  }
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

// The same-origin tab owns this shelf. A panel can unmount while following.
// Closing the tab drops its drafts, including selected files.
type DraftShelf = {
  capture: Set<(binding: string) => void>;
  saved: Map<string, Map<string, unknown>>;
};
type DraftHost = Window & { __maxitorPrivateDrafts?: DraftShelf };
function shelf(): DraftShelf {
  const host = window.parent as DraftHost;
  return host.__maxitorPrivateDrafts ??= {capture: new Set(), saved: new Map()};
}

export function preserveDrafts(binding: string) {
  shelf().capture.forEach(capture => capture(binding));
}

export function usePrivateDraft<T>(id: string, dirty: boolean, value: T, restore: (value: T) => void) {
  const current = useRef({dirty, value, restore});
  current.current = {dirty, value, restore};
  useEffect(() => {
    const drafts = shelf();
    const key = () => {
      const url = new URL(window.location.href);
      return JSON.stringify([url.pathname, url.searchParams.get("_side"), url.searchParams.get("at"), id]);
    };
    const capture = (binding: string) => {
      if (context.binding !== binding || context.readOnly || !current.current.dirty) return;
      const saved = drafts.saved.get(binding) ?? new Map();
      saved.set(key(), structuredClone(current.current.value));
      drafts.saved.set(binding, saved);
    };
    const recover = () => {
      if (!context.binding || context.readOnly) return;
      const saved = drafts.saved.get(context.binding);
      const name = key();
      if (saved?.has(name)) {
        current.current.restore(saved.get(name) as T);
        saved.delete(name);
        if (!saved.size) drafts.saved.delete(context.binding);
      }
    };
    recover();
    drafts.capture.add(capture);
    const unwatch = watchTab(recover);
    const remove = () => { drafts.capture.delete(capture); unwatch(); };
    window.addEventListener("pagehide", remove);
    return () => { remove(); window.removeEventListener("pagehide", remove); };
  }, [id]);
}
