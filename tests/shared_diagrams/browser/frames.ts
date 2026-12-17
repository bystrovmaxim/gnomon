/** Preserve timestamps in each page's Performance timeline. Polls never supply sample times. */
import type { Page } from "playwright";

type Run = {
  origin: number;
  first?: number;
  input?: number;
  frames: number[];
  motion: number[];
  changes: number[];
  settled?: number;
  longTasks: number[][];
  stop?: boolean;
};
declare global {
  interface Window { sample: Run }
}

export function observeOpening(page: Page) {
  return page.addInitScript(() => {
    performance.setResourceTimingBufferSize(20000);
    const run: Run = window.sample = { origin: performance.timeOrigin, longTasks: [], frames: [], motion: [], changes: [] };
    new PerformanceObserver(list => {
      for (const task of list.getEntries()) run.longTasks.push([task.startTime, task.duration]);
    }).observe({ type: "longtask", buffered: true });
    function frame() {
      const pane = document.querySelector<HTMLElement>('[data-layout-hash]:not([data-layout-hash=""])');
      const picture = pane?.querySelector('canvas.sigma-stage, g.graph g[id^="a_hd"]');
      if (picture && picture.getBoundingClientRect().width > 0 && pane!.clientWidth) {
        run.first = performance.now();
        return;
      }
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  });
}

export async function opened(page: Page, address: string) {
  await page.goto(address, { timeout: 300000, waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => window.sample.first !== undefined, undefined, { timeout: 300000 });
  await page.waitForTimeout(1500);
  return page.evaluate(() => {
    const reads = (performance.getEntriesByType("resource") as PerformanceResourceTiming[])
      .filter(r => r.name.includes("/api/v1/")).map(r => ({
        path: new URL(r.name).pathname, start: r.startTime, end: r.responseEnd, bytes: r.encodedBodySize,
      }));
    return {
      origin: window.sample.origin, first: window.sample.first!, pauses: window.sample.longTasks.splice(0),
      tables: document.querySelectorAll('g.graph g[id^="a_hd"]').length,
      frames: document.querySelectorAll("g.graph g.cluster").length, reads,
    };
  });
}

export const intervals = (frames: number[]) => frames.slice(1).map((t, i) => t - frames[i]);
export type Action = "zoom" | "pan" | "paint" | "fold" | "unfold" | "filter";

/** The camera changes the SVG transform or the map's painted grid. A static frame never counts as movement. */
async function arm(observer: Page, action: Action) {
  await observer.evaluate(kind => {
    const run: Run = window.sample = {
      origin: performance.timeOrigin, longTasks: window.sample?.longTasks ?? [], frames: [], motion: [], changes: [],
    };
    const pane = document.querySelector<HTMLElement>("[data-layout-hash]")!;
    const hash = pane.dataset.layoutHash;
    const motion = kind === "zoom" || kind === "pan";
    const camera = () => pane.style.backgroundPosition ||
      pane.querySelector<HTMLElement>('[style*="transform: matrix"]')?.style.transform;
    let last = camera();
    let changed = false;
    const watch = new MutationObserver(records => {
      // Only changes to the actual drawing count. Ignore hash changes, control state and pointer overlays.
      for (const record of records) {
        if (record.type === "childList") {
          if ([...record.addedNodes].some(n => n instanceof Element && n.matches("svg"))) changed = true;
        } else {
          const target = record.target as SVGElement;
          const attribute = record.attributeName!;
          if (target.getAttribute(attribute) === record.oldValue) continue;
          if (kind === "paint" ? ["stroke", "fill", "href"].includes(attribute)
            : target.matches("g.node, g.edge, g.cluster") && target.style.display === "none") changed = true;
        }
        if (changed) break;
      }
    });
    if (!motion) watch.observe(pane.querySelector(".erd-svg-panner")!, {
      subtree: true, childList: true, attributes: true, attributeOldValue: true,
      attributeFilter: kind === "paint" ? ["stroke", "fill", "href"] : ["style"],
    });
    function frame() {
      if (run.stop) { watch.disconnect(); return; }
      const now = performance.now();
      run.frames.push(now);
      if (motion) {
        const value = camera();
        if (value && value !== last) {
          run.motion.push(now);
          last = value;
        }
      } else {
        const placed = pane.dataset.layoutHash;
        if (changed && !run.changes.length) {
          run.changes.push(now);
          watch.disconnect();
        }
        if (run.changes.length && placed && placed !== hash) {
          run.settled = now;
          return;
        }
      }
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }, action);
}

export async function observe(leader: Page, observer: Page, action: Action, perform: () => Promise<void>) {
  const motion = action === "zoom" || action === "pan";
  await arm(observer, action);
  await leader.evaluate(type => {
    window.sample ??= { origin: performance.timeOrigin, longTasks: [], frames: [], motion: [], changes: [] };
    delete window.sample.input;
    document.addEventListener(type, () => { window.sample.input = performance.now(); }, { once: true, capture: true });
  }, motion ? "wheel" : "click");
  await perform();
  const start = await leader.evaluate(() => ({ origin: performance.timeOrigin, input: window.sample.input! }));
  if (!Number.isFinite(start.input)) throw new Error(action + " had no leader input");
  if (motion) await observer.waitForTimeout(800);
  else await observer.waitForFunction(
    settle => settle ? window.sample.settled !== undefined : window.sample.changes.length > 0,
    observer === leader, { timeout: 60000 },
  ).catch(async () => {
    const state = await observer.evaluate(() => ({
      frames: window.sample.frames.length, changes: window.sample.changes.length, settled: window.sample.settled,
    }));
    throw new Error(action + " incomplete " + JSON.stringify(state));
  });
  const raw = await observer.evaluate(() => {
    window.sample.stop = true;
    const { frames, changes, motion, settled, origin } = window.sample;
    return { frames, changes, motion, settled, origin };
  });
  // Translate the input into the observer's timeline before subtracting. Do not round epoch timestamps.
  const input = start.input + (start.origin - raw.origin);
  const visible = (motion ? raw.motion : raw.changes).filter(t => t >= input);
  if (visible.length < (motion ? 2 : 1)) throw new Error(action + " missing visible frames");
  const frames = leader === observer ? raw.frames.filter(t => t >= input && t <= visible.at(-1)!) : visible;
  return { start, raw, delay: visible[0] - input, settle: observer !== leader || raw.settled === undefined ? undefined : raw.settled - input,
    worst: motion ? Math.max(...intervals(frames)) : undefined };
}
