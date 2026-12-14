"use client";

import { createContext } from "react";
import type { CameraFrame, CameraFrames, CameraPane } from "@maxitor/panel/protocol";

export const WorkspaceCamera = createContext<{
  observe: (side: CameraPane, frame: CameraFrame, personal: boolean) => void;
  frames?: CameraFrames;
} | null>(null);
