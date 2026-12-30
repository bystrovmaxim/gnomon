// A Next-compatible address in memory, scoped to one preview iframe.
import { useSyncExternalStore } from "react";

let location = new URL("https://example.invalid/sample/example");
const changes = new EventTarget();
function subscribe(fn: () => void) {
  changes.addEventListener("replace", fn);
  return () => changes.removeEventListener("replace", fn);
}
const router = {
  replace(path: string) {
    const next = new URL(path, location);
    if (next.origin !== location.origin || next.href === location.href) return;
    location = next;
    changes.dispatchEvent(new Event("replace"));
  },
};
export const useRouter = () => router;
export const usePathname = () => useSyncExternalStore(subscribe, () => location.pathname);
export const useSearchParams = () => useSyncExternalStore(subscribe, () => location.searchParams);
export function initExample(entry: string, state: string) {
  if (state === "compare" && entry.startsWith("diagram.")) {
    location.searchParams.set("_against", "2026-12-15T12:33:38.000000Z");
  } else if (state === "compare" || ["panel.stepper", "panel.diff", "panel.marks", "panel.status"].includes(entry)) {
    location.searchParams.set("at", "2026-05-01T10:00:00Z");
    location.searchParams.set("_against", "2026-04-01T10:00:00Z");
  }
}
