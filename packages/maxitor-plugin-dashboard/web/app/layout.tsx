import type { ReactNode } from "react";
import { PanelDocument } from "@maxitor/panel";
import { version } from "../package.json";

export default function RootLayout({ children }: { children: ReactNode }) {
  return <PanelDocument build={version}>{children}</PanelDocument>;
}
