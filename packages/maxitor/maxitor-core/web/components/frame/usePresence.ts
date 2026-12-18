"use client";

import { useRouter } from "next/navigation";
import { preserveDrafts, setTabContext } from "@maxitor/panel/collaboration";
import type { AnchorPoint, CameraFrame, CameraPane, PanelFocus, SharedCard } from "@maxitor/panel/protocol";
import { useCallback, useLayoutEffect, useRef, useState } from "react";
import type { FormPreview, Surface } from "@maxitor/panel/windows";
import type { FollowNotice } from "@/lib/notifications";
import { TabPresence, type Presence, type ShellView } from "@/lib/presence";

const empty: Presence = { people: [], unavailable: false };

export function usePresence(code: string, account: string, page: string, query: string, notify: (event: FollowNotice) => void, recheck?: (page: string) => void | Promise<void>) {
  const router = useRouter();
  const session = useRef<TabPresence | null>(null);
  const [state, setState] = useState<Presence>(empty);

  useLayoutEffect(() => {
    setState(empty);
    const tab = new TabPresence(code, setState, {
      notify, recheck,
      pointers: batch => window.dispatchEvent(new CustomEvent("maxitor:peer-pointers", {detail:batch})),
      preserveDrafts,
      canRecover: page => {
        const panels = Array.from(document.querySelectorAll<HTMLIFrameElement>("iframe.mx-panel-frame"));
        return panels.length ? panels.every(frame => frame.dataset.draftRecovery === "true") : page === "/";
      },
      context: (binding,revision,readOnly) => setTabContext({binding,revision,readOnly}),
      go: (path, search) => {
        if (!path.startsWith("/") || path.startsWith("//")) return;
        router.replace(`/w/${encodeURIComponent(code)}${path === "/" ? "" : path}${search ? "?" + search : ""}`, {scroll:false});
      },
      lost: () => router.refresh(),
    }, account);
    session.current = tab;
    if (document.hasFocus() && !document.hidden) tab.activity();
    void tab.connect();
    // Explicit focus and visible user input choose the active tab. Polling and page changes only report its page.
    const focus = () => { if (!document.hidden) tab.activity(); };
    const blur = () => tab.blur();
    const visibility = () => { if (document.hidden) blur(); else if (document.hasFocus()) focus(); };
    let lastInput = -Infinity;
    const input = (event: Event) => {
      if (event.isTrusted && !document.hidden && performance.now() - lastInput >= 300) {
        lastInput = performance.now();
        focus();
      }
    };
    // Capturing on the outer window does not see a click or a key inside a panel document.
    const panelInputs = new AbortController();
    const watchPanel = (frame: HTMLIFrameElement) => {
      const panel = frame.contentDocument;
      if (!panel) return;
      const options = {capture: true, signal: panelInputs.signal};
      panel.addEventListener("pointerdown", input, options);
      panel.addEventListener("keydown", input, options);
    };
    const loaded = (event: Event) => {
      if (event.target instanceof HTMLIFrameElement && event.target.matches(".mx-panel-frame")) watchPanel(event.target);
    };
    document.querySelectorAll<HTMLIFrameElement>("iframe.mx-panel-frame").forEach(watchPanel);
    document.addEventListener("load", loaded, true);
    window.addEventListener("focus", focus);
    window.addEventListener("blur", blur);
    window.addEventListener("pointerdown", input, true);
    window.addEventListener("keydown", input, true);
    document.addEventListener("visibilitychange", visibility);
    const hide = (event: PageTransitionEvent) => {
      if (!event.persisted) tab.prepareReload();
    };
    window.addEventListener("pagehide", hide);
    const panelReady = () => tab.read();
    window.addEventListener("maxitor:panel-ready", panelReady);
    const timer = window.setInterval(() => tab.read(), 15000);
    return () => {
      clearInterval(timer);
      window.removeEventListener("pagehide", hide);
      document.removeEventListener("load", loaded, true);
      panelInputs.abort();
      window.removeEventListener("maxitor:panel-ready", panelReady);
      window.removeEventListener("focus", focus);
      window.removeEventListener("blur", blur);
      window.removeEventListener("pointerdown", input, true);
      window.removeEventListener("keydown", input, true);
      document.removeEventListener("visibilitychange", visibility);
      tab.stop();
      setTabContext({binding:"",revision:0,readOnly:false});
      session.current = null;
    };
  }, [code, account, router, notify, recheck]);
  useLayoutEffect(() => session.current?.navigate(page,query), [page, query, code, account]);
  const observe = useCallback((side: CameraPane, frame: CameraFrame, personal: boolean) => {
    session.current?.observeCamera(side, frame, personal);
  }, []);
  const observePreview = useCallback((surface: Surface, value: FormPreview | null) => session.current?.observePreview(surface, value), []);
  const observeShell = useCallback((update: ShellView) => session.current?.observeShell(update), []);
  const observeCard = useCallback((side: CameraPane, card: SharedCard | null) => session.current?.observeCard(side, card), []);
  const observeFocus = useCallback((side: CameraPane, focus: PanelFocus | null) => session.current?.observeFocus(side, focus), []);
  const motion = useCallback((side: CameraPane, point: AnchorPoint | null, click?: boolean) => session.current?.motion(side, point, click), []);
  const panelSource = useCallback(() => session.current?.panelSource() ?? null, []);
  return {...state, panelSource, observeFocus, observePreview, observeShell, motion, takeLead: () => session.current?.takeLead(), observe, observeCard, returnToCamera: () => session.current?.returnToCamera(), command: (target: string | null) => session.current?.command(target)};
}
