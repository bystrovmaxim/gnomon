import type { Installed, Listing, Outcome, RemovalImpact, RemovalPreview, RemovalReceipt } from "@/app/plugins";

type VisiblePlugins = Pick<Listing, "installed" | "removed">;

/** Only an observed transition with a verified removal belongs in the success banner. */
export function removalNotice(previous: VisiblePlugins, current: VisiblePlugins) {
  const prior = new Map(previous.installed.map(item => [item.installation_id, item]));
  const erased = new Map<string, string>();
  for (const item of current.removed) {
    if (!item.removal?.completed_at) continue;
    const before = prior.get(item.installation_id);
    if (before?.passport_id === item.passport_id && (before.state === "removing" || removable(before)))
      return { title: item.title, state: "removed" } as const;
    erased.set(item.passport_id, item.installation_id);
  }
  for (const item of current.installed) {
    const old = erased.get(item.passport_id);
    if (item.state !== "enabled" || !old || item.installation_id === old) continue;
    const before = prior.get(item.installation_id);
    // Warm packages can finish before the first poll sees an installing row.
    if (before ? before.state === "installing" && before.passport_id === item.passport_id :
      previous.removed.some(row => row.installation_id === old && row.removal?.completed_at))
      return { title: item.title, state: "installed" } as const;
  }
  return null;
}

export function removable(row: Installed) {
  return row.state === "enabled" || row.state === "disabled";
}

/** A slow response must still describe the installation whose Details are open. */
export function matchesRemoval(row: Installed, plan: RemovalPreview) {
  const impact = plan.removal;
  return removable(row) && row.installation_id === impact.installation_id && row.version === plan.version &&
    row.name === impact.name && row.state === impact.state;
}

export function removalFailure(error: string) {
  switch (error) {
    case "name_mismatch": return "name";
    case "unauthorized": case "forbidden": case "not_found": case "tab_binding_required":
    case "stale_tab_revision": case "following_read_only": case "historical_read_only": return "access";
    case "stale_review": case "not_removable": case "storage_unverified": return "changed";
    case "needed_by": case "reference_in_use": case "reference_release_pending": case "pending_events": return "blocked";
    case "confirmation_unknown": return "unknown";
    default: return "unavailable";
  }
}

/** Refusals never need object names, hidden counts or the submitted values. */
export function removalRefusal(status: number, error: string) {
  if ([401, 403, 404].includes(status)) return { error: "forbidden" };
  if (status === 400 || status === 422) return { error: "name_mismatch" };
  if (removalFailure(error) !== "unavailable" ||
      ["reference_unverified", "reference_unavailable", "storage_unavailable", "events_unavailable", "removal_unavailable"].includes(error))
    return { error };
  return { error: "unavailable" };
}

export function removalBlockers(plan: RemovalPreview) {
  const impact = plan.removal;
  const reasons = new Set(impact.reasons);
  if (plan.refusal) reasons.add(plan.refusal);
  if (impact.required_by.length || plan.blocked.length) reasons.add("needed_by");
  if (impact.reference_status !== "clear") reasons.add("reference_" + impact.reference_status);
  if (impact.storage_status !== "verified") reasons.add("storage_" + impact.storage_status);
  if (plan.pending_events > 0) reasons.add("pending_events");
  if (plan.approval || plan.cycle.length || (!reasons.size && (!plan.review || (!impact.managed && !impact.external))))
    reasons.add("removal_unavailable");
  return Array.from(reasons);
}

export function canConfirmRemoval(plan: RemovalPreview | null, typed: string, readOnly: boolean, submitting: boolean) {
  return !!plan && !readOnly && !submitting && !!plan.review && !!typed && typed === plan.removal.name &&
    removalBlockers(plan).length === 0;
}

export function removalScope(impact: RemovalImpact) {
  const { organization, managed, external } = impact;
  if (impact.storage_status !== "verified" || (!managed && !external)) return "Storage coverage is unknown.";
  const limits = " Backups are untouched. The plugin owner handles external data.";
  if (!managed) return "This installation in " + organization + " has no Maxitor-managed data." + limits;
  if (external) return "Only data managed by Maxitor for this installation in " + organization +
    " will be permanently deleted, including drafts and revisions in all versions. Other organizations will keep their data." + limits;
  return "All drafts, published data and past versions of this plugin in " + organization +
    " will be permanently deleted. Other organizations will keep their data. If you reinstall, you’ll start empty." + limits;
}

/** Recover a lost reply once, never by submitting the confirmation a second time. */
export async function removalConfirmation(
  refresh: () => Promise<Outcome<Listing>>, passportId: string, installationId: string,
): Promise<Outcome<RemovalReceipt>> {
  const unknown = { ok: false, refusal: { error: "confirmation_unknown" } } as const;
  const answer = await refresh().catch(() => null);
  if (!answer) return unknown;
  if (!answer.ok) return removalFailure(answer.refusal.error) === "access" ?
    { ok: false, refusal: { error: "forbidden" } } : unknown;
  const { installed, removed } = answer.data;
  if (!Array.isArray(installed) || !Array.isArray(removed)) return unknown;
  const matches = [...installed, ...removed].filter(item =>
    item.installation_id === installationId && item.passport_id === passportId);
  const [row] = matches;
  if (matches.length !== 1 || !row.removal || (row.state !== "removing" && row.state !== "removed")) return unknown;
  return { ok: true, data: { state: row.state } };
}
