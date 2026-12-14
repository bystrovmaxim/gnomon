"use client";

import { createContext } from "react";
import type { CameraFrame, CameraFrames, CameraPane, PaneCards, SharedCard } from "@maxitor/panel/protocol";

export const WorkspaceCamera = createContext<{
  observe: (side: CameraPane, frame: CameraFrame, personal: boolean) => void;
  observeCard: (side: CameraPane, card: SharedCard | null) => void;
  cards?: PaneCards;
  frames?: CameraFrames;
} | null>(null);
