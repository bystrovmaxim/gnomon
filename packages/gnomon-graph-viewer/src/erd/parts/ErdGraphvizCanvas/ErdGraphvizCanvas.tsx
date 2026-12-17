import { useWorkspace } from "../../../shared/workspace";
// src/erd/parts/ErdGraphvizCanvas/ErdGraphvizCanvas.tsx
import Box from "@mui/material/Box";
import Snackbar from "@mui/material/Snackbar";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type ReactElement, type SVGProps } from "react";
import { useSvgLayoutPair } from "../../../lib/useSvgLayoutHash";
import { useSvgDiagramSurface } from "../../../shared/diagramSurface";
import { useGraphvizFocus } from "../../../shared/graphvizFocus";
import { enabledKeys } from "../../../lib/freshGraph";
import { useCurrentPage, usePageSetting } from "../../../shared/workspace";
import { CollapseAllButton, CollapseFramesButton, HoverCardsButton, ZoomToolbar } from "../../../components/ui/ZoomToolbar";
import { ErdFilterPanel, type ErdFilterRow } from "../../../components/ui/ErdFilterPanel";
import { erdPaintSource, paintSettingName, type PaintSection } from "../../../lib/erdPaint";
import { OneHopToggle } from "../../../components/ui/OneHopToggle";
import { useSvgPanZoom, WHEEL_ZOOM_SHIELD_SX } from "../../hooks/useSvgPanZoom";
import {
  buildDotSource,
  CONTOUR_ID_PREFIX,
  DOMAIN_CONTOUR_ID_PREFIX,
  ERD_KIND_PAINT_PALETTE,
  erdGraphvizEngine,
  setErdPaint,
  erdEdgeId,
  erdCellId,
  type ErdEntity,
  type ErdGraphPayload,
  type ErdGroup,
  type ErdGraphvizLayout,
  type ErdRelation,
  foldPlan,
  isContourId,
  tableResource,
  erdPaintColours,
  standInColoursOf,
  type ErdPaintSource,
} from "../../../lib/buildDotSource";
import { enrichErdDataForViewer } from "../../../lib/enrichErdData";
import { filterGraphByKinds, kindsOnDiagram, pruneGraphToEntities } from "../../../lib/erdKindFilter";
import { physicalViewAvailable, resourcesOfDiagram, resourcesOnDiagram } from "../../../lib/erdResourceFilter";
import { useErdResourceSettings } from "../../../lib/erdResourceSettings";
import { copyEntity, erdViewSetting, physicalDrawing, viewLayout } from "../../../lib/erdViews";
import { ErdModelPill } from "./ErdModelPill";
import { changeRowsFor, changeDiskUri, changesOnDiagram, domainsOn, filterGraphByChanges, onScreen, tablesToDraw } from "../../../lib/erdFilterPresence";
import { mergeRelationsOnScreen } from "../../../lib/mergeErdRelations";
import { diagramCounts, erdHolds, erdOfSide, erdPortable, nothingChanged, unmarked } from "../../../lib/erdDiff";
import { HalfNote } from "../../../shared/HalfNote";
import { svgOfHalf, useHalf, writesForPair } from "../../../lib/half";
import { useHalfPicking, useSelectedElement } from "../../../lib/halfPicking";
import { erdChanges } from "../../../lib/erdDiffCard";
import { erdSubject, fromAfar, litBy } from "../../../lib/erdCard";
import { erdFolds } from "../../../lib/erdCollapse";
import { cardBeside, lineBoxes } from "../../../lib/cardPlace";
import { useHoverCard } from "../../../lib/useHoverCard";
import { ElementCard, type CardProjection, type CardSubject } from "../../../shared/ElementCard";
import { elementRefOf, elementsOf, type HoverCards } from "../../../shared/graphvizFocus";
import { cardFor, type ElementRef } from "../../../shared/focusStore";
import { useGraphvizChangeStepping } from "../../../lib/useGraphvizChangeStepping";
import { DiffCard } from "../../../components/history/DiffCard";
import { COPY_CLICK_SLOP_PX } from "../../../lib/erdCopy";
import type { ErdDomainsBundle } from "../../../lib/loadErdDomainsBundle";
import { bindNameCopy } from "../../../lib/erdCopy";
import { indexPaint, paintDrawing, type ErdPaintIndex } from "../../../lib/erdRepaint";
import { foldedBoxOf, hideWhatLeaves, nodesOfDot } from "../../../lib/erdLeaving";
import { addContourHitAreas, addEdgeHitAreas, addEndLabelBadgesLazily, bindLineHover, erdDetailSx, seenFromAfar, setErdDetail, clearTableFocus, clickFolds, erdBundleSx, erdContourHoverSx, erdEndLabelSx, erdLineHoverSx, focusTables, holdTableFocus } from "../../../lib/erdPostPass";
import { postProcessGraphvizSvgDom } from "../../../lib/sanitizeGraphvizSvgOverlays";
import { kindLegendDiskUri, svgDataUriForInterchangeDomainLegend } from "../../../lib/icons";
import { diagramCanvasEmptyMessageSx } from "../../../lib/ui";
import {
  LayoutGlyphCirco,
  LayoutGlyphDotLR,
  LayoutGlyphDotTB,
  LayoutGlyphFdp,
  LayoutGlyphNeato,
} from "./layoutEngineGlyphs";

function mergeDomainPayloads(parts: ErdGraphPayload[]): ErdGraphPayload {
  const nodeById = new Map<string, ErdEntity>();
  const seenRelations = new Set<string>();
  const relationsOut: ErdRelation[] = [];
  const edgeSig = (e: ErdRelation) => `${e.source}\u001f${e.target}\u001f${e.label ?? ""}`;
  const groupsOut: ErdGroup[] = [];
  const seenGroups = new Set<string>();
  for (const part of parts) {
    for (const n of part.entities ?? []) nodeById.set(n.id, n);
    for (const e of part.relations ?? []) {
      const sig = edgeSig(e);
      if (seenRelations.has(sig)) continue;
      seenRelations.add(sig);
      relationsOut.push(e);
    }
    for (const g of part.groups ?? []) {
      if (seenGroups.has(g.group_id)) continue;
      seenGroups.add(g.group_id);
      groupsOut.push(g);
    }
  }
  return { entities: [...nodeById.values()], relations: relationsOut, groups: groupsOut };
}

function getMergedFromDomains(enriched: Record<string, unknown>, enabled: Set<string>): ErdGraphPayload {
  const domainsRaw = enriched.domains;
  if (!domainsRaw || typeof domainsRaw !== "object") {
    return { entities: [], relations: [] };
  }
  const domains = domainsRaw as Record<
    string,
    { entities?: ErdEntity[]; relations?: ErdRelation[]; groups?: ErdGroup[] }
  >;
  const keys = Object.keys(domains);
  if (!keys.length) return { entities: [], relations: [] };
  const on = keys.filter((k) => enabled.has(k));
  if (!on.length) return { entities: [], relations: [] };
  if (on.length === 1) {
    const slice = domains[on[0]!]!;
    return { entities: slice.entities ?? [], relations: slice.relations ?? [], groups: slice.groups ?? [] };
  }
  const merged = mergeDomainPayloads(
    on.map((k) => ({
      entities: domains[k]!.entities ?? [],
      relations: domains[k]!.relations ?? [],
      groups: domains[k]!.groups ?? [],
    })),
  );
  // A line whose ends came from two slices is only in the request-wide list.
  const requestRelations = Array.isArray(enriched.relations) ? (enriched.relations as ErdRelation[]) : undefined;
  const onScreen = new Set((merged.entities ?? []).map((e) => e.id));
  return { ...merged, relations: mergeRelationsOnScreen(requestRelations, merged.relations ?? [], onScreen) };
}

function readEntityQual(e: ErdEntity): string | null {
  const q = e.domain_qualname?.trim();
  if (q) return q;
  const raw = (e as unknown as Record<string, unknown>).domain_qualname;
  return typeof raw === "string" && raw.trim() ? raw.trim() : null;
}

function collectEntityQualifiers(entities: ErdEntity[] | undefined, fallbackQual: string | null): string[] {
  const s = new Set<string>();
  for (const e of entities ?? []) {
    const q = readEntityQual(e) ?? fallbackQual;
    if (q) s.add(q);
  }
  return [...s].sort();
}

function filterGraphByEntityQuals(
  data: ErdGraphPayload,
  enabled: Set<string>,
  fallbackQual: string | null,
): ErdGraphPayload {
  return pruneGraphToEntities(data, (e) => {
    const q = readEntityQual(e) ?? fallbackQual;
    return q != null && q !== "" && enabled.has(q);
  });
}

export type ErdGraphvizCanvasProps = {
  bundle: ErdDomainsBundle;
  /** Increments only when the async loader has accepted a new bundle. */
  bundleVersion: number;
  includeOneHop: boolean;
  onIncludeOneHopChange: (next: boolean) => void;
  /** One-hop is offered on a domain's ERD only, never on the ERD of all domains (spec 071, FR-017). */
  oneHopAvailable: boolean;
};

const LAYOUT_TOOLS: {
  value: ErdGraphvizLayout;
  title: string;
  Glyph: (props: SVGProps<SVGSVGElement>) => ReactElement;
}[] = [
  { value: "gv-dot-lr", title: "Dot — left to right", Glyph: LayoutGlyphDotLR },
  { value: "gv-dot-tb", title: "Dot — top to bottom", Glyph: LayoutGlyphDotTB },
  { value: "gv-neato", title: "Neato (spring)", Glyph: LayoutGlyphNeato },
  { value: "gv-fdp", title: "FDP (force)", Glyph: LayoutGlyphFdp },
  { value: "gv-circo", title: "Circo (circular)", Glyph: LayoutGlyphCirco },
];


/**
 * How a framed drawing fits: Graphviz's own box, which holds the frames and their names by Graphviz's own estimate and is
 * the same in every browser — a fit that measured the drawn text would differ by a few pixels between two screens, and a
 * follower would glide after each new picture (spec 038, spec 070). A drawing without frames fits its tables and lines.
 */
const FRAMED_FIT = { fitToViewBox: true, fitMarginPx: 8 };
/** How long a hover waits before lighting a table: a pointer passing over small tables at a distance stays quiet. */
const HOVER_INTENT_MS = 100;

export function ErdGraphvizCanvas({
  bundle,
  bundleVersion,
  includeOneHop,
  onIncludeOneHopChange,
  oneHopAvailable,
}: ErdGraphvizCanvasProps) {
  const { layoutClient, panel } = useWorkspace();
  const clipScope = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  useEffect(() => layoutClient.acquire(), [layoutClient]);
  const { setDiffCounts, useDiffNames, isFollowing, mirroredFocus, reportHover } = useWorkspace();
  const [svgMarkup, setSvgMarkup] = useState("");
  /** Graphviz's output before the post-passes; its hash fixes every node's position (FR-005, FR-090). */
  const [rawSvg, setRawSvg] = useState("");
  const [svgRenderVersion, setSvgRenderVersion] = useState(0);
  const [renderError, setRenderError] = useState<string | null>(null);
  const [gvBusy, setGvBusy] = useState(false);
  const [copyMessage, setCopyMessage] = useState<string | null>(null);

  const enriched = useMemo(
    () => enrichErdDataForViewer(bundle as unknown as Record<string, unknown>),
    [bundle],
  );

  const domainKeyList = useMemo(() => {
    const d = enriched.domains as Record<string, unknown> | undefined;
    return d ? Object.keys(d).sort() : [];
  }, [enriched]);

  const multiTab = domainKeyList.length > 1;

  // The diagram's base: every table of the drawing that is open, before any filter. The filter rows come from it,
  // so a filter never adds or removes another filter's rows (spec 038). The physical view is offered only when the
  // graph says where entities lie and at least one table of the base is kept by a resource (spec 071).
  const baseGraph = useMemo(() => getMergedFromDomains(enriched, new Set(domainKeyList)), [enriched, domainKeyList]);
  const baseEntities = baseGraph.entities ?? [];
  const physicalAvailable = useMemo(() => physicalViewAvailable(bundle.storage_known, baseEntities), [bundle.storage_known, baseEntities]);

  const bundleEntityTotal = useMemo(() => {
    const d = enriched.domains as Record<string, { entities?: ErdEntity[] }> | undefined;
    if (!d) return 0;
    let n = 0;
    for (const slice of Object.values(d)) {
      n += slice.entities?.length ?? 0;
    }
    return n;
  }, [enriched]);

  /** The domains switched on; ``null`` until someone chooses, which means all of them. */
  const [chosenDomains, setChosenDomains] = usePageSetting<string[] | null>("domains", null);
  /** Single-domain ERD: tables switched off, so a table 1-hop brings in later starts on. */
  const [disabledEntityList, setDisabledEntityList] = usePageSetting<string[]>("disabled_entities", []);
  /** Entity kinds switched off; a kind the graph gains later starts on. */
  const [disabledKindList, setDisabledKindList] = usePageSetting<string[]>("disabled_kinds", []);
  /** The view, the resources switched off and the frames folded (spec 070): page settings, shared in a room. */
  const { model: chosenModel, setModel, disabledResources, toggleResource, foldedContours, toggleFold, unfold, foldAll, unfoldAll } = useErdResourceSettings();
  // A graph that does not say where entities lie, or whose base no resource keeps, has no physical view: a stored
  // choice of it opens the logical one (spec 071).
  const model = physicalAvailable ? chosenModel : "logical";
  // Page settings: the person's own outside a room, the room's inside one (spec 028, FR-030). The layout and the tables'
  // collapse belong to the view: the logical and the physical one keep their own, and switching one never changes the
  // other (#89).
  const ofView = (name: "layout" | "fields_collapsed" | "fields_except") => erdViewSetting(model, name);
  const [chosenLayout, setLayout] = usePageSetting<ErdGraphvizLayout>(ofView("layout"), "gv-dot-lr");
  // The logical view's boundaries (its domain frames), on or off; the physical view always frames its resources
  // (spec 071). The term is Boundary, as on the use-case.
  const [framesOn, setFramesOn] = usePageSetting<boolean>("boundary", true);
  const framesDrawn = model === "physical" || framesOn;
  // Frames are drawn in every layout (spec 071; ``viewLayout``).
  const { layout } = viewLayout(model, chosenLayout);

  // A domain the model no longer has stops applying (spec 028, FR-076).
  const enabledDomains = useMemo(
    () => new Set(enabledKeys(Object.keys(bundle.domains ?? {}).sort(), chosenDomains)),
    [bundle, chosenDomains],
  );
  const disabledKinds = useMemo(() => new Set(disabledKindList), [disabledKindList]);

  const side = useHalf()?.side ?? null;
  const panZoom = useSvgPanZoom(framesDrawn ? FRAMED_FIT : undefined);
  const { viewportRef, pannerRef, zoomPct, fitToContainer, zoomIn, zoomOut, bindInteractions, resetFitFlag, needsFit, centreOnClient, onTransform, getScale } = panZoom;
  /** The tables the markup on hand was drawn from: a markup older than the tables shown now is never placed again. */
  const markupDataRef = useRef<{ entities: ErdEntity[]; relations?: ErdRelation[] } | null>(null);
  /** The markup on the page, with the paint's stand-ins; where they stand in it; and what the paint makes of them. */
  const placedMarkupRef = useRef<string | null>(null);
  const paintIndexRef = useRef<ErdPaintIndex | null>(null);
  const paintColoursRef = useRef<ReadonlyMap<string, string>>(new Map());
  /** The slot each stand-in of the last picture stands for, and what that picture was made from. */
  const paintSlotsRef = useRef<{ data: unknown; layout: string; slots: ReadonlyMap<string, string> } | null>(null);
  /** Counts repaints that keep the drawing on the page and only set its colours (#85). */
  const [paintVersion, setPaintVersion] = useState(0);
  useSvgDiagramSurface(viewportRef, panZoom, Boolean(svgMarkup) && panZoom.fitted);
  // Rows, lines and bundles pass to the other half by identity; a bundle's place is ``bundlesRef``, set with each drawing (spec 068).
  const portable = useMemo(() => erdPortable(() => ({ entities: markupDataRef.current?.entities ?? [], relations: markupDataRef.current?.relations ?? [], bundles: bundlesRef.current })), []);

  const tabsOn = useMemo(() => (multiTab ? enabledDomains : new Set(domainKeyList)), [multiTab, enabledDomains, domainKeyList]);

  const mergedByTabs = useMemo(() => getMergedFromDomains(enriched, tabsOn), [enriched, tabsOn]);

  const fallbackQual = useMemo(() => {
    if (multiTab || domainKeyList.length === 0) return null;
    const tab0 = domainKeyList[0]!;
    return bundle.domain_qualifiers[tab0]?.trim() || null;
  }, [multiTab, domainKeyList, bundle.domain_qualifiers]);

  const entityQualList = useMemo(
    () => collectEntityQualifiers(mergedByTabs.entities, fallbackQual),
    [mergedByTabs.entities, fallbackQual],
  );

  const enabledEntityQualifiers = useMemo(
    () => new Set(entityQualList.filter((q) => !disabledEntityList.includes(q))),
    [entityQualList, disabledEntityList],
  );

  // The tables the diagram shows before kinds are filtered: its domains (or qualifiers) and one-hop.
  const beforeKinds = useMemo(() => {
    if (multiTab) return mergedByTabs;
    if (enabledEntityQualifiers.size === 0) return { entities: [], relations: [] };
    return filterGraphByEntityQuals(mergedByTabs, enabledEntityQualifiers, fallbackQual);
  }, [multiTab, mergedByTabs, enabledEntityQualifiers, fallbackQual]);

  // A table is on screen only when its domain (or qualifier) and its kind are both on.
  // A kind of change switched off hides its tables like any other filter (spec 038).
  const [offChangeList, setOffChangeList] = usePageSetting<string[]>("disabled_changes", []);
  const offChanges = useMemo(() => new Set(offChangeList), [offChangeList]);
  // The own tables of the domains switched on, filtered; 1-hop then brings back the base's tables one line away from
  // those left — the neighbours from other domains, and any table a filter hid.
  const qualsOn = useMemo(() => domainsOn(bundle.domain_qualifiers, tabsOn), [bundle.domain_qualifiers, tabsOn]);
  const mergedData = useMemo(() => {
    // The resources switched off hide their frames in the physical view, not the tables of the logical one (spec 070).
    const filtered = filterGraphByChanges(filterGraphByKinds(beforeKinds, disabledKinds), offChanges);
    return tablesToDraw(filtered, baseGraph, qualsOn, (entity) => readEntityQual(entity) ?? fallbackQual, includeOneHop);
  }, [beforeKinds, disabledKinds, offChanges, includeOneHop, baseGraph, qualsOn, fallbackQual]);
  // Every resource of the graph frames in the physical view, an empty one too (spec 070, FR-003): the Resources
  // section's rows and the paint point are theirs.
  // On the ERD of one domain only the resources of its tables; on the ERD of all domains every one (#78).
  const baseResources = useMemo(() => resourcesOfDiagram(bundle.resource_ids, baseEntities, multiTab), [bundle.resource_ids, baseEntities, multiTab]);
  const framedResources = useMemo(() => baseResources.filter((resource) => !disabledResources.has(resource)), [baseResources, disabledResources]);

  const erdEmptyOverlay =
    mergedData.entities.length === 0 ? (
      <Typography variant="body2" color="text.secondary" sx={diagramCanvasEmptyMessageSx}>
        {bundleEntityTotal === 0
          ? "No entities in this diagram."
          : "No entities for the selected domains."}
      </Typography>
    ) : null;

  // Each table carries its kind's display name for the header icon's tooltip.
  const labelledData = useMemo(() => {
    const labels = new Map((bundle.entity_kinds ?? []).map((row) => [row.entity_kind, row.label]));
    return {
      ...mergedData,
      entities: mergedData.entities.map((e) => ({ ...e, entity_kind_label: labels.get(e.entity_kind?.trim() || "unknown") })),
    };
  }, [mergedData, bundle.entity_kinds]);
  // In Diff the drawn diagram's counts go to the version button; when nothing on it changed it is drawn as One,
  // nothing faded (spec 038, FR-025, FR-026).
  const counts = useMemo(() => (bundle.diff ? diagramCounts(labelledData.entities, labelledData.relations ?? []) : null), [bundle.diff, labelledData]);
  const pairData = useMemo(() => (counts && nothingChanged(counts) ? unmarked({ ...labelledData, relations: labelledData.relations ?? [] }) : labelledData), [counts, labelledData]);
  const half = useHalf();
  // A half draws what its version has, in its own layout; the counts and the steps stay the pair's (spec 044).
  const sideData = useMemo(() => (half ? erdOfSide(pairData, half.side) : pairData), [half, pairData]);
  // The physical view draws a copy of each entity in each resource that keeps it, and a line per pair of copies (spec 070).
  const physical = useMemo(
    () => (model === "physical" ? physicalDrawing(sideData.entities, sideData.relations ?? [], disabledResources, sideData.groups ?? []) : null),
    [model, sideData, disabledResources],
  );
  const drawnData = useMemo(() => (physical ? { ...sideData, entities: physical.entities, relations: physical.relations, groups: physical.groups } : sideData), [physical, sideData]);
  const writesPair = writesForPair(half);
  useEffect(() => {
    if (writesPair) setDiffCounts(counts);
  }, [counts, writesPair]);
  // The steps through what the drawing marks (spec 040, FR-025e): the list follows the filters, as the counts do.
  // In a half each step points at that change's place on this half's own drawing; one that is not here has none.
  const changes = useMemo(() => {
    if (!counts || nothingChanged(counts)) return [];
    const pair = erdChanges(pairData.entities, pairData.relations ?? []);
    if (!half) return pair;
    const own = new Map(erdChanges(drawnData.entities, drawnData.relations ?? []).map((change) => [change.key, change.cell]));
    return pair.map((change) => ({ ...change, cell: own.get(change.key) ?? "" }));
  }, [counts, pairData, drawnData, half]);
  // A step opens its change's card (spec 038, FR-028); while it stands, a hover opens none (spec 043, FR-009).
  // A change inside a folded frame stands on the frame's box: its step lights and centres the box, and opens its card
  // there (#89). The frames that hold tables are known once the folds are planned, below.
  const foldHolderRef = useRef<ReadonlyMap<string, string>>(new Map());
  const standIn = useCallback(
    (change: { owners?: readonly string[] }) => (pannerRef.current ? foldedBoxOf(pannerRef.current, foldHolderRef.current, change.owners ?? []) : null),
    [pannerRef],
  );
  const { card, setCard } = useGraphvizChangeStepping({ changes, pannerRef, viewportRef, panZoom, svgMarkup, nodeKind: "table", portable, standIn });
  const hoverCard = useHoverCard<CardSubject>(card !== null);
  // A card that closes or gives way to another — a click, Escape, a new drawing — lets go of the highlight it held, so no
  // drawing stays dimmed with nothing lit (#89).
  const heldCardKey = !card && hoverCard.shown ? hoverCard.shown.key : null;
  useEffect(() => {
    if (pannerRef.current) holdTableFocus(pannerRef.current, false);
  }, [heldCardKey]);
  const { want: wantCard, wantNow: wantCardNow, close: closeCard, hold: holdCard, release: leaveCard } = hoverCard;
  // A cell's index means a table of the picture on screen, which lags the tables chosen while a new one is laid out.
  const drawnTables = useCallback(() => ({ entities: markupDataRef.current?.entities ?? [], relations: markupDataRef.current?.relations ?? [] }), []);
  const projection = useMemo<CardProjection>(() => {
    const frame = () => ({ picture: pannerRef.current!.getBoundingClientRect(), stage: viewportRef.current!.getBoundingClientRect(), scale: panZoom.getScale() });
    return {
      toDiagram: ({ x, y }) => {
        const { picture, stage, scale } = frame();
        return { x: (x + stage.left - picture.left) / scale, y: (y + stage.top - picture.top) / scale };
      },
      toStage: ({ x, y }) => {
        const { picture, stage, scale } = frame();
        return { x: x * scale + picture.left - stage.left, y: y * scale + picture.top - stage.top };
      },
    };
  }, [pannerRef, viewportRef, panZoom.getScale]);
  /** The card of ``ref``, placed beside its table, or ``null`` when it has none. */
  const subjectOf = useCallback(
    (ref: ElementRef, elements: readonly Element[], touch = false): CardSubject | null => {
      const panner = pannerRef.current;
      const stage = viewportRef.current?.getBoundingClientRect();
      const { entities, relations } = drawnTables();
      const named = fromAfar(ref, elements.at(-1), entities, touch);
      const facts = panner ? erdSubject(named, entities, panner, relations, bundle.resource_labels, bundlesRef.current, bundle.domain_qualifier_labels, bundle.storage_known, bundle.domain_qualifier_colors) : null;
      const [outer, inner] = [elements[0], named === ref ? elements.at(-1) : elements[0]];
      if (!facts || !stage || !outer || !inner) return null;
      // A line's box can span the screen: the card stands by its middle.
      const middle = (box: DOMRect) => ({ left: box.left + box.width / 2 - 4, top: box.top + box.height / 2 - 4, right: box.left + box.width / 2 + 4, bottom: box.top + box.height / 2 + 4 });
      const beside = named.kind === "edge" ? middle(outer.getBoundingClientRect()) : outer.getBoundingClientRect();
      const level = named.kind === "edge" ? beside : inner.getBoundingClientRect();
      const lit = litBy(named, entities, relations);
      const avoid = [
        ...lit.tables.flatMap((id) => elementsOf(panner!, { kind: "table", id }).slice(0, 1).map((table) => table.getBoundingClientRect())),
        ...lit.lines.flatMap((line) => {
          const edge = panner!.querySelector(`[id="${erdEdgeId(line)}"]`);
          return edge ? lineBoxes(edge) : [];
        }),
      ];
      return { ...facts, at: cardBeside(stage, beside, level), around: { beside, level, avoid }, project: projection };
    },
    [bundle.resource_labels, bundle.domain_qualifier_labels, bundle.storage_known, drawnTables, pannerRef, projection, viewportRef],
  );
  const hoverCards = useMemo<HoverCards>(
    () => ({
      has: (ref) =>
        pannerRef.current !== null &&
        erdSubject(ref, drawnTables().entities, pannerRef.current, drawnTables().relations, bundle.resource_labels, bundlesRef.current, bundle.domain_qualifier_labels, bundle.storage_known, bundle.domain_qualifier_colors) !== null,
      show: (ref, elements) => wantCard(ref ? subjectOf(ref, elements) : null),
      open: (ref, elements) => {
        const subject = subjectOf(ref, elements);
        if (subject) wantCardNow(subject);
      },
      close: closeCard,
    }),
    [bundle.resource_labels, bundle.domain_qualifier_labels, bundle.storage_known, closeCard, drawnTables, pannerRef, subjectOf, wantCard, wantCardNow],
  );
  // Hover and tooltip shared with followers, and the followed person's shown here (spec 029).
  useGraphvizFocus(pannerRef.current, svgMarkup, useCurrentPage(), "table", hoverCards, portable);
  // A card stands beside what it describes: a move or a new drawing takes that away, by whatever caused it.
  // For a follower it stays as long as the followed person holds it, and goes with the picture.
  const moveOrClose = useCallback(() => {
    const ref = isFollowing() ? cardFor(mirroredFocus()?.panels, side) : null;
    const panner = pannerRef.current;
    const subject = ref && panner ? subjectOf(ref, elementsOf(panner, ref)) : null;
    if (subject) wantCardNow(subject);
    else closeCard();
  }, [closeCard, pannerRef, subjectOf, wantCardNow]);
  useEffect(() => onTransform(moveOrClose), [moveOrClose, onTransform]);
  useEffect(() => moveOrClose(), [moveOrClose, svgMarkup]);
  // Tables collapsed to their keys (spec 043): one switch and the tables that differ from it, both page settings.
  const [fieldsCollapsed, setFieldsCollapsed] = usePageSetting<boolean>(ofView("fields_collapsed"), false);
  const [fieldsExcept, setFieldsExcept] = usePageSetting<string[]>(ofView("fields_except"), []);
  const selectedRow = useSelectedElement();
  const keptRow = selectedRow?.kind === "row" ? selectedRow.id : null;
  const folds = useMemo(() => erdFolds(drawnData.entities, drawnData.relations ?? [], fieldsCollapsed, new Set(fieldsExcept), keptRow), [drawnData, fieldsCollapsed, fieldsExcept, keptRow]);
  const foldedData = useMemo(
    () => ({
      ...drawnData,
      folds,
      model: framesDrawn ? model : undefined,
      domain_labels: bundle.domain_qualifier_labels,
      domain_colors: bundle.domain_qualifier_colors,
      resource_ids: framedResources,
      resource_labels: bundle.resource_labels,
      resource_colors: bundle.resource_colors,
      same: physical?.same ?? [],
      folded_contours: foldedContours,
    }),
    [drawnData, folds, model, framesDrawn, bundle.domain_qualifier_labels, bundle.domain_qualifier_colors, framedResources, bundle.resource_labels, bundle.resource_colors, physical, foldedContours],
  );
  // The bundles of the drawing on screen (spec 065): its lines to folded boxes, for their hover and their card.
  const plan = useMemo(() => foldPlan(foldedData), [foldedData]);
  const bundles = plan.bundles;
  foldHolderRef.current = plan.holder;
  const bundlesRef = useRef(bundles);
  bundlesRef.current = bundles;
  // The frames this drawing shows: a resource's in the physical view, a domain's in the logical one. The boundaries'
  // switch folds every one of them into its box, apart from the tables' own collapse (spec 071).
  const drawnFrameIds = useMemo(() => {
    if (!framesDrawn) return [] as string[];
    if (model === "physical") return framedResources.map((resource) => `${CONTOUR_ID_PREFIX}${resource}`);
    return [...new Set(drawnData.entities.map((entity) => entity.domain_qualname ?? "").filter((qual) => qual !== ""))].map((qual) => `${DOMAIN_CONTOUR_ID_PREFIX}${qual}`);
  }, [framesDrawn, model, framedResources, drawnData]);
  const allFramesFolded = drawnFrameIds.length > 0 && drawnFrameIds.every((frame) => foldedContours.has(frame));
  const toggleContourRef = useRef(toggleFold);
  toggleContourRef.current = toggleFold;
  const unfoldContoursRef = useRef(unfold);
  unfoldContoursRef.current = unfold;
  const allCollapsed = fieldsCollapsed && fieldsExcept.length === 0;
  const canCollapse = useMemo(() => [...folds.values()].some((fold) => fold.hidden.size > 0), [folds]);
  /** Where the header of the table just toggled stood, so the new drawing keeps it there (FR-029). */
  const keptHeaderRef = useRef<{ table: number; left: number; top: number } | null>(null);
  const toggleFoldRef = useRef<(table: number, header: Element | null) => void>(() => undefined);
  toggleFoldRef.current = (table, header) => {
    const id = drawnTables().entities[table]?.id;
    if (!id) return;
    const box = header?.getBoundingClientRect();
    keptHeaderRef.current = box ? { table, left: box.left, top: box.top } : null;
    closeCard();
    setFieldsExcept(fieldsExcept.includes(id) ? fieldsExcept.filter((each) => each !== id) : [...fieldsExcept, id].sort());
  };
  // which filter section paints the headers in Diff, and the kinds of change switched off.
  // A kind's colour is its place in the model's list of kinds, not in this diagram's: the same kind is the same
  // colour on every diagram, for everyone.
  const kindPaint = useMemo(() => {
    const place = new Map((bundle.entity_kinds ?? []).map((row, index) => [row.entity_kind, index]));
    return Object.fromEntries(
      kindsOnDiagram(bundle.entity_kinds ?? [], baseEntities).map((row) => [row.entity_kind, ERD_KIND_PAINT_PALETTE[(place.get(row.entity_kind) ?? 0) % ERD_KIND_PAINT_PALETTE.length]]),
    );
  }, [bundle.entity_kinds, baseEntities]);
  // What paints the headers is a page setting, One's and Diff's apart: a room shares it, the address carries it.
  const diffDrawing = Boolean(bundle.diff);
  // ``null`` until the reader chooses: the physical view's own default, resources, is not a choice of Domains.
  const [chosenPaint, setChosenPaint] = usePageSetting<PaintSection | null>(paintSettingName(diffDrawing), null);
  // Resources paint only the physical view; there they paint until someone chooses another section (spec 070).
  const paintSections: PaintSection[] = [
    "domains",
    ...(Object.keys(kindPaint).length > 1 ? (["kinds"] as const) : []),
    ...(model === "physical" && baseResources.length > 0 ? (["resources"] as const) : []),
    ...(diffDrawing && changesOnDiagram(baseEntities).length > 0 ? (["changes"] as const) : []),
  ];
  const paintSection = erdPaintSource(paintSections, chosenPaint, model === "physical", diffDrawing);
  // The paint is CSS, not the DOT (spec 071): the tables and frames carry ``data-*`` tags, and this is its stylesheet.
  // A repaint rewrites it, laying nothing out.
  const paintKey = `${paintSection}|${JSON.stringify(kindPaint)}|${JSON.stringify(bundle.resource_colors)}|${JSON.stringify(bundle.domain_qualifier_colors)}`;
  // What the Graphviz text is painted by: a section's name, and the colours of its rows when kinds or resources paint.
  const paint = useMemo(
    (): { source: ErdPaintSource; colours: Readonly<Record<string, string>> } =>
      paintSection === "resources"
        ? { source: "resource", colours: bundle.resource_colors }
        : { source: paintSection === "domains" ? "domain" : paintSection === "kinds" ? "kind" : "change", colours: kindPaint },
    [paintSection, kindPaint, bundle.resource_colors],
  );
  const applyPaint = useCallback(() => setErdPaint(paint.source, paint.colours), [paint]);
  const diffNames = useDiffNames();
  const ownBase = useMemo(() => (half ? erdOfSide({ ...baseGraph, entities: baseGraph.entities ?? [] }, half.side) : null), [half, baseGraph]);
  const halfNote = useHalfPicking({
    pannerRef,
    viewportRef,
    centreOnClient,
    drawing: svgMarkup,
    nodeKind: "table",
    holds: (ref) => (ownBase ? erdHolds(ownBase, ref) : false),
    portable,
  });
  useEffect(() => () => {
    if (writesPair) setDiffCounts(null);
  }, [writesPair]);

  // The text Graphviz is given carries the colours too: two tabs painting differently must not claim one input.
  const dot = useMemo(() => {
    applyPaint();
    return buildDotSource(foldedData, layout);
  }, [foldedData, layout, applyPaint]);
  // The picture's hash and the text Graphviz was given, hashed with it as one pair: the settings digest a room
  // compares layouts under (FR-093).
  // The view goes in too: with frames on or off, Neato, FDP and Circo are given the same DOT and draw two pictures.
  const layoutPair = useSvgLayoutPair(rawSvg, `${erdGraphvizEngine(layout)}\n${foldedData.model ?? "plain"}\n${dot}`);

  // A new graph, another layout mode, the other view, the frames switched on or off, or every frame folded or unfolded
  // at once make another picture: it fits again. A filter, one fold or new colours keep the camera where the person put
  // it (spec 071, FR-018) — the drawing they toggled a filter on must not jump under them.
  const shape = `${layout}|${model}|${framesDrawn}|${allFramesFolded}`;
  const prevDrawingRef = useRef<{ bundle: unknown; shape: string } | null>(null);
  // Counts the pictures of another shape, and says which one the markup on its way to the page was asked for and which
  // one the view was last fitted to: the old drawing may be fitted again while the new one is still being laid out off
  // the page, and the new one must fit all the same (#89).
  const shapeCountRef = useRef(0);
  const markupShapeRef = useRef(0);
  const fittedShapeRef = useRef(-1);
  useLayoutEffect(() => {
    const previous = prevDrawingRef.current;
    if (!previous || previous.bundle !== bundleVersion || previous.shape !== shape) {
      prevDrawingRef.current = { bundle: bundleVersion, shape };
      shapeCountRef.current += 1;
      resetFitFlag();
    }
  }, [bundleVersion, shape, resetFitFlag]);

  useEffect(() => {
    let cancelled = false;
    setGvBusy(true);
    setRenderError(null);
    setRawSvg("");
    // The picture is made off the page, in the layout worker, with stand-ins for the paint's colours: the drawing on the
    // page stays live meanwhile, and a picture that differs from it only in colours is repainted where it is (#85).
    const askedShape = shapeCountRef.current;
    layoutClient.layout({ data: foldedData, layout, paint })
      .then(({ rawSvg: laidOut, markup, colours, slots }) => {
        if (cancelled) return;
        markupShapeRef.current = askedShape;
        setRawSvg(laidOut);
        paintColoursRef.current = colours;
        paintSlotsRef.current = { data: foldedData, layout, slots };
        if (markup === placedMarkupRef.current && markupDataRef.current === drawnData) {
          setPaintVersion((v) => v + 1);
          return;
        }
        markupDataRef.current = drawnData;
        setSvgMarkup(markup);
        setSvgRenderVersion((v) => v + 1);
      })
      .catch((e) => {
        if (!cancelled) setRenderError(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (!cancelled) setGvBusy(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
    // ``frames``: Neato, FDP and Circo get the same DOT with frames and without, the composer drawing the frames; the
    // switch must lay out again all the same (spec 071).
  }, [dot, drawnData, layout, bundleVersion, resetFitFlag, paintKey, foldedData.model]);

  // A new paint shows at once: the drawing on the page takes its colours by slot, before the frame is painted; the
  // picture laid out off the page confirms them (spec 071, SC-007; #85).
  useLayoutEffect(() => {
    const svg = pannerRef.current?.querySelector("svg");
    const last = paintSlotsRef.current;
    if (!svg || !paintIndexRef.current || !last || last.data !== foldedData || last.layout !== layout) return;
    setErdPaint(paint.source, paint.colours);
    paintColoursRef.current = standInColoursOf(last.slots, erdPaintColours(foldedData));
    paintDrawing(svg, paintIndexRef.current, paintColoursRef.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [paint]);

  // A fold or a filter change shows at once: what the new picture no longer holds leaves the drawing on the page while
  // the new one is laid out off it — for the reader, and for a room follower applying a received setting (#85).
  // A change of the view's shape — frames on or off, every frame folded or unfolded, another layout or view — makes a
  // picture of its own: the old one stays as it is until the new one replaces it, fitted, with no frame between (#89).
  useLayoutEffect(() => {
    const svg = pannerRef.current?.querySelector("svg");
    if (svg && placedMarkupRef.current && markupShapeRef.current === shapeCountRef.current) hideWhatLeaves(svg, nodesOfDot(dot));
  }, [dot]);

  useLayoutEffect(() => {
    const svg = pannerRef.current?.querySelector("svg");
    if (!paintVersion || !svg || !paintIndexRef.current) return;
    paintDrawing(svg, paintIndexRef.current, paintColoursRef.current);
  }, [paintVersion]);

  useLayoutEffect(() => {
    if (!svgMarkup) return;
    const panner = pannerRef.current;
    if (!panner) return;
    // The tables changed and their new picture is still being laid out: the old one stays as it is, not placed again.
    if (markupDataRef.current !== drawnData) return;
    // The markup is placed here, not through ``dangerouslySetInnerHTML``: React re-applied that prop on
    // every render of the canvas (a zoom click is enough) and replaced the SVG, so the size, the table
    // hover and every listener bound below were lost on the drawing the user actually sees.
    const markup = svgOfHalf(svgMarkup, half);
    panner.innerHTML = panel ? markup.replaceAll("erd-fill-clip-", "erd-fill-clip-" + clipScope + "-") : markup;
    placedMarkupRef.current = svgMarkup;

    const ac = new AbortController();
    const svg = panner.querySelector("svg");
    if (svg instanceof SVGSVGElement) {
      // Keep Graphviz as a real-size SVG canvas. If width/height are just removed,
      // browsers can fall back to a 300x150 SVG viewport and zoom math collapses.
      svg.removeAttribute("width");
      svg.removeAttribute("height");
      const vb = svg.viewBox.baseVal;
      if (Number.isFinite(vb.width) && vb.width > 0) {
        svg.style.width = `${vb.width}px`;
      }
      if (Number.isFinite(vb.height) && vb.height > 0) {
        svg.style.height = `${vb.height}px`;
      }

      postProcessGraphvizSvgDom(svg);
      if (panel) {
        // The displayed indices can change on filtering or folding. Keep the graph's identity.
        drawnData.relations?.forEach((line, index) => {
          if (!line.source_field) return;
          const path = svg.getElementById(erdEdgeId(index));
          path?.setAttribute("data-erd-edge", line.source + "|entity_relation|" + line.source_field);
        });
        drawnData.entities.forEach((entity, table) => entity.fields?.forEach((field, row) => {
          const name = svg.getElementById("a_" + erdCellId.fieldName(table, row));
          if (!field.foreign_key) name?.setAttribute("data-erd-field", entity.id + ":" + field.name);
        }));
      }
      // The stand-ins become the paint's colours, and are remembered for the next repaint (#85).
      paintIndexRef.current = indexPaint(svg);
      paintDrawing(svg, paintIndexRef.current, paintColoursRef.current);
      // The level of detail follows the zoom: a pan never crosses a threshold, so only a zoom changes a class.
      setErdDetail(svg, getScale());
      ac.signal.addEventListener("abort", onTransform(() => setErdDetail(svg, getScale())));
      addEdgeHitAreas(svg);
      addContourHitAreas(svg);
      addEndLabelBadgesLazily(svg, ac.signal);
      bindLineHover(svg, drawnData.relations, drawnData.entities, ac.signal, bundlesRef.current);
    }
    bindNameCopy(panner, setCopyMessage, ac.signal);
    let press: { x: number; y: number } | null = null;
    panner.addEventListener("pointerdown", (event) => void (press = { x: event.clientX, y: event.clientY }), { signal: ac.signal });
    const stayed = (event: MouseEvent) => press !== null && Math.hypot(event.clientX - press.x, event.clientY - press.y) <= COPY_CLICK_SLOP_PX;
    // On ``click``, not on the press's end: the new drawing rebinds the pan, and must not do so before ``mouseup`` has ended it.
    // A click on a frame's empty space folds it; a click on its folded box unfolds it; a click on a bundle unfolds the
    // folded boxes at its ends (spec 065, spec 071).
    panner.addEventListener(
      "click",
      (event) => {
        const target = event.target as Element | null;
        if (!target?.closest || !stayed(event)) return;
        const frameId = clickFolds(target, true);
        if (frameId) {
          toggleContourRef.current(frameId);
          return;
        }
        const line = target.closest('g.edge[id^="rb"]');
        const opened = line ? bundlesRef.current.find((each) => each.id === line.id) : undefined;
        if (opened) unfoldContoursRef.current([opened.source, opened.target].filter(isContourId));
      },
      { signal: ac.signal },
    );
    panner.addEventListener(
      "click",
      (event) => {
        const control = (event.target as Element | null)?.closest?.('g[id^="a_cl"]');
        if (!control || !stayed(event)) return;
        const table = Number(control.id.slice(4));
        toggleFoldRef.current(table, panner.querySelector(`[id="a_hd${table}"]`));
      },
      { signal: ac.signal },
    );
    // A tap has no hover to rest on: it opens the card, and the card's button copies (FR-008).
    panner.addEventListener(
      "pointerup",
      (event) => {
        const target = event.target as Element | null;
        if (event.pointerType !== "touch" || !target || !stayed(event) || target.closest?.('g[id^="a_cl"]')) return;
        const ref = elementRefOf(target, "table");
        const subject = ref ? subjectOf(ref, elementsOf(panner, ref), true) : null;
        if (!ref || !subject) return;
        reportHover(ref);
        wantCardNow(subject);
      },
      { signal: ac.signal },
    );

    // Hovering a copy lights every copy of its entity (spec 070, FR-004). The light waits a moment, so a pointer
    // crossing many small tables at a distance does not flash the drawing on every one (spec 071, FR-018).
    let hoverTimer: ReturnType<typeof setTimeout> | null = null;
    const later = (act: () => void, trusted = true) => {
      if (!trusted) return act();
      if (hoverTimer !== null) clearTimeout(hoverTimer);
      hoverTimer = setTimeout(act, HOVER_INTENT_MS);
    };
    const onEnter = (evt: Event) => {
      // From afar the line hover lights the table with all its lines and the tables they join (``bindLineHover``).
      if (seenFromAfar(evt.currentTarget as Element) && relationsOf((evt.currentTarget as Element).querySelector("title")?.textContent?.trim() || "")) return;
      const id = (evt.currentTarget as Element).querySelector("title")?.textContent?.trim() || "";
      later(() => focusTables(panner, new Set(drawnData.entities.filter((entity) => copyEntity(entity.id) === copyEntity(id)).map((entity) => entity.id).concat(id))), evt.isTrusted);
    };
    const relationsOf = (id: string) => drawnData.relations.some((line) => line.source === id || line.target === id);
    const onLeave = (evt: Event) => later(() => clearTableFocus(panner), evt.isTrusted);

    panner.querySelectorAll("g.node").forEach((node) => {
      (node as HTMLElement).style.cursor = "pointer";
      // A folded box lights its own bundles (``bindLineHover``), not the lines of a table.
      if (isContourId(node.querySelector("title")?.textContent?.trim() ?? "")) return;
      node.addEventListener("mouseenter", onEnter, { signal: ac.signal });
      node.addEventListener("mouseleave", onLeave, { signal: ac.signal });
    });

    // A new drawing is fitted here, before the frame is painted, so no picture between the old view and the fitted one
    // ever shows; new colours alone keep the view. The triple rAF below fits again only if this one could not measure.
    // Only a drawing of another shape fits: the old one, placed again while the new one is laid out, keeps the view, so
    // nothing jumps between the two; a fit that could not measure is tried again (#89).
    const placedShape = markupShapeRef.current;
    const fitIfNew = () => {
      if (fittedShapeRef.current === placedShape) return;
      fitToContainer();
      if (!needsFit()) fittedShapeRef.current = placedShape;
    };
    fitIfNew();
    const kept = keptHeaderRef.current;
    keptHeaderRef.current = null;
    const header = kept ? panner.querySelector(`[id="a_hd${kept.table}"]`)?.getBoundingClientRect() : null;
    const stage = header ? viewportRef.current?.getBoundingClientRect() : null;
    if (kept && header && stage) centreOnClient(stage.left + stage.width / 2 + header.left - kept.left, stage.top + stage.height / 2 + header.top - kept.top);
    let unbindPan: (() => void) | undefined;
    let cancelled = false;

    const doFitAndBind = () => {
      if (cancelled) return;
      fitIfNew();
      unbindPan = bindInteractions();
    };

    let raf1: number;
    let raf2: number;
    let raf3: number;

    raf1 = requestAnimationFrame(() => {
      raf2 = requestAnimationFrame(() => {
        raf3 = requestAnimationFrame(doFitAndBind);
      });
    });

    return () => {
      cancelled = true;
      if (hoverTimer !== null) clearTimeout(hoverTimer);
      ac.abort();
      unbindPan?.();
      cancelAnimationFrame(raf1);
      cancelAnimationFrame(raf2);
      cancelAnimationFrame(raf3);
    };
  }, [svgMarkup, svgRenderVersion, fitToContainer, bindInteractions, drawnData, needsFit]);

  const tabAccents = (enriched.domain_accent_colors ?? {}) as Record<string, string>;

  const qualAccents = useMemo(() => {
    const out: Record<string, string> = {};
    const palette = bundle.domain_qualifier_colors;
    for (const q of entityQualList) {
      // A domain the palette does not list takes the first domain hue, never grey (grey is the kinds').
      out[q] = palette[q] ?? "#3b82f6";
    }
    return out;
  }, [entityQualList, bundle.domain_qualifier_colors]);

  const qualRowLabels = useMemo(() => {
    const byQual = bundle.domain_qualifier_labels ?? {};
    const out: Record<string, string> = {};
    for (const q of entityQualList) {
      const lbl = byQual[q]?.trim();
      if (lbl) out[q] = lbl;
    }
    return Object.keys(out).length > 0 ? out : undefined;
  }, [entityQualList, bundle.domain_qualifier_labels]);

  // Each change is sent as the whole new set, never as a toggle (FR-031).
  const toggleDomain = (key: string) => {
    const next = new Set(enabledDomains);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    setChosenDomains([...next].sort());
  };

  const toggleKind = (kind: string) => {
    const next = new Set(disabledKinds);
    if (next.has(kind)) next.delete(kind);
    else next.add(kind);
    setDisabledKindList([...next].sort());
  };

  // a section that does not paint shows its disks grey — the colours on screen are one section's.
  const choosing = true;
  const domainsGrey = choosing && paintSection !== "domains";
  // One grey for every disk that does not paint: the domains' light grey.
  const IDLE_DISK = "#cbd5e1";
  const changesGrey = choosing && paintSection !== "changes";
  // The rows come from the base; a row with nothing of it on screen is dimmed, never switched on or off for it.
  const shown = onScreen(mergedData.entities, (entity) => readEntityQual(entity) ?? fallbackQual);
  // A domain is on screen by its own tables: a slice also carries its 1-hop neighbours from other domains.
  const tabShown = (key: string) => shown.domains.has(bundle.domain_qualifiers[key]?.trim() || null);
  const changeRows: ErdFilterRow[] = bundle.diff
    ? changeRowsFor(changesOnDiagram(baseEntities)).map(({ key: status, label, absent }) => ({
        key: status, label,
        iconSrc: changeDiskUri(status, !changesGrey),
        on: !offChanges.has(status),
        absent: absent || !shown.changes.has(status),
      }))
    : [];
  const toggleChange = (status: string) => {
    const next = new Set(offChanges);
    if (next.has(status)) next.delete(status);
    else next.add(status);
    setOffChangeList([...next].sort());
  };

  const domainRows: ErdFilterRow[] = multiTab
    ? domainKeyList.map((key) => ({
        key,
        label: bundle.domain_tab_labels?.[key] ?? key,
        iconSrc: svgDataUriForInterchangeDomainLegend(domainsGrey ? "#cbd5e1" : tabAccents[key] || "#3b82f6"),
        on: enabledDomains.has(key),
        absent: !tabShown(key),
      }))
    : entityQualList.map((qual) => ({
        key: qual,
        label: qualRowLabels?.[qual] ?? qual,
        iconSrc: svgDataUriForInterchangeDomainLegend(domainsGrey ? "#cbd5e1" : qualAccents[qual] || "#3b82f6"),
        on: enabledEntityQualifiers.has(qual),
        absent: !shown.domains.has(qual),
      }));

  // Only the kinds this diagram has (spec 029, FR-044).
  const kindRows: ErdFilterRow[] = kindsOnDiagram(bundle.entity_kinds ?? [], baseEntities).map((row) => ({
    key: row.entity_kind,
    label: row.label,
    iconSrc: choosing ? kindLegendDiskUri(row.entity_kind, paintSection === "kinds" ? kindPaint[row.entity_kind] : IDLE_DISK) : kindLegendDiskUri(row.entity_kind),
    on: !disabledKinds.has(row.entity_kind),
    absent: !shown.kinds.has(row.entity_kind),
  }));


  // One row per resource of the graph in the physical view, in the server's colour, the same for everyone (spec 070).
  const shownResources = new Set(drawnData.entities.flatMap((entity) => {
    const resource = tableResource(entity);
    return resource ? [resource] : [];
  }));
  const resourceRows: ErdFilterRow[] =
    model === "physical"
      ? baseResources.map((resource) => ({
          key: resource,
          label: bundle.resource_labels[resource] ?? resource,
          hint: resource,
          iconSrc: svgDataUriForInterchangeDomainLegend(paintSection === "resources" ? (bundle.resource_colors[resource] ?? IDLE_DISK) : IDLE_DISK),
          on: !disabledResources.has(resource),
          absent: !shownResources.has(resource) && resourcesOnDiagram(mergedData.entities).includes(resource),
        }))
      : [];
  // What the pill counts: the domains drawn, and the resource frames drawn (spec 070, FR-001).
  const modelCounts = { logical: new Set(sideData.entities.map((entity) => readEntityQual(entity) ?? fallbackQual ?? "")).size, physical: framedResources.length };

  const toggleEntityQual = (qual: string) => {
    const next = new Set(disabledEntityList);
    if (next.has(qual)) next.delete(qual);
    else next.add(qual);
    setDisabledEntityList([...next].sort());
  };

  return (
    <Box sx={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0, minWidth: 0, position: "relative" }}>
      {renderError && (
        <Typography color="error" variant="body2" sx={{ p: 1 }}>
          {renderError}
        </Typography>
      )}
      <Box
        sx={{
          flex: 1,
          position: "relative",
          minHeight: 0,
          bgcolor: "#f4f5f7",
          backgroundImage: "radial-gradient(rgba(160, 168, 180, 0.42) 1px, transparent 1px)",
          backgroundSize: "20px 20px",
        }}
      >
        {domainRows.length > 0 && (panel || half?.side !== "b") && (
          <ErdFilterPanel
            domainRows={domainRows}
            kindRows={kindRows}
            onToggleDomain={multiTab ? toggleDomain : toggleEntityQual}
            onToggleKind={toggleKind}
            changeRows={changeRows}
            onToggleChange={toggleChange}
            resourceRows={resourceRows}
            onToggleResource={toggleResource}
            paint={choosing ? { source: paintSection, onPaint: (section: string) => setChosenPaint(section as PaintSection) } : null}
          />
        )}
        {half?.side !== "b" && <ErdModelPill model={model} counts={modelCounts} physicalKnown={bundle.storage_known} physicalAvailable={physicalAvailable} onModel={setModel} />}
        {erdEmptyOverlay}
        <HalfNote text={halfNote} />
        {half && !erdEmptyOverlay && drawnData.entities.length === 0 && (
          <Typography variant="body2" color="text.secondary" sx={diagramCanvasEmptyMessageSx}>
            Not in {half.name}
          </Typography>
        )}
        <Snackbar
          open={copyMessage !== null}
          message={copyMessage ?? ""}
          autoHideDuration={1500}
          onClose={() => setCopyMessage(null)}
          anchorOrigin={{ vertical: "bottom", horizontal: "center" }}
          sx={{ position: "absolute", bottom: "64px !important" }}
        />

        <Box
          ref={viewportRef}
          data-layout-hash={layoutPair?.hash}
          data-layout-input={layoutPair?.digest}
          className="erd-svg-viewport"
          onPointerDownCapture={closeCard}
          sx={{
            position: "absolute",
            inset: 0,
            overflow: "hidden",
            cursor: "grab",
            touchAction: "none",
            zIndex: 1,
            "&.erd-panning": { cursor: "grabbing" },
            ...WHEEL_ZOOM_SHIELD_SX,
          }}
        >
          {gvBusy && !svgMarkup && (
            <Typography variant="body2" sx={{ p: 2, color: "text.secondary" }}>
              Loading Graphviz…
            </Typography>
          )}
          <Box
            ref={pannerRef}
            className="erd-svg-panner"
            sx={{
              position: "absolute",
              left: 0,
              top: 0,
              transformOrigin: "0 0",
              display: "block",
              // A hovered line (or every line of a hovered row): thicker, a grey one darker, ends and roles following.
              ...erdLineHoverSx,
              // A hovered resource contour: a wider border (spec 064).
              ...erdContourHoverSx,
              // A line's end labels show only on hover, on a white plate (spec 029, FR-042).
              ...erdEndLabelSx,
              ...erdDetailSx,
              // A bundle's count on its plate (spec 065).
              ...erdBundleSx,
              "@media (prefers-reduced-motion: reduce)": { "& g.edge path": { transition: "none" } },
              "& g[id^='a_cl'], & g[id^='a_cl'] text": { cursor: "pointer" },
              "& svg": {
                display: "block",
                maxWidth: "none",
                width: "auto",
                height: "auto",
                overflow: "visible",
                transformOrigin: "0 0",
              },
            }}
          />
        </Box>

        {card && <DiffCard target={card.target} newer={diffNames?.b ?? "B"} at={card.at} onClose={() => setCard(null)} />}
        {!card && hoverCard.shown && (
          <ElementCard
            key={hoverCard.shown.key}
            subject={hoverCard.shown}
            newer={diffNames?.b ?? "B"}
            onEnter={() => {
              holdCard();
              if (pannerRef.current) holdTableFocus(pannerRef.current, true);
            }}
            onLeave={() => {
              leaveCard();
              if (pannerRef.current) holdTableFocus(pannerRef.current, false);
            }}
            onClose={closeCard}
          />
        )}

        <ZoomToolbar zoomPct={zoomPct} onZoomIn={zoomIn} onZoomOut={zoomOut} onFit={fitToContainer}>
          <Box
            component="span"
            aria-hidden
            sx={{ width: "1px", height: "22px", bgcolor: "rgba(15, 23, 42, 0.12)", flexShrink: 0, mx: "2px" }}
          />
          <ToggleButtonGroup
            exclusive
            size="small"
            value={layout}
            onChange={(_, v: ErdGraphvizLayout | null) => {
              if (v !== null) setLayout(v);
            }}
            sx={{
              flexWrap: "wrap",
              gap: "1px",
              bgcolor: "transparent",
              "& .MuiToggleButtonGroup-grouped": {
                border: 0,
                borderRadius: "8px !important",
                mx: 0,
              },
              "& .MuiToggleButton-root": {
                px: 0.35,
                py: 0.25,
                minWidth: 30,
                fontSize: 15,
                lineHeight: 1,
                border: "none",
                bgcolor: "transparent",
                color: "#64748b",
                "&:hover": {
                  bgcolor: "rgba(15, 23, 42, 0.06)",
                  color: "#0f172a",
                },
                "&.Mui-selected": {
                  color: "#1d4ed8",
                  bgcolor: "transparent !important",
                },
                "&.Mui-selected:hover": {
                  bgcolor: "rgba(15, 23, 42, 0.06) !important",
                  color: "#1d4ed8",
                },
              },
            }}
          >
            {LAYOUT_TOOLS.map(({ value, title, Glyph }) => (
              <ToggleButton key={value} value={value} aria-label={title}>
                <Tooltip title={title} placement="top">
                  <Box
                    component="span"
                    sx={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      width: "1em",
                      height: "1em",
                    }}
                  >
                    <Glyph />
                  </Box>
                </Tooltip>
              </ToggleButton>
            ))}
          </ToggleButtonGroup>
          <Box
            component="span"
            aria-hidden
            sx={{ width: "1px", height: "22px", bgcolor: "rgba(15, 23, 42, 0.12)", flexShrink: 0, mx: "2px" }}
          />
          {model === "logical" && <OneHopToggle checked={framesOn} onChange={setFramesOn} label="Boundary" />}
          {oneHopAvailable && <OneHopToggle checked={includeOneHop} onChange={onIncludeOneHopChange} />}
          {drawnFrameIds.length > 0 && <CollapseFramesButton collapsed={allFramesFolded} onClick={() => (allFramesFolded ? unfoldAll(drawnFrameIds) : foldAll(drawnFrameIds))} />}
          {canCollapse && (
            <CollapseAllButton
              collapsed={allCollapsed}
              onClick={() => {
                setFieldsCollapsed(!allCollapsed);
                setFieldsExcept([]);
              }}
            />
          )}
          <HoverCardsButton />
        </ZoomToolbar>
      </Box>
    </Box>
  );
}
