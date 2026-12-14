// Next navigation inside the static fixture uses the same path and query as the panel.
import { useMemo, useSyncExternalStore } from "react";
const listeners = new Set();
let address = new URL(parent.demoAdministration.address(), "https://demo.invalid");
const subscribe = fn => { listeners.add(fn); return () => listeners.delete(fn); };
function useAddress() { return useSyncExternalStore(subscribe, () => address); }
export function usePathname() { return useAddress().pathname; }
export function useSearchParams() { const current = useAddress(); return useMemo(() => current.searchParams, [current]); }
export const router = {
  replace(to) {
    address = new URL(to, address);
    parent.demoAdministration.rememberQuery(address.search);
    listeners.forEach(fn => fn());
  },
  refresh() { listeners.forEach(fn => fn()); },
};
export const useRouter = () => router;
