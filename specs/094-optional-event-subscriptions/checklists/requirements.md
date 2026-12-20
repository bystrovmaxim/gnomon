# Specification Quality Checklist · Event subscriptions to optional plugins

**Purpose** Review [#143](https://github.com/bystrovmaxim/gnomon/issues/143), step 14.2 of [#72](https://github.com/bystrovmaxim/gnomon/issues/72), after clarification and review.

**Created** 2026-12-18 · **Feature** [spec.md](../spec.md)

## Content Quality

- [x] CHK001 The requirements describe observable decisions. The ownership section records existing boundaries without choosing a new protocol, storage design or algorithm.
- [x] CHK002 Installation, continued independent use, trustworthy counts and recovery have explicit user value.
- [x] CHK003 The first example defines subscriber and provider and explains a gap using item renames.
- [x] CHK004 The draft contains prioritized stories, independent tests, acceptance scenarios, edge cases, requirements, entities, measurable outcomes and assumptions.

## Requirement Completeness

- [x] CHK005 No template placeholders remain. All five answers and the follow-up review decisions have explicit outcomes.
- [x] CHK006 A change to one link, a temporary outage and the end of an entire subscriber period have distinct consequences.
- [x] CHK007 Exact writing times, copy counts, ordered positions and stored effects can be compared across restarts.
- [x] CHK008 The outcome checks can be performed without selecting a framework, transport or internal data model.
- [x] CHK009 All four stories include positive and negative acceptance scenarios.
- [x] CHK010 Races, hidden positions, overlapping rules, missing replies, late attempts, closed periods and stale confirmations are covered.
- [x] CHK011 The scope excludes live editing, backfill, sender infrastructure, product-specific rules, new journal features and physical removal.
- [x] CHK012 The draft identifies which rules from #95 and #142 it preserves, which restriction it supersedes and the decisions from clarification.

## Feature Readiness

- [x] CHK013 Every functional requirement maps to observable acceptance evidence below.
- [x] CHK014 The stories cover both installation orders, normal delivery, changes, outages, recovery and effective access.
- [x] CHK015 Each success criterion specifies a testable comparison, including isolation and the user-visible recovery path.
- [x] CHK016 The implementation constraints preserve the existing ownership and permissions. The plan identifies the checks for entities, resource wrappers and actions.

## Acceptance evidence

| Requirements | What a reviewer can observe | Scenarios | Outcomes |
| --- | --- | --- | --- |
| FR-001–FR-003 | The optional subscriber runs alone. Valid combinations produce one result. Invalid and ambiguous declarations fail consistently. | Story 1.1–1.5, Story 4.1–4.2 | SC-001, SC-006 |
| FR-004–FR-005 | Reviewed access agrees with actual event eligibility in each organization. Other features retain their own rights. | Story 1.2–1.4, Story 3.1, Story 3.9, Story 4.4 | SC-001, SC-005 |
| FR-006–FR-007 | Boundary times, a delayed submission, a replay and both orders of concurrent changes have explicit results. | Story 2.1–2.5 | SC-002, SC-005 |
| FR-008–FR-009 | The observer saves one effect after a lost reply. An independent queue keeps progressing. | Story 3.2, Story 3.6, Story 4.3 | SC-003, SC-004 |
| FR-010–FR-011 | The transition table covers pending and in-flight work, failed switches, repairs, revoked access and restart. | Story 3.1–3.3, Story 3.5–3.9 | SC-003–SC-005 |
| FR-012–FR-013 | Only the authorized failing head can be skipped. The administrator sees counts and reasons without private contents. | Story 3.1, Story 3.4, Story 4.3–4.4 | SC-003, SC-006, SC-007 |
| FR-014 | Required, core and journal outcomes remain independent of the optional rule. | Story 1.4, Story 3.6–3.7 | SC-003, SC-005 |
| FR-015–FR-016 | A reviewer can repeat the packaged example on clean and upgraded installations using the published instructions. | Stories 1–4 | SC-001, SC-007 |

## Notes

- During review, added the three-position example in Story 3.6 to test an ended link behind an unrelated head. Story 2 explicitly keeps the writer enabled during the gap so a delayed event can exist.
- The [review decisions](../spec.md#review-decisions-2026-12-20) cover the two dependency directions, ordering of overlapping endings and fresh grants. These checks review the documents. Runtime evidence belongs to implementation.
