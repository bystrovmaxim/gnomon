import { createLayoutClient } from "../lib/erdLayoutClient";
import type { ErdDomainsBundle } from "../lib/loadErdDomainsBundle";
import { createContext, useContext, useMemo, useSyncExternalStore } from "react";
import { createCounts } from "../lib/diffCounts";
import { createSteps } from "../lib/changeStepping";
import { createPicking } from "../lib/halfPicking";
import { createHoverCards } from "../lib/hoverCardsOn";
import { settingOfHalf, useHalf } from "../lib/half";
import { createFocus } from "./focusStore";
import { createSurfaces } from "./diagramSurface";
import type { Settings } from "../contract";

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
    return [value === undefined ? fallback : value as T, (next) => {
      const values = { [key]: next };
      applySettings(values);
      onLocalSettings?.(values);
    }];
  }
  return {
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
