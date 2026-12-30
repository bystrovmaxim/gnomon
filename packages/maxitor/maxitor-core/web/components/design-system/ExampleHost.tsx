"use client";

import type { CoreMessage, PageMessage } from "@maxitor/panel/protocol";
import { useCallback, useMemo, useRef, useState } from "react";
import { ScaleContext, useScale, type ScaleBridge } from "@/components/scale/bridge";
import { PageFrame } from "@/components/frame/PageFrame";
import { ComparedFrames } from "@/components/frame/SidePanels";
import { SAMPLE_BASE, SAMPLE_OWNER, sampleAddress, sampleContext, sampleNavigation } from "./sample";
import type { ExampleProps } from "./scenarios";

const canOpen = (owner: string) => owner === SAMPLE_OWNER;
const noTitle = () => undefined;

/** Remount per fixture. A filter only changes this region and never the catalog address. */
export function ExampleHost({ entry, state, onNow }: ExampleProps & {onNow?: () => void}) {
  const [address, setAddress] = useState(() => sampleAddress(entry, state));
  const bridge = useScale();
  const post = useRef<((message: CoreMessage) => void) | null>(null);
  const connect = useCallback((tell: (message: CoreMessage) => void) => {
    post.current = tell;
    return () => { post.current = null; };
  }, []);
  const standalone = useMemo<ScaleBridge>(() => ({
    ...bridge,
    pressed: key => {
      if (key === "ArrowUp" || key === "ArrowDown") post.current?.({type: "panel.step", delta: key === "ArrowUp" ? -1 : 1});
    },
  }), [bridge]);
  if (!address) return null;
  function navigate(message: PageMessage) {
    const next = address && sampleNavigation(address, message);
    if (!next) return false;
    if (message.type === "panel.now") onNow?.();
    setAddress(next);
    return true;
  }
  const props = {
    code: SAMPLE_OWNER, owner: SAMPLE_OWNER, base: SAMPLE_BASE, address, canOpen,
    onTitle: noTitle, onLocalNavigation: navigate,
  };
  return onNow
    ? <ComparedFrames {...props} title="Sample page" />
    : <ScaleContext.Provider value={standalone}>
        <PageFrame {...props} title="Live example" context={sampleContext(address)} connect={connect}/>
      </ScaleContext.Provider>;
}
