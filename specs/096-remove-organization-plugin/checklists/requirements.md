# Specification Quality Checklist · Remove a plugin from one organization

**Purpose** Check the scope and acceptance evidence for [#94](https://github.com/bystrovmaxim/gnomon/issues/94), step 15 of [#72](https://github.com/bystrovmaxim/gnomon/issues/72), before clarification and planning.

**Created** 2026-12-21 · **Feature** [spec.md](../spec.md)

## Content Quality

- [x] CHK001 The draft describes administrator choices, visible states, limits and recovery guarantees. Planning owns the implementation.
- [x] CHK002 The opening example explains permanent loss, keeping data by disabling a plugin and continuing work in a second organization.
- [x] CHK003 The task, note and event count illustrate the three kinds of obligations in ordinary terms.
- [x] CHK004 The draft contains priorities, independent tests, acceptance scenarios, edge cases, requirements, key entities, outcomes and assumptions.

## Requirement Completeness

- [x] CHK005 No unresolved template markers remain. Design review is a separate decision for the maintainer.
- [x] CHK006 Each requirement identifies the relevant actor or installation and the outcome to check.
- [x] CHK007 The outcomes specify measurable limits, counts, interruption points and observable user tasks.
- [x] CHK008 The checks can be evaluated independently of any particular language, framework or storage product.
- [x] CHK009 Each story covers both permitted behavior and the applicable refusal or failure cases.
- [x] CHK010 Cases include wrong names, restricted details, delayed acknowledgements, concurrent changes, restarts and sharing a release.
- [x] CHK011 The scope distinguishes removal from disabling, a failed installation, organization deletion and global package removal.
- [x] CHK012 The draft identifies the marketplace, optional dependencies, event delivery, optional subscriptions and protected references as existing contracts.

## Feature Readiness

- [x] CHK013 Every requirement maps to a scenario and a measurable outcome below.
- [x] CHK014 The four stories follow a review through resolution, confirmation, cleanup, recovery and reinstallation.
- [x] CHK015 Eight outcomes cover data isolation, refusals, delivery, batching, recovery, return, usability and published guidance.
- [x] CHK016 The draft separates design approval from implementation details and runtime acceptance.

## Acceptance evidence

| Requirements | What a reviewer can observe | Scenarios | Outcomes |
| --- | --- | --- | --- |
| FR-001, FR-002 | The administrator sees the consequences. A wrong name, cancelled review or lost permission changes nothing. | 1.1, 1.4, 2.5, 3.1 | SC-002, SC-007 |
| FR-003, FR-004 | All required dependents block, including disabled ones. Optional features disappear only at acceptance. Independent records survive. | 1.2–1.3, 3.3 | SC-001, SC-002 |
| FR-005 | Both ends of a protected link survive until release is confirmed. Restricted data stays private. | 2.1–2.2, 2.5 | SC-002 |
| FR-006 | A continuing recipient keeps its delivery rights until work resolves. A removed recipient cannot replay its old deliveries. | 2.3–2.4, 3.4 | SC-003, SC-006 |
| FR-007, FR-008 | One current decision takes effect before cleanup. Old tabs cannot write. Progress remains available. | 2.5, 3.1–3.2 | SC-002, SC-004 |
| FR-009 | Only the chosen installation loses its current and historical records. Other work proceeds between batches. | 3.1, 3.3–3.4 | SC-001, SC-004 |
| FR-010, FR-011 | Restart and concurrent attempts yield one completion. Unknown progress stays distinct from zero. | 3.2, 3.4, 4.1–4.3 | SC-004, SC-005, SC-006 |
| FR-012 | Reinstallation starts empty. History identifies the old installation and a stale request cannot reach the new one. | 3.4 | SC-003, SC-006 |
| FR-013 | Both viewport sizes support review, refusal, typed confirmation, progress and history. | 1.1–1.4, 2.1–2.5, 3.1–3.4, 4.3 | SC-007 |
| FR-014 | A second reader reproduces refusal, resolution and reinstall, then verifies recovery using the published instructions. | 1.1–1.3, 2.1, 3.4, 4.1 | SC-008 |

## Notes

- The first pass found that “one record group” in SC-004 had no definition and the documentation lacked a separate acceptance check. The draft now uses “2,501 eligible records of one kind” and pairs FR-014 with SC-008.
- The maintainer approved the 22 scenarios of the [interactive preview](../mockup/index.html) on desktop and phone on 2026-12-21. The specification records the four approved groups. This checklist assesses the draft. Runtime acceptance and verification of the published guidance remain separate steps.
