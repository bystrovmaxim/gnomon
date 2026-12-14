"use client";

import { useEffect, useState } from "react";
import type { ShellView, TreeView } from "@/lib/presence";

// Share no plugin titles, routes, list keys or labels. A tag can only expand
// a branch the viewer already loaded under their own identity.
async function branchTag(place: string) {
  const bytes = new TextEncoder().encode(place);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest, 0, 12), byte => byte.toString(16).padStart(2, "0")).join("");
}

export function useBranchView(collapsed: boolean, sharing: boolean, publish: (update: ShellView) => void, view?: TreeView) {
  const [open, setOpen] = useState(() => new Set<string>());
  useEffect(() => {
    if (!sharing) return;
    let cancelled = false;
    // Bound the list before hashing, keeping the latest explicit openings.
    void Promise.all([...open].slice(-128).map(branchTag)).then(branches => {
      if (!cancelled) publish({tree:{collapsed, branches}});
    });
    return () => { cancelled = true; };
  }, [collapsed, sharing, open, publish]);
  return {open, setOpen, view};
}

export type BranchView = ReturnType<typeof useBranchView>;

export function useExpandedBranches({open, view}: BranchView) {
  const [tags, setTags] = useState(() => new Map<string, string>());
  const pending = new Set<string>();
  const expanded = new Set(view?.branches);
  useEffect(() => {
    if (!pending.size) return;
    let cancelled = false;
    void Promise.all([...pending].map(async key => [key, await branchTag(key)] as const)).then(entries => {
      if (!cancelled) setTags(previous => new Map([...previous, ...entries]));
    });
    return () => { cancelled = true; };
  });
  return (place: string) => {
    if (!view) return open.has(place);
    const tag = tags.get(place);
    if (tag === undefined) pending.add(place);
    return tag !== undefined && expanded.has(tag);
  };
}
