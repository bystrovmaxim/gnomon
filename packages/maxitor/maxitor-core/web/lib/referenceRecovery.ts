/** The server rechecks both permission and the observed attempt before accepting either command. */
export type ReferenceOperation = {
  operation_id: string; generation: string; consumer: string; attempt_id: string; attempted_at: string;
  observed: "reserved"; decision: "unknown" | "live" | "cancelled" | "missing"; review: string;
};
export type ReferenceReport = { operations: ReferenceOperation[]; can_retry: boolean; can_repair: boolean };
export type ReferenceAudit = { operator: string; recorded_at: string; reason: string };
export type ReferenceTarget = Pick<ReferenceOperation, "operation_id" | "generation" | "attempt_id" | "observed" | "review">;
export type RecoveryFailure = { stage: "offline" | "denied" | "stale" };
export type Review = { stage: "retry" | "verify" | "repair"; operation: ReferenceOperation };
export type Decision = { stage: "missing" | "live"; operation: ReferenceOperation };
export type Receipt = { outcome: "scheduled" | "repaired"; audit?: ReferenceAudit };
export type Reply<T> = { ok: true; data: T } | { ok: false; failure: RecoveryFailure };

type Command =
  | { action: "retry"; target: ReferenceTarget }
  | { action: "repair"; target: ReferenceTarget; reason: string };

/** Only known states cross into the rendered error. */
export function recoveryFailure<T extends { status: number }>({ status }: T): RecoveryFailure {
  if (status === 401 || status === 403 || status === 404) return { stage: "denied" };
  return { stage: status === 409 ? "stale" : "offline" };
}

export function repairReason(text: string) {
  return text.replace(/[\u0000-\u001f]+/g, " ").trim();
}

function sameReservation(item: ReferenceOperation, other: ReferenceOperation) {
  return item.generation === other.generation && item.operation_id === other.operation_id &&
    item.consumer === other.consumer && item.observed === "reserved" && other.observed === item.observed;
}

export function beginReview(report: ReferenceReport, item: ReferenceOperation, stage: "verify" | "retry"): Review | null {
  const allowed = stage === "retry" ? report.can_retry : report.can_repair;
  if (!allowed || !item.review || !item.attempt_id) return null;
  const found = report.operations.find(row => sameReservation(row, item));
  return found && found.review === item.review && found.attempt_id === item.attempt_id ? { stage, operation: found } : null;
}

/** The second, targeted read issues a fresh attempt and proof for the same reserved attachment. */
export function cancellationResult(review: Review, report: ReferenceReport): Review | Decision | RecoveryFailure {
  if (!report.can_repair) return { stage: "denied" };
  const [operation] = report.operations;
  if (review.stage !== "verify" || report.operations.length !== 1 || !sameReservation(operation, review.operation)) {
    return { stage: "stale" };
  }
  if (operation.decision === "missing" || operation.decision === "live") return { stage: operation.decision, operation };
  if (operation.decision !== "cancelled") return { stage: "offline" };
  if (!operation.review || !operation.attempt_id) return { stage: "stale" };
  return { stage: "repair", operation };
}

export function confirmation(review: Review | null, text: string): Command | null {
  if (!review || review.stage === "verify") return null;
  const { operation_id, generation, attempt_id, observed, review: proof, decision } = review.operation;
  const target = { operation_id, generation, attempt_id, observed, review: proof };
  if (review.stage === "retry") return { action: "retry", target };
  const reason = repairReason(text);
  if (!reason || reason.length > 256 || decision !== "cancelled") return null;
  return { action: "repair", target, reason };
}
