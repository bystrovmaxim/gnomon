"use client";

import type { FormPreview, Previews, Surface } from "@maxitor/panel/windows";
import { createContext } from "react";
import type { AnchorPoint, CameraFrame, CameraFrames, CameraPane, PanelFocus, PaneCards, SharedCard } from "@maxitor/panel/protocol";

export const WorkspaceCamera = createContext<{
  motion: (side: CameraPane, point: AnchorPoint | null, click?: boolean) => void;
  panels?: Partial<Record<CameraPane, PanelFocus>>;
  observeFocus: (side: CameraPane, focus: PanelFocus | null) => void;
  blockNavigation?: () => void;
  returnButton: HTMLButtonElement | null;
  pointerEpoch?: number;
  observe: (side: CameraPane, frame: CameraFrame, personal: boolean) => void;
  observeCard: (side: CameraPane, card: SharedCard | null) => void;
  cards?: PaneCards;
  previews?: Previews;
  sharingPreview?: boolean;
  observePreview: (surface: Surface, value: FormPreview | null) => void;
  frames?: CameraFrames;
} | null>(null);

/** Is the link about to change the followed workspace in this tab? */
export function workspaceLink(event: MouseEvent) {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return false;
  const target = event.target as Element | null;
  const link = target?.closest?.<HTMLAnchorElement>("a[href]");
  if (!link || link.target === "_blank" || link.hasAttribute("download") || target?.closest(".mx-node-fold:not(:empty)")) return false;
  return link.origin === location.origin && link.pathname.startsWith("/w/");
}
