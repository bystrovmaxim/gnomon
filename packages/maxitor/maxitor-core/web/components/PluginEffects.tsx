import type { EventEffect, EventSubscription, PluginEffect, PluginPreview, ReferenceUse, RemovalPreview } from "@/app/plugins";
import { Icon } from "@/components/marks";
import { effectCount, permission, permissionChange, ruleStatus, sourceName } from "@/lib/eventAccess";
import { effectStatus, pageText } from "@/lib/pluginRequirements";

/** Both sides of the reviewed selection come from the same guarded snapshot. */
export function ReferenceEffects({ plan, titles }: { plan: PluginPreview; titles: ReadonlyMap<string, string> }) {
  const uses = new Map<string, { current?: ReferenceUse; proposed?: ReferenceUse }>();
  for (const [side, rows] of [["current", plan.current_reference_uses], ["proposed", plan.reference_uses]] as const) {
    for (const use of rows) {
      const key = JSON.stringify([use.consumer, use.owner, use.source, use.relation, use.target]);
      uses.set(key, { ...uses.get(key), [side]: use });
    }
  }
  if (!uses.size) return null;
  const risk = plan.refusal === "reference_contract_lost" || plan.refusal === "reference_incompatible";
  return <section className="plugin-effects">
    <h4>Protected links</h4>
    {[...uses].map(([key, { current, proposed }]) => {
      const use = proposed ?? current!;
      const unsupported = risk || !proposed || proposed.reason === "incompatible";
      const unavailable = plan.refusal === "reference_unavailable" || plan.refusal === "reference_unverified";
      return <table key={key}>
        <caption>{sourceName(use.consumer, titles)} · {use.relation.replaceAll("_", " ")} → {sourceName(use.owner, titles)} · {use.target.replaceAll("_", " ")}</caption>
        <thead><tr><th scope="col">Effect</th><th scope="col">Current</th><th scope="col">Proposed</th></tr></thead>
        <tbody>
          <tr><th scope="row">New links</th><td>{current?.reason === "connected" ? "Available" : "Unavailable"}</td>
            <td>{unsupported ? "Unsupported" : !unavailable && proposed?.reason === "connected" ? "Available" : "Unavailable"}</td></tr>
          <tr><th scope="row">Existing links</th><td>Protected</td><td>{risk ? "At risk" : "Protected"}</td></tr>
        </tbody>
      </table>;
    })}
  </section>;
}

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

function ruleLabel(rule: EventSubscription | undefined, kind: string) {
  if (!rule) return kind === "required" ? "Required" : "None";
  if (rule.status === "active") return "Active";
  if (rule.status === "incompatible") return "Incompatible";
  return "Inactive";
}

/** Ordinals belong to a release. Compare the declarations themselves across releases. */
function declarations(effect: EventEffect) {
  const groups = new Map<string, { rule: EventSubscription; before?: EventSubscription; after?: EventSubscription }>();
  for (const side of ["before", "after"] as const) {
    for (const rule of effect[side]) {
      const declaration = JSON.stringify([rule.events, rule.channels, rule.levels, rule.receiver]);
      const key = groups.get(declaration)?.[side] ? declaration + rule.ordinal : declaration;
      groups.set(key, { ...groups.get(key), rule, [side]: rule });
    }
  }
  return groups;
}

export function EventEffects({ effects, queued, titles }: {
  effects: EventEffect[]; queued: boolean; titles: ReadonlyMap<string, string>;
}) {
  if (!effects.length) return null;
  return <section className="plugin-effects plugin-access">
    <h4>Event access</h4>
    {effects.map(effect => {
      const writer = sourceName(effect.writer, titles);
      const subscriber = sourceName(effect.subscriber, titles);
      const changed = effect.before_kind !== effect.after_kind;
      const rows = declarations(effect);
      const reasons = new Set(effect.after.filter(rule => rule.status !== "active").map(ruleStatus));
      const reason = effect.reason === "dependency_kind_changed" ? "A change of permission cannot transfer pending deliveries."
        : effect.reason === "receiver_incompatible" ? "The new receiver cannot accept the original fields."
        : `${subscriber} still needs access to ${writer} to finish these deliveries.`;
      const rules = [...rows.values()].map(({rule}) => rule);
      return <section key={JSON.stringify([effect.writer, effect.subscriber])}>
        {effect.affected > 0 && <div className="alert bad" role="alert"><Icon.alert />
          <span><strong>{effectCount(effect)}.</strong> {reason} The current selection stays in place.</span>
        </div>}
        <table>
          <caption>{writer} → {subscriber}</caption>
          <thead><tr><th scope="col">Effect</th><th scope="col">Current</th>
            <th scope="col">{queued ? "After activation" : "After confirmation"}</th></tr></thead>
          <tbody>
            <tr><th scope="row">Permission</th><td>{permission(effect.before_kind)}</td><td>{permission(effect.after_kind)}</td></tr>
            {[...rows].map(([key, {rule, before, after}]) => <tr key={key}>
              <th scope="row">{rule.events.join(", ")}<br />{rule.channels.join(", ")} / {rule.levels.join(", ")}</th>
              <td>{ruleLabel(before, effect.before_kind)}</td><td>{ruleLabel(after, effect.after_kind)}</td>
            </tr>)}
          </tbody>
        </table>
        {changed && <p>{permissionChange(effect)}. {effect.after_kind === "none" ?
          "Permission ends at confirmation." : `A new permission starts at ${queued ? "activation" : "confirmation"}.`}</p>}
        {[...reasons].map(reason => <p key={reason}>{reason}</p>)}
        {!changed && !effect.affected && !reasons.size && effect.after.length > 0 &&
          <p>{effect.before.some(rule => rule.status === "active")
            ? "Compatible pending deliveries keep their positions." : "Only newly eligible events will be delivered."}</p>}
        <dl className="plugin-fields">
          <dt>Events</dt><dd>{[...new Set(rules.flatMap(rule => rule.events))].join(", ")}</dd>
          <dt>Receivers</dt><dd>{[...new Set(rules.map(rule => rule.receiver))].map(path => <div key={path}><code>{path}</code></div>)}</dd>
        </dl>
        {effect.after.some(rule => rule.future) && <p>Includes future events matching these filters.</p>}
        {effect.after.some(rule => rule.sensitive) &&
          <div className="alert info"><Icon.info /><span>This subscription includes sensitive channels.</span></div>}
      </section>;
    })}
  </section>;
}

const obstacles: Record<string, [string, string]> = {
  needed_by: ["Required by another plugin", "A required connection also applies while the other plugin is disabled."],
  dependency_cycle: ["Dependencies need attention", "Resolve the dependency cycle first."],
  reference_in_use: ["A protected link is still in use", "Remove the link in the plugin that uses it. Disabling either plugin keeps the link active."],
  reference_release_pending: ["Waiting for confirmation", "A plugin still needs to confirm the release of a link. Check again after it does."],
  reference_unverified: ["Link status unavailable", "Maxitor could not verify the links. Try again when the plugins are available."],
  pending_events: ["Pending deliveries", "Other plugins still need events from this installation. Review delivery before trying again."],
  events_unavailable: ["Delivery status unavailable", "Check again when event delivery is available."],
  storage_unverified: ["Storage ownership unclear", "Ask the operator to verify all versions of this installation."],
  storage_unavailable: ["Storage status unavailable", "The installer could not inspect all versions. Try again later."],
  removal_unavailable: ["Removal unavailable", "Maxitor could not verify that removal can proceed. Check again later."],
};

/** Only public effects of the review belong here. No object names or counts from protected references. */
export function RemovalEffects({ plan, passport, titles, blockers }: {
  plan: RemovalPreview; passport: string; titles: ReadonlyMap<string, string>; blockers: string[];
}) {
  const impact = plan.removal;
  const facts: [string, string][] = [];
  const name = (id: string) => sourceName(id, titles);
  const events = (count: number) => count + (count === 1 ? " event" : " events");
  for (const peer of impact.required_by) {
    facts.push([peer.title, peer.state + " · Requires " + impact.title]);
  }
  for (const id of plan.blocked) {
    if (!impact.required_by.some(peer => peer.passport_id === id)) facts.push([name(id), "Requires " + impact.title]);
  }
  for (const effect of plan.event_effects) {
    if (effect.subscriber === passport || blockers.includes("events_unavailable")) continue;
    if (effect.affected) {
      facts.push([name(effect.subscriber), "Waiting · " + events(effect.affected - effect.in_flight) +
        ". Awaiting confirmation · " + events(effect.in_flight) + "."]);
    } else if (effect.writer === passport && effect.before_kind !== "none" && effect.after_kind === "none") {
      facts.push([name(effect.subscriber), "New " + impact.title + " events will stop. Saved results will stay."]);
    }
  }
  if (impact.closing_deliveries && !blockers.includes("events_unavailable")) {
    const total = impact.closing_deliveries;
    facts.push(["This subscriber", total + (total === 1 ? " pending delivery" : " pending deliveries") +
      " will close." + (impact.closing_in_flight ? " Already in progress · " + events(impact.closing_in_flight) + " may still finish." : "")]);
  }
  for (const link of impact.lost_calls) {
    if (link.consumer !== passport) facts.push([name(link.consumer), "Calls to " + name(link.provider) + " will stop."]);
  }
  for (const page of impact.lost_pages) facts.push([name(page.owner), page.title + " will disappear."]);
  for (const page of impact.surviving_pages) facts.push([name(page.owner), page.title + " will stay available."]);
  if (!blockers.length && !facts.length) return null;
  return <>
    {blockers.map(reason => {
      const [heading, text] = obstacles[reason] ?? obstacles.removal_unavailable;
      return <div key={reason} className="alert warn" role="alert">
        <Icon.alert /><div><strong>{heading}</strong><p>{text}</p></div>
      </div>;
    })}
    {!blockers.length && <h3>What else changes</h3>}
    {!!facts.length && <dl className="consequences">{facts.map(([title, text], index) =>
      <div key={index}><dt>{title}</dt><dd>{text}</dd></div>)}</dl>}
  </>;
}
