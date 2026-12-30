"use client";

import { useMemo } from "react";
import { PART, Tree } from "@/components/frame/Tree";
import type { BranchView } from "@/components/frame/useBranchView";
import { nodeOf, type TreeNode } from "@/lib/tree";
import type { ExampleProps } from "./scenarios";

const ignore = () => undefined;
const owners = ["sample", "core"];
const nodes: TreeNode[] = ["Notes", "Draft", "Published", "Settings"].map((title, order) => ({
  name: title, owner: title === "Settings" ? "core" : "sample", order, title,
  scope: [], each: null, opens: "expand", page: order ? "/" + title : null,
  parent: order === 1 || order === 2 ? "Notes" : "root",
  icon: !order ? "branch" : title === "Settings" ? "settings" : "page",
}));
const withList: TreeNode[] = [...nodes, {
  name: "Review", title: "Reviews", owner: "sample", order: 4, parent: "Notes", icon: "page",
  scope: [], each: {source: "reviews", key: "review"}, page: "/{review}", opens: "expand",
}];
const reviews = Array.from({length: PART + 2}, (_, i) => {
  const title = "Review " + String(i + 1).padStart(2, "0");
  return {key: title, title, icon: "page"};
});

export function ExampleTree({entry, state, at, branches, page, onPage, onChosen}: ExampleProps & {
  at: string | null;
  branches: BranchView;
  page: string;
  onPage: (page: string) => void;
  onChosen: () => void;
}) {
  const rows = entry === "core.tree-list" ? withList : nodes;
  const selected = useMemo(() => nodeOf(rows, page === "Settings" ? "core" : "sample", "/" + encodeURIComponent(page)), [rows, page]);
  const local = useMemo(() => ({
    open: (path: string) => onPage(decodeURIComponent(path.slice(1))),
    async list(after: string | null, retry: boolean) {
      if (state === "loading") return new Promise<never>(() => {});
      if (state === "error" && !after && !retry) throw new Error("Sample list unavailable");
      const count = state === "empty" ? 0 : at ? 3 : reviews.length;
      const start = Number(after);
      const end = Math.min(count, start + PART);
      return {entries: reviews.slice(start, end), next: end < count ? String(end) : null};
    },
  }), [at, onPage, state]);
  return <Tree nodes={rows} owners={owners} at={at} carry={{}} code="sample"
    branches={branches} level={null} selected={selected} onRecheck={ignore} onEnter={ignore} onTitles={ignore}
    onChosen={onChosen} local={local}/>;
}
