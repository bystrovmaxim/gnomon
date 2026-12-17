import type { QueueStatus } from "../app/plugins";

export const skipLabel = "Skip further delivery attempts";
export const skipWarning = "The queue will continue. An attempt already sent may still finish. Changes already made will remain.";
export const stoppedLabel = "Further delivery attempts have stopped for this event.";

export function statusLabel(available: boolean, count: number) {
  return !available ? "Delivery unavailable" : count ? `${count} pending` : "No pending deliveries";
}

const messages = new Map<string, string>([
  ["offline", "Receiver offline"], ["receiver_unavailable", "Receiver unavailable"],
  ["unavailable", "Service unavailable"], ["incompatible", "Incompatible receiver"],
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

export function queueIssue({ attempts, error }: Pick<QueueStatus, "attempts" | "error">) {
  return attempts ? messages.get(error ?? "") ?? "Delivery failed" : "Waiting";
}

export function skipTarget(code: string | undefined, following: boolean, head: QueueStatus) {
  if (!code || following || head.attempts < 1 || !Number.isSafeInteger(head.position)) return null;
  return { code, subscriber: head.subscriber, position: head.position, event_id: head.event_id };
}

export function sameHead(a: QueueStatus, b: QueueStatus) {
  return a.organization === b.organization && a.subscriber === b.subscriber &&
    a.position === b.position && a.event_id === b.event_id;
}
