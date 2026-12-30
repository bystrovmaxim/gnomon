# Specification Quality Checklist · Maxitor design system

**Purpose** Verify [#123](https://github.com/bystrovmaxim/gnomon/issues/123) against step 16 of [#72](https://github.com/bystrovmaxim/gnomon/issues/72) and the maintainer’s requirement for reuse, review and additions.

**Created** 2026-12-29 · **Feature** [spec.md](../spec.md)

## Content Quality

- [x] CHK001 The draft describes what authors and reviewers must be able to do. It leaves the catalog technology and checks to planning.
- [x] CHK002 The opening example explains how a new screen benefits from finding and reusing a shared element.
- [x] CHK003 The roles and examples make sense without reading implementation code.
- [x] CHK004 All mandatory sections are present, including priorities, independent tests and measurable outcomes.

## Requirement Completeness

- [x] CHK005 No unresolved template markers remain. Future design reviews and the formal amendment are explicitly identified.
- [x] CHK006 Each requirement identifies the expected behavior and something a reviewer can verify.
- [x] CHK007 Coverage has defined denominators, including the inventory, six groups, five diagram families and two screen sizes.
- [x] CHK008 Outcomes can be assessed independently of the catalog technology.
- [x] CHK009 Acceptance scenarios cover reuse, a missing element, a rejected proposal, approval, use in two screens and a failing review.
- [x] CHK010 Cases include missing categories, long content, keyboard and sheet interactions, overlapping controls, retired examples and duplicate proposals.
- [x] CHK011 The scope identifies the production reference, the Notes exercise and the future plugin reviews. It excludes unrelated redesign, plugin business features and rollout.
- [x] CHK012 The assumptions identify who approves changes and how the first catalog can be reviewed before it exists.

## Feature Readiness

- [x] CHK013 Each functional requirement maps to at least one independent exercise and measurable outcome below.
- [x] CHK014 The four stories cover the journeys of an author, a reviewer and the maintainer.
- [x] CHK015 The outcomes distinguish evidence of correct reuse from the maintainer’s design decision.
- [x] CHK016 No catalog framework, new service, storage model or implementation technique is prescribed.

## Coverage

| Review exercise | Requirements | Outcomes |
| --- | --- | --- |
| Discover one source and try its variants | FR-001–FR-004 | SC-001 |
| Compare the running page with the catalog and the #121 mockup | FR-005–FR-007 | SC-002, SC-003, SC-006 |
| Use project guidance, propose an addition and obtain a decision | FR-008–FR-012 | SC-004, SC-005 |
| Reproduce a violation with or without a skill, then verify the repair | FR-006, FR-012–FR-014 | SC-003, SC-005, SC-006 |

## Notes

These marks cover specification quality only. The maintainer retains approval of the amendment, catalog design and new elements. Implementation and acceptance evidence belong to later phases.
