"use client";

import { createContext } from "react";
import type { AnchorPoint, CameraFrame, CameraFrames, CameraPane, PaneCards, SharedCard } from "@maxitor/panel/protocol";

export const WorkspaceCamera = createContext<{
  motion: (side: CameraPane, point: AnchorPoint | null) => void;
  pointerEpoch?: number;
  observe: (side: CameraPane, frame: CameraFrame, personal: boolean) => void;
  observeCard: (side: CameraPane, card: SharedCard | null) => void;
  cards?: PaneCards;
  frames?: CameraFrames;
} | null>(null);
