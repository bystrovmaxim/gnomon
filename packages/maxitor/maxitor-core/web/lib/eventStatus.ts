import type { EventEffect, OperatorDelivery, OrganizationDelivery, QueueStatus, ResolutionStatus } from "../app/plugins";

export const skipLabel = "Skip further delivery attempts";
export const skipWarning = "The queue will continue. An attempt already sent may still finish. Changes already made will remain.";
export const stoppedLabel = "Further delivery attempts have stopped for this event.";

export function statusLabel(available: boolean, count: number) {
  return !available ? "Delivery unavailable" : count ? `${count} pending` : "No pending deliveries";
}

const messages = new Map<string, string>([
  ["offline", "Receiver offline"], ["receiver_unavailable", "Receiver unavailable"],
  ["unavailable", "Service unavailable"], ["incompatible", "Incompatible receiver"],
  ["ended", "Access period ended"], ["revoked", "Access revoked"],
  ["invalid_receipt", "Invalid response"], ["timeout", "Receiver timed out"],
  ["invalid_record", "Invalid event"], ["invalid_timestamp", "Invalid timestamp"],
  ["unknown_organization", "Unknown organization"], ["writer_disabled", "Writer disabled"],
  ["undeclared_event", "Undeclared event"], ["invalid_payload", "Invalid event fields"],
  ["identity_conflict", "Event ID conflict"],
  ["stale", "Report overdue"], ["pending_bytes", "Pending bytes at limit"],
  ["refused", "Submission refused"], ["limit", "Limit reached"], ["overloaded", "Writer overloaded"],
  ["confirmation_timeout", "Confirmation timed out"], ["write_failed", "Write failed"],
  ["request_failed", "Request failed"], ["submission_failed", "Submission failed"],
  ["incomplete_reply", "Incomplete reply"], ["unconfirmed_on_stop", "Stopped with unconfirmed events"],
  ["depth", "Queue depth"], ["age", "Oldest pending event"], ["attempts", "Retry count"],
]);

export function alarmLabel(code: string) {
  return messages.get(code) ?? "Check delivery";
}

export function queueIssue({ attempts, error, in_flight }: Pick<QueueStatus, "attempts" | "error" | "in_flight">) {
  if (in_flight) return "Awaiting reply";
  return messages.get(error ?? "") ?? (attempts ? "Delivery failed" : "Waiting");
}

export function skipTarget(code: string | undefined, following: boolean, head: QueueStatus) {
  if (!code || following || head.can_skip !== true || !Number.isSafeInteger(head.attempts) || head.attempts < 1 ||
      !Number.isSafeInteger(head.position) || head.position < 1 || !head.event_id || !head.subscriber) return null;
  return { code, subscriber: head.subscriber, position: head.position, event_id: head.event_id };
}

export function sameHead(a: QueueStatus, b: QueueStatus) {
  return a.organization === b.organization && a.subscriber === b.subscriber &&
    a.position === b.position && a.event_id === b.event_id && a.writer === b.writer;
}

/** A source may be waiting behind an unrelated event in the same subscriber queue. */
export function deliveryScope(data: OrganizationDelivery | OperatorDelivery | null,
    subscriber: string | undefined, effects: EventEffect[]) {
  const recipients = new Set(effects.filter(effect => effect.writer === subscriber).map(effect => effect.subscriber));
  const queues = (data?.queues ?? []).filter(item =>
    !subscriber || item.subscriber === subscriber || recipients.has(item.subscriber));
  const resolutions = data && "resolutions" in data ? data.resolutions.filter(item =>
    item.subscriber === subscriber || (item.writer === subscriber && recipients.has(item.subscriber))) : [];
  return { queues, resolutions };
}

export function waitingBehind(item: QueueStatus, effect: EventEffect) {
  return effect.subscriber === item.subscriber && effect.affected > 0 && effect.writer !== item.writer;
}

export function receiverOffline(item: QueueStatus) {
  return !item.can_skip && !item.in_flight && item.error === "offline";
}

export function resolutionLabel(item: ResolutionStatus) {
  return `Delivered ${item.delivered} · Skipped ${item.skipped} · Access revoked ${item.revoked} · Access period ended ${item.ineligible}`;
}

export function eventTime(timestamp: string) {
  const date = new Date(timestamp);
  return Number.isFinite(date.getTime()) ? date.toLocaleString("en-GB", {
    dateStyle: "medium", timeStyle: "medium", timeZone: "UTC",
  }) + " UTC" : "Unknown";
}
