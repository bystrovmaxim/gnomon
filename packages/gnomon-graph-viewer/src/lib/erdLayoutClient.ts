// src/lib/erdLayoutClient.ts
/**
 * The page's side of the ERD's layout worker (#85): one worker per workspace, requests numbered and answered in order.
 * Where a worker cannot be started, or cannot be handed the data, the picture is made on the page, as before.
 */
import { layOutErd, type ErdLayoutRequest, type ErdLayoutResult } from "./erdLayout.ts";
import { loadGraphvizWasmFor } from "./prefetch/erdGraphviz.ts";

type Waiting = { resolve: (result: ErdLayoutResult) => void; reject: (error: Error) => void };

export function createLayoutClient() {
  let worker: Worker | null | undefined;
  let nextId = 0;
  const waiting = new Map<number, Waiting>();

  function release(error: Error = new DOMException("Closed", "AbortError")) {
    worker?.terminate();
    worker = undefined;
    for (const request of waiting.values()) request.reject(error);
    waiting.clear();
  }

  function layoutWorker(): Worker | null {
    if (worker !== undefined) return worker;
    try {
      worker = new Worker(new URL("../erd/erdLayout.worker.ts", import.meta.url), { type: "module" });
      const active = worker;
      worker.onerror = worker.onmessageerror = () => {
        if (worker === active) release(new Error("Layout worker failed"));
      };
      worker.onmessage = (event: MessageEvent<{ id: number; result?: ErdLayoutResult; error?: string }>) => {
        const { id, result } = event.data;
        const one = waiting.get(id);
        waiting.delete(id);
        if (!one) return;
        if (result) one.resolve(result);
        else one.reject(new Error("Layout worker failed"));
      };
    } catch {
      worker = null;
    }
    return worker;
  }

  /** The picture of ``request``, made in the layout worker. */
  function layout(request: ErdLayoutRequest): Promise<ErdLayoutResult> {
    const off = layoutWorker();
    if (!off) return layOutErd(request, loadGraphvizWasmFor);
    const id = (nextId += 1);
    return new Promise<ErdLayoutResult>((resolve, reject) => {
      waiting.set(id, { resolve, reject });
      try {
        off.postMessage({ id, request });
      } catch {
        waiting.delete(id);
        layOutErd(request, loadGraphvizWasmFor).then(resolve, reject);
      }
    });
  }

  let owners = 0;
  function acquire() {
    owners += 1;
    return () => { if (--owners === 0) queueMicrotask(() => { if (owners === 0) release(); }); };
  }

  return { layout, release, acquire };
}
