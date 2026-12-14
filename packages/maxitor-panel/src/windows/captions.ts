// Older panels have no way to distinguish a fixed caption from a saved draft.
// Accept only exact UI literals from this page's public, immutable JS already in
// the browser cache. Never fetch a missing resource, execute code or inspect
// inline scripts, response data or source maps. A cache miss leaves a blank box.
const catalogs = new WeakMap<Document, {labels: Set<string>; seen: Set<string>}>();

export function publicCaptions(doc: Document, changed: () => void): Set<string> {
  const catalog = catalogs.get(doc) ?? {labels: new Set<string>(), seen: new Set<string>()};
  catalogs.set(doc, catalog);
  const {labels, seen} = catalog;
  const win = doc.defaultView;
  if (!win) return labels;
  for (const {src} of Array.from(doc.scripts)) {
    if (!src || seen.has(src) || seen.size >= 32) continue;
    const url = new URL(src, doc.baseURI);
    if (url.origin !== win.location.origin || url.search || url.hash ||
        !/^\/(?:p\/[\w-]+\/)?_next\/static\/chunks\/[\w.-]+\.js$/.test(url.pathname)) continue;
    seen.add(src);
    void win.fetch(url, {mode:"same-origin", cache:"only-if-cached", redirect:"error"}).then(async response => {
      const policy = response.headers.get("cache-control") ?? "";
      if (!response.ok || !/\bpublic\b/i.test(policy) || !/\bimmutable\b/i.test(policy) ||
          !response.headers.get("content-type")?.includes("javascript")) return;
      const reader = response.body?.getReader();
      if (!reader) return;
      let source = "";
      const decoder = new TextDecoder();
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) break;
        source += decoder.decode(chunk.value, {stream:true});
        if (source.length > 512 * 1024) return reader.cancel();
      }
      const size = labels.size;
      for (const match of source.matchAll(/\bchildren:"([^"\\\r\n]{1,512})"/g)) {
        if (labels.size >= 2048) break;
        labels.add(match[1]);
      }
      if (size !== labels.size) changed();
    }).catch(() => { /* An evicted asset grants no display text. */ });
  }
  return labels;
}
