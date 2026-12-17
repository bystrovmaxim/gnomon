import type { ReactNode } from "react";
import { PanelDocument } from "@maxitor/panel";
import metadata from "../package.json";

export default function RootLayout({ children }: { children: ReactNode }) {
  return <PanelDocument build={metadata.version}>{children}</PanelDocument>;
}
