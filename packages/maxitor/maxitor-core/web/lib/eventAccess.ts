import type { EventEffect, EventSubscription, PluginPreview } from "../app/plugins";

/** The same consent applies to today's coverage and to newly installed writers. */
export const grantScope = "Event Log receives all new events from Maxitor and enabled plugins, including future plugins. This covers every level and channel, including security and debug. The journal stores all fields sent by plugins, including names and identifiers when supplied.";
export const journalId = "io.github.bystrovmaxim.event-log";

export function canApprove(checked: boolean, reviewedDigest: string, current: string) {
  return checked && !!current && reviewedDigest === current;
}

export function coverageLabel(capture: boolean) {
  return capture ? "Sends events" : "No event support";
}

export function sourceName(writer: string, titles?: ReadonlyMap<string, string>) {
  return writer === "core" ? "Maxitor" : titles?.get(writer) ?? writer;
}

/** The declaration is the unit of verification, even when it names several events. */
export function groupSubscriptions(rules: EventSubscription[]) {
  const groups = new Map<string, EventSubscription[]>();
  for (const rule of rules) {
    const group = groups.get(rule.writer) ?? [];
    group.push(rule);
    groups.set(rule.writer, group);
  }
  for (const group of groups.values()) group.sort((a, b) => a.ordinal - b.ordinal);
  return groups;
}

const inactive = new Map([
  ["missing", "The source is not installed."],
  ["uninstalled", "Install the source to start receiving events."],
  ["inactive", "The subscriber is inactive."],
  ["disabled", "Enable the source to start receiving events."],
  ["approval", "Administrator approval is required."],
  ["identity", "The installed plugin has a different identity."],
  ["version", "The source version is outside the accepted range."],
  ["incompatible", "This release is incompatible."],
  ["not_authorized", "Access has not started."],
  ["unavailable", "Access could not be verified."],
]);

/** Show only known verdicts. An SDK error may identify a name from the reviewed rule. */
export function ruleStatus(rule: EventSubscription) {
  if (rule.status === "active") return "Active";
  if (rule.status === "pending") return "Waiting for verification. The source has no listed release.";
  if (rule.status === "revoked") return "Access revoked. Restoring access starts a new period.";
  if (rule.status === "incompatible") {
    const missing = rule.events.find(name => rule.reason === `events: no public offer for ${name}`);
    if (missing) return `The source does not offer ${missing}.` +
      (rule.events.length > 1 ? " All events are required by this rule." : "");
    if (rule.reason.startsWith("channels/levels:")) return "The source does not offer the requested channel and level.";
    return "The receiver cannot accept the fields offered by this release.";
  }
  return inactive.get(rule.reason) ?? "Access could not be verified.";
}

export function permission(kind: string) {
  return kind === "required" ? "Required" : kind === "optional" ? "Optional" : "None";
}

export function permissionChange(effect: EventEffect) {
  return `${permission(effect.before_kind)} → ${permission(effect.after_kind)}`;
}

export function effectCount({affected, in_flight}: Pick<EventEffect, "affected" | "in_flight">) {
  return `${affected} pending ${affected === 1 ? "delivery" : "deliveries"}` +
    (in_flight ? `, including ${in_flight} in flight` : "");
}

export function blockedChange(plan: PluginPreview) {
  return !!(plan.blocked.length || plan.cycle.length || plan.refusal || plan.pending_events ||
    plan.event_effects.some(effect => effect.affected > 0));
}
