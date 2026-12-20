# Specification Quality Checklist · Protected references between Maxitor plugins

**Purpose** Check the scope and acceptance evidence for [#140](https://github.com/bystrovmaxim/gnomon/issues/140), step 14.3 of [#72](https://github.com/bystrovmaxim/gnomon/issues/72), before clarification and planning.

**Created** 2026-12-20 · **Feature** [spec.md](../spec.md)

## Content Quality

- [x] CHK001 The draft distinguishes the shared SDK and owner responsibilities required by #140 from decisions about storage layout, interfaces and retry timing left to planning.
- [x] CHK002 Editors can keep their drafts, consumers can rely on their links and operators can investigate interrupted changes safely.
- [x] CHK003 The opening example defines both participants and follows one note from two independent uses to a permitted deletion.
- [x] CHK004 The specification contains prioritized stories, independent tests, acceptance scenarios, edge cases, functional requirements, key entities, outcomes and assumptions.

## Requirement Completeness

- [x] CHK005 No unresolved placeholders remain. Proposed product choices are grouped under working assumptions for clarification.
- [x] CHK006 The draft identifies who can make each change, when protection starts and the evidence required to end it.
- [x] CHK007 Each outcome states a count, invariant or comparison a reviewer can check.
- [x] CHK008 Outcomes apply across storage arrangements and do not depend on a particular implementation or tool.
- [x] CHK009 All 17 acceptance scenarios identify a starting condition, an action and the expected result.
- [x] CHK010 The draft covers reused identifiers, late replies, conflicting edits, multiple slots, incomplete restoration and revoked access.
- [x] CHK011 The examples require a real owner and independent test consumers. Production consumer applications and the removal workflow in #94 stay outside this issue.
- [x] CHK012 The specification distinguishes existing dependency and event rules from proposals for Notes, optional connections and recovery controls.

## Feature Readiness

- [x] CHK013 Every functional requirement maps to acceptance evidence below.
- [x] CHK014 The stories cover installation, ordinary changes, refused deletion, replacement, access restrictions, outages, recovery and maintenance.
- [x] CHK015 The criteria define how to verify last-link protection, independent adoption, consistency, isolation, recovery, cost and the published guidance.
- [x] CHK016 The specification leaves implementation choices to planning and reserves approval of any interface for the maintainer.

## Acceptance evidence

| Requirements | What a reviewer can observe | Scenarios | Outcomes |
| --- | --- | --- | --- |
| FR-001, FR-002 | Checks agree across installation and upgrades. A third consumer changes only the owner's data. Plugins without declarations keep working. | Story 2.1, 2.2, 2.5 | SC-002 |
| FR-003, FR-004 | Authorization is scoped to the exact organization, installation, object and slot. Both attachment roles stay in one slot. Distinct attachments survive independent removal. Selection preserves the public key. The owner retains no private content from the source. | Story 2.2–2.4, 3.4 | SC-001, SC-003, SC-005 |
| FR-005, FR-006 | Concurrent removal and attachment have one winner. A pending reservation survives a lost reply. A proven cancellation wins in both arrival orders against first reservation. | Story 3.1–3.2, 4.3 | SC-003, SC-004 |
| FR-007, FR-008 | Replacement and source deletion preserve live uses. A late release cannot remove a later attachment. An intermediate removal can settle a delayed confirmation only with proof. Restart and retries settle each change once. | Story 2.4, 3.2–3.4 | SC-003, SC-004 |
| FR-009, FR-010 | A blocked publication or rollback preserves the draft and history. Separate details respect permissions. Both links open the same edited note for authorized readers. Releasing the last link allows a fresh deletion. | Story 1.1–1.4 | SC-001, SC-005 |
| FR-011, FR-012, FR-013 | Disabled installations retain their protections. Migration, restore, version changes and destructive operations cannot discard outstanding uses or evidence. | Story 4.1–4.2 | SC-004, SC-006 |
| FR-014 | An operator can distinguish uncertain saves from proven cancellations and review the outcomes of accepted and refused repairs. | Story 4.3 | SC-004, SC-005, SC-008 |
| FR-015 | Deletion does not contact consumers. Unrelated work proceeds during an outage. Both storage arrangements compare 1 and 32 verified consumer installations. | Story 3.1–3.2, 4.4 | SC-004, SC-007 |
| FR-016 | A second author can repeat the example. An operator can account for existing uses and verify the repair history. | Story 1.1–1.3, 2.1, 4.3 | SC-002, SC-008 |

## Notes

- The first review found that the last-link check omitted the disabled consumer and that documentation lacked an independent acceptance check. SC-001 now expects “three refusals followed by one successful deletion”. SC-008 asks a second author to reproduce the example.
- The second review checked the declaration, conflict and migration cases against the story outcomes. SC-005 now distinguishes an editor who may inspect just one blocking source from a user with no access.
- The [technical decisions](../plan.md#review-decisions) map all nine findings to implementation and evidence. This checklist assesses the specification only. Runtime checks and the maintainer's explicit approval of each desktop and phone mockup remain separate.
