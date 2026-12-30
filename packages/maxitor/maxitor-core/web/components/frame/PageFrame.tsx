// packages/maxitor/maxitor-core/web/components/frame/PageFrame.tsx
// A page in the right panel's transparent frame, and the core's side of the panel protocol (spec 077, FR-019 –
// FR-026). The window's address is the only state: a change the page asks for becomes one history entry there and
// is not sent back; a change the page did not ask for reaches it as panel.location. The frame's own address changes
// only when another owner's page opens.
"use client";

import { tabContext, watchTab } from "@maxitor/panel/collaboration";
import { changedReserved } from "@maxitor/panel/address";
import { cameraScope, checkHistory, coreMessage, NO_HISTORY, pageMessage, trusted, type CoreMessage, type HistoryAllowed, type MomentContext, type PageHistory, type PageMessage, type Query } from "@maxitor/panel/protocol";
import { useRouter } from "next/navigation";
import { useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { checkPanelOpen } from "@/app/actions";
import { currentFrame, matchesNotice, type PageAuthority } from "@/lib/optional-page";
import { colorOf } from "@/lib/colors";
import type { PointerBatch } from "@/lib/presence";
import { FormMirror, watchForm, watchGroupPointers, observePanelFocus, reflectPanelFocus } from "@maxitor/panel/windows";
import { PanelNotifications } from "./NotificationStack";
import { alignViewControls } from "./returnToolbar";
import { WorkspaceCamera, workspaceLink } from "./WorkspaceCamera";
import { useScale } from "@/components/scale/bridge";
import { installationQuery, linkInstallations, queryString, windowAddress, type PanelAddress } from "@/lib/address";

/** How long a page may take to say panel.ready before the panel says it does not answer. */
const READY_MS = 15000;

/** Wait for every mounted panel to install its editor listener before a Follow probe. */
export function waitForPanels(frames: HTMLIFrameElement[]) {
  // The ready handler sets this flag even for panels without draft recovery.
  const ready = () => frames.every(frame => frame.dataset.draftRecovery !== undefined);
  if (ready()) return Promise.resolve(true);
  return new Promise<boolean>(resolve => {
    const finish = (result: boolean) => {
      window.clearTimeout(timer);
      window.removeEventListener("maxitor:panel-ready", check);
      resolve(result);
    };
    const check = () => {
      if (frames.some(frame => !frame.isConnected)) finish(false);
      else if (ready()) finish(true);
    };
    const timer = window.setTimeout(() => finish(false), READY_MS);
    window.addEventListener("maxitor:panel-ready", check);
  });
}

type State = "waiting" | "ready" | "silent";

/** A page without the shell is marked on the local stand and in development; elsewhere it is only logged. */
const MARK_UNFRAMED = process.env.NEXT_PUBLIC_MAXITOR_MARK_UNFRAMED === "1" || process.env.NODE_ENV !== "production";

/**
 * What a page may not ask the window's address for (spec 078, FR-012): a change of the core's names, and a parameter
 * named like one of the open node's path parameters. Empty when the request may go on.
 */
export function refusedNames(next: Query, current: Query, pathNames: readonly string[]): string[] {
  const path = new Set(pathNames.map((name) => name.toLowerCase()));
  return [...changedReserved(next, current), ...Object.keys(next).filter((name) => path.has(name.toLowerCase()))];
}

/** The core's names of a page's context in its frame's address, so a reload keeps it. */
function contextQuery(query: Record<string, string>, context: MomentContext): Record<string, string> {
  return {
    ...query,
    ...(context.against ? { _against: context.against } : {}),
    ...(context.side ? { _side: context.side } : {}),
    ...(context.milestone ? { _milestone: context.milestone } : {}),
  };
}

/** The key of what a page shows: its path, parameters, moment and context. */
function keyOf(path: string, query: Record<string, string>, context: MomentContext): string {
  return `${path}${queryString(contextQuery(query, context), context.at)}`;
}

export function PageFrame({
  code,
  address,
  owner,
  base,
  title,
  canOpen,
  pathNames = [],
  authority,
  itemScope = {},
  historyAllowed = { actions: [], compare: [] },
  onTitle,
  context: given,
  onMessage,
  onLocalNavigation,
  connect,
}: {
  code: string;
  address: PanelAddress;
  /** The page's owner in the window's address: a plugin's name, or core for the core's test page. */
  owner: string;
  /** Where the page itself is served, before its path: /p/<name>/<organization>, or the core's test page. */
  base: string;
  title: string;
  /** Whether the page may open a page of this owner: the core and its plugin's direct dependencies. */
  canOpen: (owner: string) => boolean;
  /** Local samples have neither a workspace router nor tab authority. The caller validates their address space. */
  onLocalNavigation?: (message: PageMessage) => boolean;
  /** The open node's path parameters: a page may not put them in its query. */
  pathNames?: readonly string[];
  authority?: PageAuthority;
  itemScope?: Record<string, string>;
  /** The plugin version's actions and its passport's comparisons: what a page's history is checked against. */
  historyAllowed?: HistoryAllowed;
  onTitle: (title: string | null) => void;
  /** The page's moment and what it is compared with; the window's moment alone when absent. */
  context?: MomentContext;
  /** The page's messages of anchors and counts, for the panels around it. */
  onMessage?: (message: PageMessage) => void;
  /** Lets the panels around send the page the core's messages of anchors and steps. */
  connect?: (tell: (message: CoreMessage) => void) => () => void;
}) {
  const context = useMemo<MomentContext>(() => given ?? { at: address.at, against: null, side: null, milestone: null }, [address.at, given]);
  const workspace = useContext(WorkspaceCamera);
  const notify = useContext(PanelNotifications);
  const cameraSide = context.side ?? "one";
  const scope = cameraScope(address.path, address.query, context.at, context.side);
  const [mountedScope, setMountedScope] = useState("");
  const leaderCard = workspace?.cards?.[cameraSide];
  const peer = workspace?.frames?.[cameraSide];
  const router = useRouter();
  const frame = useRef<HTMLIFrameElement>(null);
  const [state, setState] = useState<State>("waiting");
  const [attempt, setAttempt] = useState(0);
  const [unframed, setUnframed] = useState(false);
  // A generic home link opens the current installation. The mounted frame keeps that exact choice.
  const frameQuery = useMemo(() => authority ? installationQuery(address.query, {
    ...authority.installations(owner, address.path), ...linkInstallations(address.query),
  }) : address.query, [address, authority?.installations, owner]);
  // The address the frame was opened at: it changes only when the owner does, or on Try again.
  const panelAddress = `${base}${address.path === "/" ? "" : address.path}${queryString(contextQuery(frameQuery, context), context.at)}`;
  const [src] = useState(panelAddress);
  // What the page shows now: what it asked for, or what it was last told.
  const current = useMemo(() => keyOf(address.path, frameQuery, context), [address.path, frameQuery, context]);
  const committed = useRef(current);
  const shown = useRef({ path: address.path, key: current });
  const scale = useScale();
  // The watermark the page last read at: a page at now is told when it moves past it.
  const told = useRef<string | null>(null);
  // What the page holds but its filters leave out: a pointer at one of them is shown as hidden (spec 081, FR-013).
  const hiddenAnchors = useRef<ReadonlySet<string>>(new Set());
  const [hidden, setHidden] = useState(0);
  // A panel can show the next page and report its history before the shell commits the new address.
  // Publish it only for that path, after Frame has cleared the previous page's scale during commit.
  const [report, setReport] = useState<{ path: string; history: PageHistory } | null>(null);
  const { giveHistory } = scale;
  useEffect(() => {
    if (report?.path === address.path) giveHistory(report.history);
  }, [address.path, giveHistory, report]);
  // The frame enters the document only after the core's page is hydrated: a frame in the server's HTML starts loading
  // before the core listens, and a fast page's panel.ready would reach nobody.
  const [hydrated, setHydrated] = useState(false);
  useEffect(() => setHydrated(true), []);

  const tell = useCallback((message: CoreMessage) => {
    frame.current?.contentWindow?.postMessage(message, window.location.origin);
  }, []);

  useEffect(() => {
    if (state !== "ready" || onLocalNavigation) return;
    const send = () => frame.current?.contentWindow?.postMessage({type:"panel.tab",context:tabContext()}, window.location.origin);
    send();
    return watchTab(send);
  }, [state, onLocalNavigation]);

  const preview = workspace?.previews?.[cameraSide];
  const inputs = leaderCard?.kind === "dialog" && preview?.kind === "fields"
    ? preview.fields.filter(field => field.kind === "text" || field.kind === "textarea")
        .map(({label, value, focusScroll}) => ({label, value, focusScroll})) : undefined;
  useEffect(() => {
    if (state === "ready" && mountedScope === scope) {
      tell({type:"panel.leaderCard", scope, card:leaderCard ?? null, inputs});
    }
  }, [state, scope, leaderCard?.anchor, leaderCard?.kind, JSON.stringify(leaderCard?.fields), JSON.stringify(inputs), tell, mountedScope]);

  const nativeDialog = leaderCard?.kind === "dialog" && preview?.kind !== "fields" &&
    !preview?.layout?.boxes.some(box => box.kind === "native");
  const observePreview = workspace?.observePreview;
  const sharingPreview = workspace?.sharingPreview;
  const [panelDocument, setPanelDocument] = useState<Document | null>(null);
  const [canvasDocument, setCanvasDocument] = useState<Document | null>(null);
  const returnButton = workspace?.returnButton;
  useLayoutEffect(() => {
    if (!panelDocument || mountedScope !== scope) return;
    return alignViewControls(panelDocument, returnButton ?? null, cameraSide === "a");
  }, [panelDocument, returnButton, cameraSide, mountedScope, scope]);

  useEffect(() => {
    if (state !== "ready" || !panelDocument || !observePreview) return;
    return watchForm(panelDocument, cameraSide, !!sharingPreview, value => observePreview(cameraSide, value), panelAddress);
  }, [state, panelDocument, observePreview, cameraSide, panelAddress, sharingPreview]);

  const blockNavigation = workspace?.blockNavigation;
  useEffect(() => {
    if (!panelDocument || !blockNavigation) return;
    // A plain link inside a mounted panel does not bubble to the shell.
    const guard = (event: MouseEvent) => {
      if (!workspaceLink(event)) return;
      event.preventDefault();
      event.stopPropagation();
      blockNavigation();
    };
    panelDocument.addEventListener("click", guard, true);
    return () => panelDocument.removeEventListener("click", guard, true);
  }, [panelDocument, blockNavigation]);

  const observeFocus = workspace?.observeFocus;
  const focus = workspace?.panels?.[cameraSide];
  useEffect(() => {
    if (state !== "ready" || !panelDocument || mountedScope !== scope || !sharingPreview || !observeFocus) return;
    return observePanelFocus(panelDocument, value => observeFocus(cameraSide, value));
  }, [state, panelDocument, mountedScope, scope, cameraSide, sharingPreview, observeFocus]);

  useEffect(() => {
    if (state !== "ready" || !panelDocument || mountedScope !== scope || !focus) return;
    return reflectPanelFocus(panelDocument, focus);
  }, [state, panelDocument, mountedScope, scope, focus?.selection, focus?.legend]);

  const pointerEpoch = workspace?.pointerEpoch;
  const motion = workspace?.motion;
  useEffect(() => {
    if (state !== "ready" || !panelDocument || !motion || !pointerEpoch || mountedScope !== scope) return;
    // Use one observer in the actual mounted document, including older plugin builds.
    const pointers = watchGroupPointers(panelDocument, (point, click) => motion(cameraSide, point, click), colorOf);
    const update = (event: Event) => {
      const {reset, rows} = (event as CustomEvent<PointerBatch>).detail;
      if (reset) return pointers.dispose();
      const message = coreMessage({type:"panel.peers", scope, enabled:true, reset:false, rows:rows.filter(row => !row.click || row.point?.pane === cameraSide).map(row =>
        row.point?.pane === cameraSide ? row : {id:row.id, seq:row.seq, point:null})});
      if (message?.type === "panel.peers") pointers.receive(message.rows);
    };
    window.addEventListener("maxitor:peer-pointers", update);
    return () => {
      window.removeEventListener("maxitor:peer-pointers", update);
      pointers.dispose();
    };
  }, [pointerEpoch, scope, mountedScope, cameraSide, state, panelDocument, motion]);

  // On reload the shell can report a card before the canvas subscribes to camera messages.
  useEffect(() => {
    if (panelDocument && canvasDocument === panelDocument && scope === mountedScope && peer) {
      tell({type: "panel.applyCamera", scope, frame: peer});
    }
  }, [panelDocument, canvasDocument, scope, mountedScope, peer?.x, peer?.y, peer?.zoom, peer?.origin?.x, peer?.origin?.y, peer?.viewport?.width, peer?.viewport?.height, tell]);

  // The window's address or the page's context changed: tell the page, unless it is what the page itself asked for.
  useEffect(() => {
    // A render with the previous address while router.push is pending is not a Back navigation.
    if (state !== "ready" || current === committed.current) return;
    committed.current = current;
    if (current === shown.current.key) return;
    shown.current = { path: address.path, key: current };
    tell({ type: "panel.location", path: address.path, query: frameQuery, ...context });
  }, [address.path, frameQuery, context, current, state, tell]);

  // The panels around send the page the core's messages of anchors and steps once it is ready.
  useEffect(() => {
    if (state !== "ready" || !connect) return;
    return connect(tell);
  }, [connect, state, tell]);

  const navigation = useRef(0);
  useLayoutEffect(() => {
    return () => { navigation.current++; };
  }, [owner, current, attempt, workspace?.blockNavigation]);

  // The page's messages: only from this origin and this frame, and only of a known shape. The listener is set in the
  // same commit that puts the frame in the document — a layout effect, before any task can run — so a page that loads
  // fast says panel.ready to a listener already there, never to nobody while a busy screen still renders.
  useLayoutEffect(() => {
    const receive = (event: MessageEvent) => {
      if (!trusted(event, frame.current?.contentWindow)) return;

      const navigate = (target: string, path: string, push: () => void, optimistic = false) => {
        const request = ++navigation.current;
        if (owner === "core") return push();
        const mounted = frame.current;
        const source = authority?.source();
        const reject = (retry: boolean) => {
          // Legacy routers may already have shown the requested page inside the frame.
          if (optimistic) {
            shown.current = { path: address.path, key: current };
            setReport(null);
            tell({ type: "panel.location", path: address.path, query: frameQuery, ...context });
          }
          notify?.(owner, retry ? "Page temporarily unavailable. Try again" : "Page unavailable");
        };
        const expected = "/" + owner + (address.path === "/" ? "" : address.path);
        if (!mounted || !source || source.source !== expected) return reject(true);
        const destination = "/" + target + (path === "/" ? "" : path);
        const installations = { ...authority?.installations(target, path), ...linkInstallations(frameQuery) };
        void checkPanelOpen(code, destination, source, installations).catch(() => "retry" as const).then(result => {
          const live = authority?.source();
          if (request !== navigation.current || !mounted.isConnected || mounted !== frame.current ||
              !live || live.tab !== source.tab || live.tab_revision !== source.tab_revision || live.source !== expected ||
              !currentFrame(event.source, mounted.contentWindow, event.origin, window.location.origin, source.view, live.view)) return;
          if (result === "ready") push();
          else reject(result === "retry");
        });
      };
      if (event.data?.type === "panel.escape") {
        window.dispatchEvent(new Event("maxitor:panel-escape"));
        return;
      }
      const message = pageMessage(event.data);
      if (!message) return;
      if (onLocalNavigation && (message.type === "panel.navigate" || message.type === "panel.open" || message.type === "panel.now")) {
        const accepted = onLocalNavigation(message);
        // A panel changes its own route optimistically. Undo a refused change and never echo an accepted one.
        if (message.type === "panel.navigate") {
          if (accepted) shown.current = {path: message.path, key: keyOf(message.path, message.query, context)};
          else tell({type: "panel.location", path: address.path, query: frameQuery, ...context});
        }
        return;
      }
      if (message.type === "panel.pageUnavailable") {
        if (authority && matchesNotice(message, address.path, itemScope)) authority.recheck();
        return;
      }
      if (message.type === "panel.notify") {
        notify?.(owner, message.text);
        return;
      }
      if (workspace?.blockNavigation && (message.type === "panel.navigate" || message.type === "panel.open" || message.type === "panel.now")) {
        // Older panels also applied their requested address to their own router.
        if (message.type === "panel.navigate") tell({type:"panel.location", path:address.path, query:frameQuery, ...context});
        workspace.blockNavigation();
        return;
      }
      if (message.type === "panel.motion") {
        if (message.scope === scope) workspace?.motion(cameraSide, message.point);
        return;
      }
      if (message.type === "panel.camera" || message.type === "panel.card") {
        if (message.scope !== scope) return;
        // Installed canvases can suppress their camera echo after a filter
        // change. Their scoped card report also confirms the rendered pane.
        setMountedScope(scope);
        if (message.type === "panel.camera") {
          setCanvasDocument(frame.current?.contentDocument ?? null);
          workspace?.observe(cameraSide, message.frame, message.personal);
        } else workspace?.observeCard(cameraSide, message.card);
        return;
      }
      if (message.type === "panel.ready") {
        setPanelDocument(frame.current?.contentDocument ?? null);
        if (!onLocalNavigation) frame.current?.contentWindow?.postMessage({type:"panel.tab",context:tabContext()}, window.location.origin);
        if (frame.current) frame.current.dataset.draftRecovery = String(message.draftRecovery === true);
        window.dispatchEvent(new Event("maxitor:panel-ready"));
        setState("ready");
        setUnframed(!message.shell && !onLocalNavigation);
        if (!message.shell && !onLocalNavigation) console.warn(`Maxitor: the page ${address.path} of ${owner} has no Maxitor frame: it does not render the shell of @maxitor/panel`);
      }
      else if (message.type === "panel.title") onTitle(message.text);
      else if (message.type === "panel.history") {
        const { kept, refused } = checkHistory(message.history, historyAllowed);
        for (const reason of refused) {
          const text = `Maxitor: the page ${address.path} of ${owner}: its history ${reason}; the rest is kept`;
          if (process.env.NODE_ENV === "production") console.warn(text);
          else console.error(text);
        }
        setReport({ path: shown.current.path, history: kept });
      } else if (message.type === "panel.keys") scale.pressed(message.key);
      else if (message.type === "panel.pointer" || message.type === "panel.choose" || message.type === "panel.shown" || message.type === "panel.counts") onMessage?.(message);
      else if (message.type === "panel.now") {
        // Now, one moment: the moment and a comparison's names leave the address; the page's own parameters stay.
        const { mode: _mode, from: _from, ...rest } = address.query;
        router.push(windowAddress(code, owner, address.path, rest, null), { scroll: false });
      }
      else if (message.type === "panel.hidden") {
        hiddenAnchors.current = new Set(message.anchors);
        setHidden(message.anchors.length);
      }
      else if (message.type === "panel.navigate") {
        const refused = refusedNames(message.query, installationQuery(address.query, {}), pathNames);
        if (refused.length) {
          console.error(`Maxitor: the page of ${owner} may not write ${refused.map((name) => JSON.stringify(name)).join(", ")}; the address is unchanged`);
          return;
        }
        const optimistic = installationQuery(message.query, linkInstallations(frameQuery));
        shown.current = { path: message.path, key: keyOf(message.path, optimistic, context) };
        const href = windowAddress(code, owner, message.path, message.query, address.at, authority?.installations(owner, message.path));
        const commit = () => {
          if (message.mode === "push") router.push(href, { scroll: false });
          else router.replace(href, { scroll: false });
        };
        if (address.path === message.path) {
          navigation.current++;
          commit();
        } else navigate(owner, message.path, commit, true);
      } else if (message.type === "panel.open" && canOpen(message.owner) && changedReserved(message.query, {}).length === 0) {
        navigate(message.owner, message.path, () =>
          router.push(windowAddress(code, message.owner, message.path, message.query, address.at, authority?.installations(message.owner, message.path))));
      }
    };
    window.addEventListener("message", receive);
    return () => window.removeEventListener("message", receive);
  }, [authority, itemScope, frameQuery, current, notify, workspace, cameraSide, scope, address.at, address.path, address.query, canOpen, code, context, historyAllowed, onMessage, onLocalNavigation, onTitle, owner, pathNames, router, scale]);

  // A page that never says it is ready is shown as not answering.
  useEffect(() => {
    if (state !== "waiting") return;
    const timer = window.setTimeout(() => setState("silent"), READY_MS);
    return () => window.clearTimeout(timer);
  }, [state, attempt]);

  // "Now" moved: a page without a moment reads its data again; a page in the past is not told.
  const { watermark } = scale;
  useEffect(() => {
    if (state !== "ready" || context.at || !watermark) return;
    if (told.current !== null && watermark !== told.current) tell({ type: "panel.watermark", at: watermark });
    told.current = watermark;
  }, [context.at, state, tell, watermark]);

  return (
    <>
      {hydrated ? <iframe
        key={attempt}
        ref={frame}
        className={`mx-panel-frame${state === "ready" ? "" : " waiting"}`}
        title={title}
        src={src}
        data-hidden={hidden}
        data-history={JSON.stringify(report?.path === address.path ? report.history : NO_HISTORY)}
      /> : null}
      {state === "ready" && !nativeDialog && <FormMirror doc={panelDocument} preview={preview} />}
      {unframed && MARK_UNFRAMED ? (
        <div className="mx-unframed" role="alert">This page has no Maxitor frame</div>
      ) : null}
      {state === "silent" ? (
        <div className="mx-panel-note" role="alert">
          <b>This page does not answer</b>
          It did not open in time. The rest of Maxitor works.
          <br />
          <button type="button" onClick={() => { setState("waiting"); setAttempt((n) => n + 1); }}>Try again</button>
        </div>
      ) : null}
    </>
  );
}
