// packages/maxitor/maxitor-core/web/app/plugins.ts
// The server actions of Settings → Plugins (specs/073-plugin-marketplace/contracts/actions.md): each calls one action
// of the core's backend with the person's session; the page's scripts never see a token.
"use server";

import { core, type Refusal } from "@/lib/core";
import { removalConfirmation, removalRefusal } from "@/lib/plugin-removal";
import { recoveryFailure, repairReason, type Receipt, type ReferenceReport, type ReferenceTarget, type Reply } from "@/lib/referenceRecovery";

export type Dependency = { passport_id: string; installed: boolean };

export type ExtensionRequirement = {
  extension: string;
  version: string;
  installed_version: string | null;
  status: "compatible" | "extension_missing" | "extension_range";
};

export type OptionalConnection = {
  consumer: string; consumer_title: string; consumer_version: string; consumer_state: string;
  provider: string; provider_title: string; provider_version: string | null; provider_state: string;
  version_range: string; reason: string; pages: { id: string; title: string; parent: string; reason: string }[];
};
export type PluginEffect = { before: OptionalConnection; after: OptionalConnection };
export type ReferenceUse = {
  owner: string; consumer: string; source: string; target: string; relation: string; optional: boolean; reason: string;
};
export type PluginOperation = "install" | "retry" | "enable" | "disable" | "revoke";
export type PluginPreview = {
  current_reference_uses: ReferenceUse[];
  reference_uses: ReferenceUse[];
  version_id: string; version: string; digest: string; blocked: string[]; cycle: string[];
  refusal: string | null; approval: boolean; effects: PluginEffect[]; review: string;
  event_effects: EventEffect[]; pending_events: number;
};

type AffectedPage = { id: string; title: string; owner: string };
export type RemovalImpact = {
  organization: string;
  installation_id: string;
  name: string;
  title: string;
  state: "enabled" | "disabled";
  required_by: { passport_id: string; title: string; state: string }[];
  lost_calls: { consumer: string; provider: string }[];
  lost_pages: AffectedPage[];
  surviving_pages: AffectedPage[];
  storage_status: "verified" | "unverified" | "unavailable";
  managed: boolean;
  external: boolean;
  storage_notice: string;
  reference_status: "clear" | "in_use" | "release_pending" | "unverified";
  closing_deliveries: number;
  closing_in_flight: number;
  reasons: string[];
};
export type RemovalPreview = PluginPreview & { removal: RemovalImpact };
export type RemovalHistory = {
  requested_by: string | null;
  requested_at: string;
  completed_at: string | null;
  remaining_records: number | null;
  resumed: boolean;
};
export type RemovalReceipt = { state: "removing" | "removed" };

export type Installed = {
  installation_id: string;
  removal: RemovalHistory | null;
  optional_dependencies: OptionalConnection[];
  extension_requirements: ExtensionRequirement[];
  passport_id: string;
  name: string;
  title: string;
  description: string;
  version: string;
  state: "installing" | "enabled" | "disabled" | "failed" | "removing" | "removed";
  reason: string | null;
  purl: string;
  installed_by: string;
  installed_at: string;
  depends_on: string[];
  withdrawn: boolean;
  private: boolean;
};

export type Card = {
  optional_dependencies: OptionalConnection[];
  extension_requirements: ExtensionRequirement[];
  passport_id: string;
  name: string;
  title: string;
  description: string;
  version: string;
  purl: string;
  private: boolean;
  state: "active" | "draft" | "rejected";
  reason: string | null;
  fits_core: boolean;
  dependencies: Dependency[];
};

export type Listing = {
  installed: Installed[];
  removed: Installed[];
  marketplace: Card[];
  private: Card[];
  counts: { installed: number; marketplace: number };
};

export type EventSource = { writer: string; version: string; capture: boolean };
export type EventSubscription = {
  writer: string; events: string[]; channels: string[]; levels: string[];
  future: boolean; sensitive: boolean; matches: string[]; receiver: string;
  ordinal: number; optional: boolean; status: string; reason: string; starts: Record<string, string>;
};
export type EventEffect = {
  writer: string; subscriber: string; before_kind: string; after_kind: string;
  before: EventSubscription[]; after: EventSubscription[]; reason: string;
  affected: number; in_flight: number;
};
export type EventPreview = {
  withdrawal: PluginEffect[];
  effects: PluginEffect[];
  subscriptions: EventSubscription[];
  event_effects: EventEffect[];
  journal: boolean; sources: EventSource[]; installation: string; version_id: string;
  generation: string | null; review: string;
};
export type QueueStatus = {
  organization: string; subscriber: string; depth: number; age: number; position: number;
  event_id: string; event: string; attempts: number; next_retry: string; error: string | null; alarms: string[];
  writer: string; in_flight: boolean; can_skip: boolean;
};
export type ResolutionStatus = {
  organization: string; subscriber: string; writer: string;
  delivered: number; skipped: number; revoked: number; ineligible: number;
};
export type WriterStatus = {
  writer: string; process: string; pending_bytes: number; oldest_pending_at: string | null;
  reported_at: string; failures: number; limit_refusals: number; refusals: number;
  error: string | null; alarms: string[];
};
type Delivery = { available: boolean; queues: QueueStatus[]; thresholds: Record<string, number> };
export type OrganizationDelivery = Delivery & {
  sources: EventSource[]; journal: boolean; resolutions: ResolutionStatus[];
};
export type OperatorDelivery = Delivery & {
  writers: WriterStatus[];
  refusals: { writer: string; event_id: string; refused_at: string; reason: string }[];
};
type Tab = { binding: string; revision: number };
type Journal = { code: string; installation: string; digest: string };

export type Details = {
  reference_uses: ReferenceUse[];
  reference_targets: string[];
  reference_installation: string | null;
  optional_dependencies: OptionalConnection[];
  core_version: string;
  tables_known: boolean;
  pages: { title: string; path: string[]; roles: string[] }[];
  required_by: string[];
  required_versions: Record<string, string>;
  event_access: EventPreview | null;
  extension_requirements: ExtensionRequirement[];
  passport_id: string;
  name: string;
  title: string;
  description: string;
  private: boolean;
  withdrawn: boolean;
  version: string;
  purl: string;
  sha256: string;
  core_range: string | null;
  fits_core: boolean;
  dependencies: Dependency[];
  sections: { title: string; path: string }[];
  tables: string[];
  schema_name: string;
  database_user: string;
  deployed: boolean;
  state: string | null;
};

export type Outcome<T> = { ok: true; data: T } | { ok: false; refusal: Refusal };

function outcome<T>(answer: { ok: true; data: T } | { ok: false; refusal: Refusal }): Outcome<T> {
  return answer.ok ? { ok: true, data: answer.data } : { ok: false, refusal: answer.refusal };
}

export async function listPlugins(code: string, query: string): Promise<Outcome<Listing>> {
  return outcome(await core<Listing>("GET", `/api/v1/organizations/${encodeURIComponent(code)}/plugins?query=${encodeURIComponent(query)}`));
}

export async function pluginDetails(tab: Tab, code: string, passportId: string): Promise<Outcome<Details>> {
  return outcome(await core<Details>("GET", `/api/v1/organizations/${encodeURIComponent(code)}/plugins/${encodeURIComponent(passportId)}`, undefined, undefined, tab));
}

export async function inspectReferences(
  tab: Tab, code: string, installation: string, target?: Pick<ReferenceTarget, "operation_id" | "generation">,
): Promise<Reply<ReferenceReport>> {
  const query = new URLSearchParams({ organization: code, installation });
  if (target) {
    query.set("operation_id", target.operation_id);
    query.set("generation", target.generation);
  }
  const result = await core<ReferenceReport>("GET", `/api/v1/plugins/references/operations?${query}`, undefined, undefined, tab);
  if (!result.ok) return { ok: false, failure: recoveryFailure(result) };
  if (!Array.isArray(result.data.operations)) return { ok: false, failure: { stage: "offline" } };
  return { ok: true, data: result.data };
}

function referenceRequest(code: string, installation: string, target: ReferenceTarget) {
  const { operation_id, generation, attempt_id, observed, review } = target;
  return { code, installation, operation_id, generation, attempt_id, observed, review };
}

export async function retryReference(tab: Tab, code: string, installation: string, target: ReferenceTarget): Promise<Reply<Receipt>> {
  const result = await core<Receipt>("POST", "/api/v1/plugins/references/retry", referenceRequest(code, installation, target), undefined, tab);
  return result.ok ? { ok: true, data: result.data } : { ok: false, failure: recoveryFailure(result) };
}

export async function repairReference(tab: Tab, code: string, installation: string, target: ReferenceTarget, reason: string): Promise<Reply<Receipt>> {
  const result = await core<Receipt>("POST", "/api/v1/plugins/references/repair",
    { ...referenceRequest(code, installation, target), reason: repairReason(reason) }, undefined, tab);
  return result.ok ? { ok: true, data: result.data } : { ok: false, failure: recoveryFailure(result) };
}

export async function previewPluginChange(tab: Tab, code: string, passportId: string, operation: PluginOperation): Promise<Outcome<PluginPreview>> {
  return outcome(await core<PluginPreview>("POST", "/api/v1/plugins/preview", {code, passport_id: passportId, operation}, undefined, tab));
}

export async function previewPluginRemoval(
  tab: Tab, code: string, passportId: string, installationId: string,
): Promise<Outcome<RemovalPreview>> {
  const body = { code, passport_id: passportId, installation_id: installationId, operation: "remove" };
  const answer = await core<RemovalPreview>("POST", "/api/v1/plugins/preview", body, undefined, tab);
  if (!answer.ok) return { ok: false, refusal: removalRefusal(answer.status, answer.refusal.error) };
  const { data } = answer;
  if (!data?.removal || !data.version || !data.version_id || data.removal.installation_id !== installationId)
    return { ok: false, refusal: { error: "stale_review" } };
  return { ok: true, data };
}

export async function removePlugin(
  tab: Tab, code: string, passportId: string, installationId: string, name: string, review: string,
): Promise<Outcome<RemovalReceipt>> {
  const body = { code, passport_id: passportId, installation_id: installationId, name, review };
  const answer = await core<RemovalReceipt>("POST", "/api/v1/plugins/remove", body, undefined, tab);
  if (answer.ok && answer.data?.state === "removing") return { ok: true, data: { state: "removing" } };
  if (!answer.ok && (answer.status < 500 || answer.refusal.error !== "unavailable"))
    return { ok: false, refusal: removalRefusal(answer.status, answer.refusal.error) };
  return removalConfirmation(() => listPlugins(code, ""), passportId, installationId);
}

/** install, retry, drop, disable or enable. */
export async function changePlugin(tab: { binding: string; revision: number }, code: string, passportId: string, verb: "install" | "retry" | "drop" | "disable" | "enable", review?: string): Promise<Outcome<{ state: string }>> {
  return outcome(await core<{ state: string }>("POST", `/api/v1/plugins/${verb}`, { code, passport_id: passportId, review }, undefined, tab));
}

export type Added = { version_id: string; sha256: string; purl: string; state: string };

export async function addPrivatePlugin(tab: { binding: string; revision: number }, code: string, purl: string, sha256: string): Promise<Outcome<Added>> {
  return outcome(await core<Added>("POST", "/api/v1/plugins/private", { code, purl, sha256 }, undefined, tab));
}

export async function uploadPrivatePlugin(tab: { binding: string; revision: number }, code: string, fileName: string, contentBase64: string): Promise<Outcome<Added>> {
  return outcome(await core<Added>("POST", "/api/v1/plugins/private/upload", { code, file_name: fileName, content_base64: contentBase64 }, undefined, tab));
}

export async function eventStatus(code: string): Promise<Outcome<OrganizationDelivery>> {
  return outcome(await core<OrganizationDelivery>("GET", `/api/v1/organizations/${encodeURIComponent(code)}/plugins/events/status`));
}

export async function operatorStatus(): Promise<Outcome<OperatorDelivery>> {
  return outcome(await core<OperatorDelivery>("GET", "/api/v1/events/status"));
}

export async function grantJournal(tab: Tab, plan: Journal & { version_id: string; review: string; confirmed: true }) {
  return outcome(await core<{ generation: string; state: string }>("POST", "/api/v1/plugins/events/journal/grant", plan, undefined, tab));
}

export async function revokeJournal(tab: Tab, plan: Journal & { generation: string }) {
  return outcome(await core<{ revoked: boolean }>("POST", "/api/v1/plugins/events/journal/revoke", plan, undefined, tab));
}

export async function skipDelivery(tab: Tab, target: { code: string; subscriber: string; position: number; event_id: string }) {
  return core<{ stopped: boolean; fact_id: string }>("POST", "/api/v1/plugins/events/skip", target, undefined, tab);
}
