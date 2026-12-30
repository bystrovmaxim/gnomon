import { createLayoutClient } from "../lib/erdLayoutClient";
import type { CardFieldsMemory } from "../lib/cardFieldsOpen";
import type { ErdDomainsBundle } from "../lib/loadErdDomainsBundle";
import { createContext, useContext, useCallback, useMemo, useSyncExternalStore } from "react";
import { createCounts } from "../lib/diffCounts";
import { createSteps } from "../lib/changeStepping";
import { createPicking } from "../lib/halfPicking";
import { createHoverCards } from "../lib/hoverCardsOn";
import { settingOfHalf, useHalf } from "../lib/half";
import { createFocus } from "./focusStore";
import { createSurfaces } from "./diagramSurface";
import type { ComponentType, ReactNode } from "react";
import type { FilterSection } from "../components/ui/ErdFilterPanel";
import type { Settings } from "../contract";

export type DrawingFilters = {
  list: readonly FilterSection[];
  toggle: (section: string) => (key: string) => void;
  paint?: { source: string; onPaint(source: string): void } | null;
};

type Host = {
  usePageSetting<T>(name: string, fallback: T): [T, (value: T) => void];
  useCurrentPage(): string | null;
  followedScreen(): { w: number; h: number } | null;
};

/** Scope state to a page. Only the two halves of an explicitly shared comparison coordinate. */
export function createWorkspace(host?: Host, onLocalSettings?: (values: Settings) => void) {
  let settings: Settings = {};
  const subscribers = new Set<() => void>();
  function subscribe(listener: () => void) {
    subscribers.add(listener);
    return () => { subscribers.delete(listener); };
  }
  function applySettings(values: Settings) {
    settings = { ...settings, ...values };
    for (const listener of subscribers) listener();
  }
  function useSetting<T>(name: string, fallback: T): [T, (value: T) => void] {
    const key = settingOfHalf(name, useHalf());
    const value = useSyncExternalStore(subscribe, () => settings[key]);
    // A fresh inline default such as [] must not restart a layout on every render.
    const initial = useMemo(() => fallback, [key, JSON.stringify(fallback)]);
    const update = useCallback((next: T) => {
      const values = { [key]: next };
      applySettings(values);
      onLocalSettings?.(values);
    }, [key]);
    return [value === undefined ? initial : value as T, update];
  }
  return {
    panel: false,
    cardFields: null as CardFieldsMemory | null,
    changePersonalCards: null as ((enabled: boolean) => void) | null,
    ToolbarSlot: null as ComponentType<{ children?: ReactNode }> | null,
    FilterSlot: null as ComponentType<DrawingFilters> | null,
    zoomControls: null as { zoomIn(): void; zoomOut(): void } | null,
    fit: null as (() => void) | null,
    ...createFocus(), ...createSurfaces(), ...createSteps(), ...createCounts(), ...createPicking(),
    ...createHoverCards(Boolean(host)), applySettings,
    useCurrentPage: host?.useCurrentPage ?? (() => null),
    usePageSetting: host?.usePageSetting ?? useSetting,
    followedScreen: host?.followedScreen ?? (() => null),
    layoutClient: createLayoutClient(),
    keptViews: new Map<string, { x: number; y: number; zoom: number } | null>(),
    pairReads: new Map<string, Promise<ErdDomainsBundle>>(),
  };
}

export type Workspace = ReturnType<typeof createWorkspace>;
export const WorkspaceContext = createContext<Workspace | null>(null);
export function useWorkspace(): Workspace {
  const owner = useContext(WorkspaceContext);
  return useMemo(() => owner ?? createWorkspace(), [owner]);
}
export function usePageSetting<T>(name: string, fallback: T) {
  return useWorkspace().usePageSetting(name, fallback);
}
export function useCurrentPage() {
  return useWorkspace().useCurrentPage();
}
