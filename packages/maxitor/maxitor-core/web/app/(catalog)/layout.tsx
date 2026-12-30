import type { Metadata } from "next";
import type { ReactNode } from "react";
import "@maxitor/tokens/tokens.css";
import "../globals.css";
import "@/components/frame/frame.css";
import "@/components/design-system/catalog.css";

export const metadata: Metadata = { title: "Design system · Maxitor" };

export default function CatalogLayout({children}: {children: ReactNode}) {
  return <html lang="en" suppressHydrationWarning><body>{children}</body></html>;
}
