import { useWorkspace } from "../shared/workspace";
// src/lib/useGraphvizChangeStepping.ts
/**
 * Stepping through the changes of a diagram Graphviz draws (spec 040, FR-025e; spec 041, FR-016 – FR-019): it offers
 * the changes to the control beside the version button, goes to one, opens its card, mirrors a followed person, and
 * lights what a step arrived at. A diagram gives its changes, each naming the SVG element it stands on.
 */
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";
import type { useSvgPanZoom } from "../erd/hooks/useSvgPanZoom";
import { type ChangeEntry } from "./changeStepping";
import { useHalf, writesForPair } from "./half";
import { type Portable } from "./halfPicking";
import { usePageSetting } from "../shared/workspace";
import type { ElementRef } from "../shared/focusStore";
import { elementRefOf } from "../shared/graphvizFocus";
import { MARK_LOOK, type CardTarget } from "./erdDiffCard";

/** One change a Graphviz diagram draws: what it steps to, and its card where it has one. */
/**
 * A change of a Graphviz diagram: the element it lights, its card, and the nodes it belongs to — a table, the table of a
 * row, the two ends of a line — so a change inside a folded frame can stand on the frame's box (#89).
 */
export type GraphvizChange = ChangeEntry & { cell: string; card: CardTarget | null; owners?: readonly string[] };

/** An open card and where it stands, in the stage's pixels. */
export type OpenCard = { target: CardTarget; at: { x: number; y: number } };

/** The card's width, so that it stays on the stage beside what a step arrived at. */
const CARD_WIDTH_PX = 312;
/** The room kept under a card's top edge; more of it scrolls inside the card. */
const CARD_ROOM_PX = 320;
/** A step never leaves the picture smaller than this: what it arrives at must be readable. */
const STEP_SCALE = 0.85;

/** Where a card asked for at ``x``, ``y`` stands so that it stays on a stage of ``box``'s size. */
export function cardPlace(box: { width: number; height: number }, x: number, y: number): { x: number; y: number } {
  return { x: Math.max(8, Math.min(x, box.width - CARD_WIDTH_PX)), y: Math.max(8, Math.min(y, box.height - CARD_ROOM_PX)) };
}

export type GraphvizChangeSteppingOptions = {
  changes: readonly GraphvizChange[];
  pannerRef: RefObject<HTMLElement | null>;
  viewportRef: RefObject<HTMLElement | null>;
  panZoom: Pick<ReturnType<typeof useSvgPanZoom>, "getScale" | "setScale" | "centreOnClient" | "onTransform">;
  /** The drawing on screen: a new one needs its light again. */
  svgMarkup: string;
  /** What names a node on this drawing, and the refs across a pair; for Side by side. */
  nodeKind?: "node" | "table";
  portable?: Portable | null;
  /** What stands on the drawing for a change whose own element is not drawn — the folded box that holds it. */
  standIn?: (change: GraphvizChange) => SVGElement | null;
};

/** The card and the position of a Graphviz diagram's steps, and ``openCard`` for a click that opens one. */
export function useGraphvizChangeStepping({ changes, pannerRef, viewportRef, panZoom, svgMarkup, nodeKind = "node", portable, standIn }: GraphvizChangeSteppingOptions) {
  const { setChangeStepping, joinMirror, joinSteps, mirrorBoth, reportStepCard, stepBoth, useStepCardOpen, isFollowing } = useWorkspace();
  const half = useHalf();
  const writesPair = writesForPair(half);
  const [, setSelected] = usePageSetting<ElementRef | null>("selected", null);
  const [card, setCard] = useState<OpenCard | null>(null);
  const changesRef = useRef(changes);
  changesRef.current = changes;
  const [position, setPosition] = useState<number | null>(null);
  useEffect(() => setPosition(null), [changes]);
  const standInRef = useRef(standIn);
  standInRef.current = standIn;
  // A change's own element; for one the drawing does not show — inside a folded frame — what stands for it.
  const cellOf = useCallback((index: number) => {
    const change = changesRef.current[index];
    if (!change) return null;
    return pannerRef.current?.querySelector<SVGElement>(`[id="${change.cell}"]`) ?? standInRef.current?.(change) ?? null;
  }, [pannerRef]);
  const showCard = useCallback(
    (index: number) => {
      const target = changesRef.current[index]?.card;
      const box = viewportRef.current?.getBoundingClientRect();
      const cell = cellOf(index)?.getBoundingClientRect();
      setCard(target && box && cell ? { target, at: cardPlace(box, cell.right - box.left + 8, cell.top - box.top) } : null);
    },
    [cellOf, viewportRef],
  );
  // Publishing a step rerenders the page. Subscribe only to the stable camera
  // methods so that the fresh panZoom snapshot cannot publish the same step again.
  const { getScale, setScale, centreOnClient } = panZoom;
  const goToChange = useCallback(
    (index: number) => {
      setPosition(index);
      setCard(null);
      if (half && !cellOf(index)) return;
      if (getScale() < STEP_SCALE) setScale(STEP_SCALE);
      const cell = cellOf(index)?.getBoundingClientRect();
      if (cell) centreOnClient(cell.left + cell.width / 2, cell.top + cell.height / 2);
      const element = half ? cellOf(index) : null;
      const ref = element ? elementRefOf(element, nodeKind) : null;
      // A step is a click: it selects in both; the card stands in B, or in A for what only A has (spec 044, FR-014).
      if (ref) setSelected(portable ? portable.toIdentity(ref) : ref);
      if (half?.side !== "a" || changesRef.current[index]?.status === "removed") showCard(index);
    },
    [cellOf, half, nodeKind, getScale, setScale, centreOnClient, portable, setSelected, showCard],
  );
  const mirrorChange = useCallback(
    (index: number | null, open: boolean) => {
      setPosition(index);
      // A half opens the card where a step does: in B, or in A for what only A has (spec 044).
      const here = half?.side !== "a" || (index !== null && changesRef.current[index]?.status === "removed");
      if (index !== null && open && here) showCard(index);
      else setCard(null);
    },
    [half, showCard],
  );
  /** A card of a change stands by its element, wherever the click was: so it stands for a follower too. */
  const openCard = useCallback(
    (target: CardTarget, at: { x: number; y: number }) => {
      const stepped = changesRef.current.findIndex((change) => change.card?.elements[0]?.id === target.elements[0]?.id);
      setPosition(stepped >= 0 ? stepped : null);
      if (stepped >= 0) showCard(stepped);
      else setCard({ target, at });
    },
    [showCard],
  );
  // A follower's picture glides after the followed person's: the card goes with what it stands by.
  const followed = useRef<number | null>(null);
  followed.current = card ? position : null;
  useEffect(
    () =>
      panZoom.onTransform(() => {
        if (isFollowing() && followed.current !== null) showCard(followed.current);
      }),
    [panZoom.onTransform, showCard],
  );
  const side = half?.side ?? null;
  useEffect(() => (side ? joinSteps(side, goToChange) : undefined), [side, goToChange]);
  useEffect(() => (side ? joinMirror(side, mirrorChange) : undefined), [side, mirrorChange]);
  useEffect(() => {
    if (!side) return undefined;
    reportStepCard(side, card !== null);
    return () => reportStepCard(side, false);
  }, [side, card]);
  const cardOfPair = useStepCardOpen();
  useEffect(() => {
    if (writesPair) setChangeStepping(changes.length ? { entries: changes, position, card: side ? cardOfPair : card !== null, go: side ? stepBoth : goToChange, mirror: side ? mirrorBoth : mirrorChange } : null);
  }, [changes, position, card, cardOfPair, goToChange, mirrorChange, side, writesPair]);
  useEffect(() => () => {
    if (writesPair) setChangeStepping(null);
  }, [writesPair]);
  // The change a step arrived at glows, as it wears a halo on the map.
  useLayoutEffect(() => {
    const change = position === null ? null : changes[position];
    const cell = change ? cellOf(position!) : null;
    if (!change || !cell) return undefined;
    cell.style.filter = `drop-shadow(0 0 5px ${MARK_LOOK[change.status].colour})`;
    return () => {
      cell.style.filter = "";
    };
  }, [position, changes, cellOf, svgMarkup]);
  return { card, setCard, openCard };
}
