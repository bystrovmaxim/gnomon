import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  beginReview, cancellationResult, confirmation, recoveryFailure, repairReason,
  type ReferenceOperation, type ReferenceReport,
} from "../lib/referenceRecovery.ts";

const operation: ReferenceOperation = {
  consumer: "org.tasks", operation_id: "op", generation: "generation", attempt_id: "attempt",
  observed: "reserved", attempted_at: "2026-12-20T09:00:00Z", decision: "unknown", review: "initial",
};
const report: ReferenceReport = { operations: [operation], can_retry: true, can_repair: true };
const cancelled: ReferenceOperation = { ...operation, decision: "cancelled", review: "verified" };
const checked = { ...report, operations: [cancelled] };

test("Follow excludes operator evidence and the reader’s verified list of links", () => {
  const operator = readFileSync(new URL("../components/ReferenceRecovery.tsx", import.meta.url), "utf8");
  const links = readFileSync(new URL("../../../../maxitor-plugin-template/web/app/[org]/notes/RevisionDialog.tsx", import.meta.url), "utf8");
  assert.match(operator, /<div className="dlg sheet plugin-access reference-recovery" data-follow-private=/);
  assert.match(links, /<ul className="nt-references" data-follow-private=/);
});

test("an inspection alone cannot release a reservation, even if a previous read reported cancellation", () => {
  const review = beginReview(checked, cancelled, "verify");
  assert.ok(review);
  assert.equal(confirmation(null, "reason"), null);
  assert.equal(confirmation(review, "reason"), null);
  assert.equal(beginReview(report, { ...operation, generation: "stale" }, "verify"), null);
  assert.equal(beginReview(report, { ...operation, attempt_id: "stale" }, "retry"), null);
});

test("verify cancellation checks the exact generation at the selected consumer and fails closed", () => {
  const review = beginReview(report, operation, "verify");
  assert.ok(review);
  assert.deepEqual(cancellationResult(review, { ...report, operations: [] }), { stage: "stale" });
  assert.deepEqual(cancellationResult(review, { ...checked, operations: [cancelled, cancelled] }), { stage: "stale" });
  for (const change of [{ generation: "next" }, { operation_id: "next" }, { consumer: "other" }, { review: "" }]) {
    assert.deepEqual(cancellationResult(review, { ...checked, operations: [{ ...cancelled, ...change }] }), { stage: "stale" });
  }
  for (const decision of ["missing", "unknown", "live"] as const) {
    const result = cancellationResult(review, { ...report, operations: [{ ...operation, decision }] });
    assert.equal(result.stage, decision === "unknown" ? "offline" : decision);
  }
  assert.deepEqual(cancellationResult(review, { ...checked, can_repair: false }), { stage: "denied" });
});

test("explicit confirmation uses only the fresh proof and one bounded reason, cancellation drops it", () => {
  const review = beginReview(report, operation, "verify");
  assert.ok(review);
  const verified = cancellationResult(review, checked);
  assert.equal(verified.stage, "repair");
  assert.equal(confirmation(verified, "  \n  "), null);
  assert.equal(confirmation(verified, "x".repeat(257)), null);
  assert.equal(repairReason("  Stopped\r\nby source   "), "Stopped by source");
  assert.deepEqual(confirmation(verified, "  Stopped\r\nby source   "), {
    action: "repair", target: { operation_id: "op", generation: "generation", attempt_id: "attempt",
      observed: "reserved", review: "verified" }, reason: "Stopped by source",
  });
  assert.equal(confirmation(null, "Stopped by source"), null);
});

test("a retry confirms the same attempt without any user edit or recovery reason", () => {
  const retry = beginReview(report, operation, "retry");
  assert.ok(retry);
  assert.deepEqual(confirmation(retry, "private"), {
    action: "retry", target: { operation_id: "op", generation: "generation", attempt_id: "attempt",
      observed: "reserved", review: "initial" },
  });
});

test("inspection grants neither intervention by default and each permission is independent", () => {
  const diagnostic = { ...report, can_retry: false, can_repair: false };
  assert.equal(beginReview(diagnostic, operation, "retry"), null);
  assert.equal(beginReview(diagnostic, operation, "verify"), null);
  assert.equal(beginReview({ ...report, can_retry: false }, operation, "retry"), null);
  assert.equal(beginReview({ ...report, can_repair: false }, operation, "verify"), null);
  assert.equal(beginReview({ ...report, operations: [] }, operation, "verify"), null);
});

test("invalidated reviews and unavailable peers never surface a backend diagnostic or grant recovery", () => {
  for (const [status, stage] of [[403, "denied"], [404, "denied"], [409, "stale"], [500, "offline"], [503, "offline"]] as const) {
    const failure = recoveryFailure({ status, refusal: { error: "secret token", body: "Private source" } });
    assert.deepEqual(failure, { stage });
  }
});
