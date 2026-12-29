// packages/maxitor/maxitor-core/web/lib/pluginRequirements.ts
import type { ExtensionRequirement, OptionalConnection } from "@/app/plugins";

export function requirementText(item: ExtensionRequirement): string {
  const actual = item.installed_version ? `installed ${item.installed_version}` : "missing";
  return `Requires ${item.extension} ${item.version}, ${actual}`;
}

export function requirementRefusal(refusal: Record<string, unknown>): string {
  if (refusal.range === null) return `Cannot verify the selected release of ${String(refusal.extension)}.`;
  const name = refusal.inventory === "selected" ? "selected" : "installed";
  const actual = refusal.installed_version
    ? `${name} ${String(refusal.installed_version)}`
    : name === "selected" ? "selected release missing or unreadable" : "missing";
  return `Requires ${String(refusal.extension)} ${String(refusal.range)}, ${actual}`;
}

export function connectionText(reason: string) {
  const reasons: Record<string, string> = {
    connected: "Connected", inactive: "Consumer inactive", approval: "Approval required", missing: "Not installed",
    disabled: "Disabled", identity: "Different plugin", version: "Incompatible version", incompatible: "Incompatible release",
  };
  return reasons[reason] ?? "Unavailable";
}

export function pageText(reason: string) {
  const reasons: Record<string, string> = {
    visible: "Visible", target: "Target missing", scope: "Missing item key", ancestor: "Parent unavailable",
  };
  return reasons[reason] ?? "Hidden";
}

export function selectionKey(items: {installation_id?: string; passport_id: string; version: string; state: string}[]) {
  return JSON.stringify(items.map(row => [row.passport_id, row.version, row.state, row.installation_id]));
}


const list = new Intl.ListFormat("en", { type: "conjunction" });

export function prettyRange(range: string): string {
  return range.replaceAll(">=", "≥").replaceAll("<=", "≤").replace(/,\s*/g, ", ");
}

export function pageAudience(roles: string[]) {
  if (!roles.length || roles.includes("member")) return "Members";
  return list.format(roles.map(role => role === "administrator" ? "Administrators" : role));
}

type Page = {title: string; path: string[]; roles: string[]};

/** Keep an entry page in its children's trail and group only siblings with the same audience. */
export function pageRoutes(pages: Page[]) {
  const paths = new Set(pages.flatMap(({path, roles}) =>
    path.map((_, i) => JSON.stringify([path.slice(0, i + 1), roles]))
  ));
  const routes = new Map<string, { path: string[]; titles: string[]; audience: string }>();
  for (const {title, path, roles} of pages) {
    if (paths.has(JSON.stringify([[...path, title], roles]))) continue;
    const key = JSON.stringify([path, roles, path.length ? "" : title]);
    const row = routes.get(key) ?? { path, titles: [], audience: pageAudience(roles) };
    row.titles.push(title);
    routes.set(key, row);
  }
  return [...routes.values()].map(({path, titles, audience}) => ({parts: [...path, list.format(titles)], audience}));
}

export function selectionText(state: string) {
  const labels: Record<string, string> = {
    enabled: "Enabled", disabled: "Disabled", installing: "Installing", failed: "Installation failed", removing: "Removing",
  };
  return labels[state] ?? "Not installed";
}

/** A review compares both sides, so name the plugin responsible for a missing connection. */
export function effectStatus(item: OptionalConnection, provider: string) {
  if (item.reason === "inactive" && item.consumer_state !== "enabled") {
    return `${item.consumer_title} ${selectionText(item.consumer_state).toLowerCase()}`;
  }
  return connectionStatus({ ...item, provider_title: provider }, true);
}

export function connectionStatus(item: OptionalConnection, incoming: boolean) {
  if (item.consumer_state === "absent") return selectionText(item.provider_state);
  if (item.reason === "inactive") {
    const status = selectionText(item.consumer_state);
    return incoming ? status : `${item.consumer_title} ${status.toLowerCase()}`;
  }
  const status = item.reason === "missing" ? selectionText(item.provider_state) : connectionText(item.reason);
  if (!incoming || !["disabled", "missing"].includes(item.reason)) return status;
  return `${item.provider_title} ${status.toLowerCase()}`;
}

export function pageExplanation(item: OptionalConnection, page: OptionalConnection["pages"][number], provider: string) {
  const parent = page.parent?.split(":").pop()?.replace(/[-_]/g, " ");
  const place = parent ? `each readable ${provider} ${parent}` : provider;
  if (item.consumer_state === "absent") return `Adds ${page.title} under ${place} when the connection is available.`;
  if (page.reason === "visible") return `${page.title} appears under ${place}.`;
  if (item.reason === "disabled") return `Enable ${provider} to show ${page.title} under ${place}.`;
  if (item.reason !== "connected") return `${page.title} is hidden under ${place}.`;
  return `${page.title} is unavailable under ${provider}. ${pageText(page.reason)}. API access continues.`;
}
