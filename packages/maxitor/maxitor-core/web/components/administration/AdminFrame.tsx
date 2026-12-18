"use client";
import { useEffect } from "react";
import { usePathname, useSearchParams, useRouter } from "next/navigation";
import { ComparedFrames } from "@/components/frame/SidePanels";
import { readAddress } from "@/lib/address";

export function AdminFrame({ code }: { code: string }) {
  const address = readAddress(usePathname(), useSearchParams());
  const router = useRouter();
  const path = address?.path;
  useEffect(() => {
    if (path !== "/core/settings/plugins") return;
    const prefix = `/admin-panel/${encodeURIComponent(code)}/`;
    function changed(event: MessageEvent) {
      if (event.origin !== location.origin || event.data?.type !== "core.plugins.changed" || event.data.code !== code) return;
      for (const frame of document.querySelectorAll<HTMLIFrameElement>("iframe.mx-panel-frame")) {
        if (frame.contentWindow === event.source && new URL(frame.src).pathname.startsWith(prefix)) {
          router.refresh();
          return;
        }
      }
    }
    window.addEventListener("message", changed);
    return () => window.removeEventListener("message", changed);
  }, [path, code, router]);
  if (!address) return null;
  return <ComparedFrames code={code} address={address} owner="core" base={`/admin-panel/${encodeURIComponent(code)}`} title="Administration" canOpen={owner => owner === "core"} historyAllowed={{ actions: ["administration_history"], compare: ["diff", "side_by_side"] }} onTitle={() => undefined} />;
}
