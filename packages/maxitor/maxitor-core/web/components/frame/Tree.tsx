// packages/maxitor/maxitor-core/web/components/frame/Tree.tsx
// The left tree (specs 077 and 085): one level at a time — the children of the node entered at the head of the panel,
// or the root's — and every node opens the way its author wrote in navigation.yaml: it expands under itself, or it is
// entered. A node that is entered shows "›" and reads none of its children before the click. The instances of a list
// node load when it opens, from its owner's source through the gateway, at the panel's moment, in parts of 50; a
// source that fails breaks its own branch only.
"use client";

import { TreeMark } from "@/components/frame/treeMarks";
import Link from "next/link";
import { useExpandedBranches, type BranchView } from "./useBranchView";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { windowAddress } from "@/lib/address";
import { childrenOf, installationScope, lineOf, pathOf, type Instance, type TreeNode } from "@/lib/tree";

/** How many instances one part of a list holds. */
export const PART = 50;

type Scope = Record<string, string>;

/** A level of the panel: the node entered at its head, or the root when there is none, with the scope of its children. */
export type Level = { node: TreeNode; scope: Scope; title: string };

type ListPage = { entries: Instance[]; next: string | null };
type Part = { state: "loading" } | { state: "failed" } | ({ state: "ready"; more: boolean } & ListPage);

/** The key of one place in the tree: a node and the scope of the instances above it. */
function placeOf(node: TreeNode, scope: Scope): string {
  return `${node.name}#${node.scope.map((name) => `${name}=${scope[name] ?? ""}`).join("&")}`;
}

function NodeIcon({ name }: { name: string }) {
  if (name === "graph") return <TreeMark.graph />;
  if (name === "entity-view") return <TreeMark.entityView />;
  if (name === "use-cases") return <TreeMark.useCases />;
  if (name === "events") return <TreeMark.events />;
  if (name === "lifecycle") return <TreeMark.lifecycle />;
  if (name === "settings") return <TreeMark.settings />;
  if (name === "plugins" || name === "puzzle") return <TreeMark.plugins />;
  if (name === "organization") return <TreeMark.organization />;
  if (name === "users") return <TreeMark.users />;
  return <TreeMark.page />;
}

export function Tree({
  code,
  nodes,
  owners,
  at,
  carry,
  level,
  selected,
  onRecheck,
  onEnter,
  branches,
  blockNavigation,
  onChosen,
  onTitles,
  local,
}: {
  code: string;
  nodes: TreeNode[];
  branches: BranchView;
  blockNavigation?: () => void;
  /** The plugins in dependency order: the order of ties among children. */
  owners: string[];
  /** The panel's moment; null reads now. */
  at: string | null;
  /** The comparison every page keeps: `mode` and `from` of the address, carried into every link of the tree. */
  carry: Record<string, string>;
  /** The level at the head of the panel; null shows the root of the tree. */
  level: Level | null;
  /** The open node and the scope its address fills. */
  onRecheck: () => void;
  selected: { node: TreeNode; scope: Scope } | null;
  /** A node that is entered was clicked: the panel comes to hold its children only. */
  onEnter: (node: TreeNode, scope: Scope, title: string) => void;
  /** A node was chosen: on a phone the drawer closes. */
  onChosen: () => void;
  /** The titles of a list's instances as they load, by "<node>=<key>": the top row's path names them. */
  onTitles: (titles: Record<string, string>) => void;
  /** A local tree has neither workspace lists to fetch nor workspace links to visit or prefetch. */
  local?: {
    open: (path: string) => void;
    list: (after: string | null, retry: boolean) => Promise<ListPage>;
  };
}) {
  const {setOpen} = branches;
  const expanded = useExpandedBranches(branches);
  const [parts, setParts] = useState<Record<string, Part>>({});

  // Everything on the way to the open node opens with it, list instances included — but nothing above the level, and
  // nothing that is entered: those are levels of their own, never rows of this one (spec 085).
  useEffect(() => {
    if (!selected || blockNavigation) return;
    const line = lineOf(nodes, selected.node);
    const from = level === null ? -1 : line.findIndex((node) => node.name === level.node.name);
    const below = from < 0 ? line : line.slice(from + 1);
    setOpen((was) => {
      const next = new Set(was);
      for (const node of below) {
        if (node.opens === "enter") break;
        next.add(placeOf(node, selected.scope));
        if (node.each) next.add(`${placeOf(node, selected.scope)}@${selected.scope[node.each.key] ?? ""}`);
      }
      return next;
    });
  }, [nodes, selected, level, setOpen]);

  // A moment changed, or the panel entered or left a section — Back included —: every list is read again, so what
  // changed meanwhile, or failed to be read before, shows without reloading the page.
  const levelKey = level === null ? "" : `${level.node.name}|${JSON.stringify(level.scope)}`;
  const generation = useRef(0);
  useLayoutEffect(() => {
    setParts({});
    return () => { generation.current++; };
  }, [at, levelKey, nodes]);

  // A complete present-day list can trigger a recheck. The server decides access.
  useEffect(() => {
    if (!selected || at) return;
    for (const ancestor of lineOf(nodes, selected.node)) {
      if (!ancestor.each) continue;
      const part = parts[placeOf(ancestor, selected.scope)];
      if (part?.state !== "ready" || part.next !== null) continue;
      const key = selected.scope[ancestor.each.key];
      if (key && !part.entries.some(entry => entry.key === key)) {
        onRecheck();
        break;
      }
    }
  }, [nodes, at, parts, selected, onRecheck]);

  const load = useCallback(
    async (node: TreeNode, scope: Scope, after: string | null, retry = false) => {
      if (!node.each) return;
      const epoch = generation.current;
      const place = placeOf(node, scope);
      setParts((was) => (after ? was : { ...was, [place]: { state: "loading" } }));
      try {
        let data: ListPage;
        if (local) {
          data = await local.list(after, retry);
        } else {
          const query = new URLSearchParams();
          for (const name of node.scope) query.set(name, scope[name] ?? "");
          if (at) query.set("at", at);
          query.set("limit", String(PART));
          if (after) query.set("after", after);
          const answer = await fetch(`/p/${encodeURIComponent(node.owner)}/api/${encodeURIComponent(code)}/lists/${encodeURIComponent(node.each.source)}?${query}`, {
            headers: { accept: "application/json", ...(node.installation_id ? {"x-maxitor-installation": node.installation_id} : {}) },
            cache: "no-store",
          });
          if (!answer.ok) throw new Error(String(answer.status));
          data = await answer.json();
        }
        if (epoch !== generation.current) return;
        onTitles(Object.fromEntries(data.entries.map((entry) => [`${node.name}=${entry.key}`, entry.title || entry.key])));
        setParts((was) => {
          const before = after && was[place]?.state === "ready" ? (was[place] as { entries: Instance[] }).entries : [];
          return { ...was, [place]: { state: "ready", entries: [...before, ...data.entries], next: data.next, more: data.next !== null } };
        });
      } catch {
        if (epoch !== generation.current) return;
        setParts((was) => ({ ...was, [place]: { state: "failed" } }));
      }
    },
    [at, code, onTitles, local],
  );

  const toggle = (place: string) => {
    if (blockNavigation) return blockNavigation();
    setOpen((was) => {
      const next = new Set(was);
      if (next.has(place)) next.delete(place);
      else next.add(place);
      return next;
    });
  };

  const isSelected = (node: TreeNode, scope: Scope) =>
    selected !== null && selected.node.name === node.name && node.scope.every((name) => selected.scope[name] === scope[name]) && (!node.each || selected.scope[node.each.key] === scope[node.each.key]);

  const visible = useMemo(() => {
    // A parent with no visible children and no page is hidden; a list node counts as visible until it answers.
    const shown = new Map<string, boolean>();
    const decide = (node: TreeNode): boolean => {
      const known = shown.get(node.name);
      if (known !== undefined) return known;
      const kids = nodes.filter((n) => n.parent === node.name);
      const result = node.page !== null || node.each !== null || kids.some(decide);
      shown.set(node.name, result);
      return result;
    };
    return decide;
  }, [nodes]);

  function row(node: TreeNode, scope: Scope, title: string, depth: number, place: string, hasChildren: boolean, top: boolean) {
    const path = pathOf(node, scope);
    // A node that is entered shows "›" instead of the arrow: a click makes a level of it, never a branch of this one.
    const entered = node.opens === "enter";
    const shut = !expanded(place);
    const fold = entered ? (
      <span className="mx-node-fold" />
    ) : hasChildren ? (
      <span className={`mx-node-fold${shut ? " shut" : ""}`} onClick={(event) => { event.preventDefault(); event.stopPropagation(); toggle(place); }}>
        <TreeMark.fold />
      </span>
    ) : (
      <span className="mx-node-fold" />
    );
    const mark = entered ? <span className="mx-node-enter" aria-hidden="true">›</span> : null;
    const inner = (
      <>
        {fold}
        {hasChildren && node.icon === "branch" ? null : <span className="mx-node-icon"><NodeIcon name={node.icon} /></span>}
        <span className="mx-node-title">{title || "—"}</span>
        {mark}
      </>
    );
    const className = `mx-node${top ? " top" : ""}${isSelected(node, scope) ? " on" : ""}`;
    const indent = { paddingLeft: `calc(${depth} * var(--mx-space-6))` };
    const chosen = () => {
      if (blockNavigation) return blockNavigation();
      if (entered) onEnter(node, scope, title);
      else if (hasChildren) setOpen((was) => new Set(was).add(place));
      // A page opens and the drawer closes with it; a level entered on a phone keeps the drawer, its head and its rows.
      if (path !== null) onChosen();
    };
    if (path !== null) {
      if (local) {
        return <button type="button" className={className} style={indent}
          aria-current={isSelected(node, scope) ? "page" : undefined}
          onClick={() => { chosen(); local.open(path); }}>{inner}</button>;
      }
      return (
        <Link className={className} style={indent} href={windowAddress(code, node.owner, path, carry, at, installationScope(nodes, node.owner, path))} aria-current={isSelected(node, scope) ? "page" : undefined} onClick={event => {
          if (!event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) chosen();
        }}>
          {inner}
        </Link>
      );
    }
    return (
      <button type="button" className={className} style={indent} aria-expanded={entered ? undefined : !shut} onClick={chosen}>
        {inner}
      </button>
    );
  }

  function branch(parent: string, scope: Scope, depth: number): React.ReactNode[] {
    return childrenOf(nodes, parent, owners)
      .filter(visible)
      .map((node) => (node.each ? list(node, scope, depth) : ordinary(node, scope, depth)));
  }

  function ordinary(node: TreeNode, scope: Scope, depth: number) {
    const place = placeOf(node, scope);
    const kids = nodes.some((n) => n.parent === node.name);
    const entered = node.opens === "enter";
    return (
      <div key={place} role="treeitem" aria-expanded={entered || !kids ? undefined : expanded(place)}>
        {row(node, scope, node.title, depth, place, kids, depth === 0)}
        {!entered && kids && expanded(place) ? <div role="group">{branch(node.name, scope, depth + 1)}</div> : null}
      </div>
    );
  }

  function list(node: TreeNode, scope: Scope, depth: number) {
    const place = placeOf(node, scope);
    const kids = nodes.some((n) => n.parent === node.name);
    const entered = node.opens === "enter";
    return (
      <ListBranch key={place} node={node} scope={scope} depth={depth} part={parts[place]} load={load}>
        {(entry) => {
          const inner = { ...scope, [node.each!.key]: entry.key };
          const instancePlace = `${place}@${entry.key}`;
          const label = entry.title || entry.key;
          return (
            <div key={instancePlace} role="treeitem" aria-expanded={entered || !kids ? undefined : expanded(instancePlace)}>
              {row(node, inner, label, depth, instancePlace, kids, false)}
              {!entered && kids && expanded(instancePlace) ? <div role="group">{branch(node.name, inner, depth + 1)}</div> : null}
            </div>
          );
        }}
      </ListBranch>
    );
  }

  // The level's children, in the order the plugin concept fixes; at the root the core's own nodes stand at the foot.
  const scope = level ? level.scope : {};
  const roots = childrenOf(nodes, level ? level.node.name : "root", owners).filter(visible);
  const body = level ? roots : roots.filter((node) => node.owner !== "core");
  const foot = level ? [] : roots.filter((node) => node.owner === "core");

  return (
    <>
      {level ? (
        <div className="mx-level-head">
          <span className="mx-level-icon"><NodeIcon name={level.node.icon} /></span>
          <span className="mx-level-title">{level.title}</span>
        </div>
      ) : null}
      <div className={`mx-tree-scroll${level ? "" : " mx-tree-root"}`} role="tree" aria-label={level ? level.title : "The organization's tree"}>
        {body.length === 0 ? <div className="mx-tree-empty">Nothing here yet.<br />{level ? "This node holds nothing yet." : "Plugins add their sections to this tree."}</div> : null}
        {body.map((node) => (node.each ? list(node, scope, 0) : ordinary(node, scope, 0)))}
      </div>
      {foot.length ? <div className="mx-tree-foot mx-tree-root" role="tree" aria-label="Settings">{foot.map((node) => ordinary(node, scope, 0))}</div> : null}
    </>
  );
}

// Keep the component type stable when the shell updates between pointer-down and click.
function ListBranch({ node, scope, depth, part, load, children }: {
  node: TreeNode;
  scope: Scope;
  depth: number;
  part: Part | undefined;
  load: (node: TreeNode, scope: Scope, after: string | null, retry?: boolean) => Promise<void>;
  children: (entry: Instance) => React.ReactNode;
}) {
  useEffect(() => {
    if (!part) void load(node, scope, null);
  }, [part, load, node, scope]);
  if (!part || part.state === "loading") return <div className="mx-node-note" style={{ paddingLeft: `calc(${depth} * var(--mx-space-6))` }}>Loading…</div>;
  if (part.state === "failed") {
    return (
      <div className="mx-node-note bad" role="alert" style={{ paddingLeft: `calc(${depth} * var(--mx-space-6))` }}>
        This list could not be read.
        <button type="button" onClick={() => void load(node, scope, null, true)}>Try again</button>
      </div>
    );
  }
  return (
    <>
      {part.entries.map(children)}
      {part.entries.length === 0 ? <div className="mx-node-note" style={{ paddingLeft: `calc(${depth} * var(--mx-space-6))` }}>Nothing here yet.</div> : null}
      {part.more ? (
        <button type="button" className="mx-node" style={{ paddingLeft: `calc(${depth} * var(--mx-space-6))` }} onClick={() => void load(node, scope, part.next)}>
          <span className="mx-node-fold" />
          <span className="mx-node-title">More…</span>
        </button>
      ) : null}
    </>
  );
}
