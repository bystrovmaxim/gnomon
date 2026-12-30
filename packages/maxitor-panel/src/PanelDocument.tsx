// @maxitor/panel — the document of a page in Maxitor's right panel: no header, menu or background of its own, the
// tokens and the panel's styles, and the page's side of the panel protocol.
import { Suspense, type ReactNode } from "react";

import "@maxitor/tokens/tokens.css";
import "./panel.css";
import "./compare/marks.css";
import "./compare/compare.css";
import { PanelProvider } from "./PanelProvider";

export function PanelDocument({
  children,
  build = "",
  prefixSegments = 1,
  lang = "en",
  draftRecovery = false,
  persistCardPreference = true,
}: {
  children: ReactNode;
  /** The plugin's version, sent with panel.ready. */
  build?: string;
  /** How many segments of the page's route stand before its panel path: one, the organization, for a plugin. */
  prefixSegments?: number;
  lang?: string;
  /** Every writable editor on this page registers a private hand-over draft. */
  draftRecovery?: boolean;
  /** Keep the personal card switch in this document alone when false. */
  persistCardPreference?: boolean;
}) {
  // Embedded documents can receive the same browser extension attributes as the outer frame.
  return (
    <html lang={lang} suppressHydrationWarning>
      <body className="mx-panel-document">
        <Suspense>
          <PanelProvider draftRecovery={draftRecovery} persistCardPreference={persistCardPreference} build={build} prefixSegments={prefixSegments}>
            {children}
          </PanelProvider>
        </Suspense>
      </body>
    </html>
  );
}
