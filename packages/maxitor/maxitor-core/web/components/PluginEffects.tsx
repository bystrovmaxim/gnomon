import type { PluginEffect } from "@/app/plugins";
import { effectStatus, pageText } from "@/lib/pluginRequirements";

/** The server compares all affected pages, even when the list is filtered. */
export function PluginEffects({ effects, queued = false, titles }: {
  effects?: PluginEffect[]; queued?: boolean; titles?: ReadonlyMap<string, string>;
}) {
  if (!effects?.length) return null;
  return <section className="plugin-effects">
    <h4>Optional connections</h4>
    {effects.map(({ before, after }) => {
      const provider = titles?.get(after.provider) ?? after.provider_title;
      const pages = new Map([...before.pages, ...after.pages].map(page => [page.id, page.title]));
      return <table key={JSON.stringify([after.consumer, after.provider])}>
        <caption>{after.consumer_title} uses {provider}</caption>
        <thead><tr><th scope="col">Effect</th><th scope="col">Current</th>
          <th scope="col">{queued ? "After activation" : "After confirmation"}</th></tr></thead>
        <tbody><tr><th scope="row">Connection</th><td>{effectStatus(before, provider)}</td>
          <td>{effectStatus(after, provider)}</td></tr>
        {[...pages].map(([id, title]) => <tr key={id}><th scope="row">{title}</th>
          <td>{pageText(before.pages.find(p => p.id === id)?.reason ?? "hidden")}</td>
          <td>{pageText(after.pages.find(p => p.id === id)?.reason ?? "hidden")}</td></tr>)}</tbody>
      </table>;
    })}
  </section>;
}
