"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef, useState, type ComponentType } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { sampleAddress, sampleContext } from "./sample";
import type { ExampleProps, Renderer } from "./scenarios";

// Separate chunks keep workers, fixture data and the frame's CSS out of unrelated examples.
const renderers: Record<Renderer, ComponentType<ExampleProps>> = {
  foundation: dynamic(() => import("./FoundationExamples").then(module => module.FoundationExamples), {ssr: false}),
  frame: dynamic(() => import("./FrameExamples").then(module => module.FrameExamples), {ssr: false}),
  page: dynamic(() => import("./PageExamples").then(module => module.PageExamples), {ssr: false}),
  diagram: dynamic(() => import("./DiagramExamples").then(module => module.DiagramExamples), {ssr: false}),
};

export function Example({renderer, ...props}: ExampleProps & {renderer: Renderer}) {
  const router = useRouter();
  const search = useSearchParams();
  const initialized = useRef(false);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    // When opened independently a comparison has no enclosing PageFrame to supply its two dates.
    if (!initialized.current && window.parent === window && !search.has("_against")) {
      const address = sampleAddress(props.entry, props.state);
      const against = address && sampleContext(address).against;
      if (address && against) {
        const query = new URLSearchParams(search);
        for (const [key, value] of Object.entries(address.query)) query.set(key, value);
        if (address.at) query.set("at", address.at);
        query.set("_against", against);
        router.replace(location.pathname + "?" + query, {scroll: false});
        return;
      }
    }
    initialized.current = true;
    setReady(true);
  }, [router, search, props.entry, props.state]);
  if (!ready) return null;
  const Selected = renderers[renderer];
  return <Selected {...props}/>;
}
