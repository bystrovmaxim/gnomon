import { PanelDocument } from "@maxitor/panel";
import type { ReactNode } from "react";

export default function SampleLayout({children}: {children: ReactNode}) {
  return <PanelDocument build="sample" prefixSegments={2} draftRecovery={false} persistCardPreference={false}>
    {children}
  </PanelDocument>;
}
