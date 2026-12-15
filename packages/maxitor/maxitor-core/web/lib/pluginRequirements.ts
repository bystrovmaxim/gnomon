// packages/maxitor/maxitor-core/web/lib/pluginRequirements.ts
import type { ExtensionRequirement } from "@/app/plugins";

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
