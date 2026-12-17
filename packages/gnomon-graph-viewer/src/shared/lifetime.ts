import type { Operation, ResultFor, Target } from "../contract";

/** A job belongs to a specific mount. An old cached Promise cannot commit to a replacement. */
export function lifetime() {
  const controller = new AbortController();
  const { signal } = controller;
  return {
    signal,
    async finish<T>(work: Promise<T>) {
      signal.throwIfAborted();
      const value = await work;
      signal.throwIfAborted();
      return value;
    },
    release: () => controller.abort(),
  };
}

/** Verify references before handing a drawing to a layout service. */
export function checkEndpoints<K extends Operation>(kind: K, value: ResultFor<K>) {
  const invalid = () => { throw Object.assign(new Error("Invalid diagram data"), { category: "invalid" }); };
  if (value == null && kind !== "card") invalid();
  if (kind === "lifecycle") {
    const data = value as ResultFor<"lifecycle">;
    const keys = new Set(data.states.map(state => state.key));
    if (keys.size !== data.states.length || data.transitions.some(t => !keys.has(t.source) || !keys.has(t.target))) invalid();
  } else if (kind === "useCases") {
    const data = value as ResultFor<"useCases">;
    const ids = new Set([...data.actions, ...data.roles].map(element => element.id));
    if (data.edges.some(edge => !ids.has(edge.source_id) || !ids.has(edge.target_id))) invalid();
  } else if (kind === "overview") {
    const data = value as ResultFor<"overview">;
    if (data.areas.some(area => ![area.x, area.y, area.radius].every(Number.isFinite) || area.radius < 0)) invalid();
  }
}

/** Compare semantic hits. Capture can change the event target during a drag. */
export function selectionGesture(hit: (x: number, y: number) => Target | null) {
  type Sample = { pointerId: number; clientX: number; clientY: number };
  let pressed: { id: number; x: number; y: number; target: Target | null } | null = null;
  const cancel = () => { pressed = null; };
  const move = (event: Sample) => {
    if (pressed && (event.pointerId !== pressed.id ||
      Math.hypot(event.clientX - pressed.x, event.clientY - pressed.y) >= 4)) cancel();
  };
  return {
    cancel, move,
    press({ pointerId: id, clientX: x, clientY: y }: Sample) {
      pressed = pressed ? null : { id, x, y, target: hit(x, y) };
    },
    lift(event: Sample) {
      move(event);
      const start = pressed;
      cancel();
      if (!start) return;
      const target = hit(event.clientX, event.clientY);
      return JSON.stringify(start.target) === JSON.stringify(target) ? target : undefined;
    },
  };
}
