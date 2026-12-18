# Specification Quality Checklist · Optional dependencies between Maxitor plugins

**Purpose** Review [#142](https://github.com/bystrovmaxim/gnomon/issues/142) against step 14.1 of [#72](https://github.com/bystrovmaxim/gnomon/issues/72) before clarification and planning.

**Created** 2026-12-18 · **Feature** [spec.md](../spec.md)

## Content Quality

- [x] CHK001 The public contract describes visible decisions and responsibilities without choosing storage, algorithms or an internal interface.
- [x] CHK002 The opening example explains why a team can use either plugin alone and what it gains by enabling both.
- [x] CHK003 The example defines consumer and provider in terms of the pages a member opens.
- [x] CHK004 The feature includes prioritized journeys, edge cases, functional requirements, key entities, measurable outcomes and assumptions.

## Requirement Completeness

- [x] CHK005 No unresolved placeholders remain. Draft assumptions are identified.
- [x] CHK006 Each requirement has an observable action, decision or reviewable deliverable.
- [x] CHK007 Outcomes specify installation orders, organizations, users, eligible items and expected counts or comparisons.
- [x] CHK008 The outcomes can be checked without selecting a particular implementation.
- [x] CHK009 Each story has a priority, a reason, an independent test and acceptance scenarios.
- [x] CHK010 Edge cases cover invalid declarations, identity collisions, subtrees, revocation, conflicting changes, rollback and outages.
- [x] CHK011 The example uses Dashboard and Notes. Optional event delivery, physical removal and protected references have separate scope.
- [x] CHK012 The spec states existing prerequisites, permissions, the mockup review and the assumptions about unavailable targets and cycles.

## Feature Readiness

- [x] CHK013 The table below maps all sixteen requirements to acceptance evidence.
- [x] CHK014 The four stories cover members, administrators, users with restricted access and plugin authors.
- [x] CHK015 The seven outcomes cover independent use, activation, consistency, recovery, access control, compatibility and adoption.
- [x] CHK016 The design of the mechanism and the implementation sequence remain open for planning.

## Notes

| Requirements | Stories | Evidence required during implementation |
| --- | --- | --- |
| FR-001–FR-003 | 4 | SC-006, SC-007. Validate both migration examples, supported older packages, invalid declarations and cycles, including changes in input order. |
| FR-004–FR-005 | 1, 2 | SC-001, SC-002. Run both installation orders, standalone use and second activation in different organizations. |
| FR-006–FR-007 | 2 | SC-002, SC-003. Compare the preview and current decision for changes on both sides, missing approvals, cancellation, rollback, failure and concurrent proposals. |
| FR-008–FR-009 | 1, 2, 3, 4 | SC-001, SC-002, SC-004, SC-006. Compare discovery, navigation and actual access. Check two item identities, conflicting names, siblings and descendants. |
| FR-010–FR-011 | 3 | SC-004. Exercise links, open tabs, credential exchange and delegated requests before and after revocation in both organizations. |
| FR-012 | 3 | SC-005. Stop the provider and retry the same item after recovery. |
| FR-013 | 4 | SC-006. Reject an optional subscription and verify that no other protected right follows from the connection. |
| FR-014–FR-016 | 1, 2, 3, 4 | SC-001, SC-007. Review the mockup before plugin implementation. Repeat the journeys from the guide with the two marketplace packages. |

This review covers the specification only. The design review, product checks and browser demonstrations remain to be performed.
