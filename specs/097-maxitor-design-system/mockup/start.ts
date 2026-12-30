// Install throwaway preferences before importing any of the real controls.
for (const name of ["sessionStorage", "localStorage"]) {
  const values = new Map<string, string>();
  Object.defineProperty(window, name, { value: {
    get length() { return values.size; },
    key: (index: number) => Array.from(values.keys())[index] ?? null,
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => values.set(key, String(value)),
    removeItem: (key: string) => values.delete(key),
    clear: () => values.clear(),
  } });
}
void import("./review");
