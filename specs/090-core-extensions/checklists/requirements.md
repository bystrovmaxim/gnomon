# Specification quality checklist — Maxitor core extensions

**Purpose** Review the requirements for [#127](https://github.com/bystrovmaxim/gnomon/issues/127) before clarification and planning.

**Created** 2026-12-14 · **Feature** [Maxitor core extensions](../spec.md)

## Content Quality

- [x] The specification describes observable behavior and the contracts fixed by the issue. Internal design choices remain for the plan.
- [x] Each story identifies what a platform administrator, organization administrator or author can accomplish.
- [x] The opening and examples explain the feature without requiring knowledge of the core's internals.
- [x] All mandatory sections are complete.

## Requirement Completeness

- [x] No unresolved clarification markers remain.
- [x] Each requirement states a decision, an observable result or a document that can be reviewed.
- [x] The outcomes specify counts, comparisons or a pass condition for each case.
- [x] Success can be judged independently of the implementation.
- [x] The stories include independent tests and acceptance scenarios.
- [x] Edge cases include conflicting permissions, missing settings, an invalid deployment, a failed migration and a previously enabled extension disappearing.
- [x] The boundary between the test socket in #127 and the production sockets in #95 is explicit.
- [x] Dependencies, trust assumptions and existing plugin compatibility are identified.

## Feature Readiness

- [x] The issue's seven phases map to the requirements and evidence below.
- [x] The scenarios cover review, installation, restart, restricted access, recovery and dependent plugins.
- [x] The six measurable outcomes cover the user journeys and the author guides.
- [x] The specification leaves package layout, internal algorithms and storage design to planning.

## Notes

The checkmarks assess the specification only. The stand demonstrations and refusal tests are acceptance criteria for implementation.

| Issue phase | Requirements | Evidence to collect |
| --- | --- | --- |
| 1. Passport and review | FR-002–003 | Story 1 and SC-002. Check target selection, requested rights and private imports against the chosen build. |
| 2. Public package and internal authority | FR-003, FR-011–012 | Story 3 and SC-003. Check the authorized read, caller role, absence of public routes and enforcement of limits. Both [token cases](../contracts/sockets.md#tokens-with-an-internal-role-name) preserve the registered role and deny the internal read. |
| 3. Profile and setup | FR-001, FR-004–007 | Stories 2 and 4 and SC-001–004. Check the pinned manifest, same-version substitution, both secret sources, transfer and recovery under separate OS accounts, file permissions and package conflicts. Verify atomic creation and rollback of the role, schema and empty ledger. |
| 4. Startup | FR-008–010 | Stories 2 and 4, edge cases and SC-001–004. Distinguish a fresh installation from a lost deployment. Check refusal on a missing ledger before and after first activation. |
| 5. Enabled identities and dependencies | FR-003, FR-010, FR-015–016 | Stories 4 and 5 and SC-002, SC-004–005. Compare the four decisions, the Notes baseline and the older core's format refusal. Verify both orders of final enablement and extension selection. |
| 6. Test extension and socket | FR-007, FR-011–012, FR-014, FR-017 | Stories 1–5 and SC-001 through SC-005. Verify the [missing ledger cases](../quickstart.md#verify-a-missing-migration-ledger). Check the observation model offline, including a nullability mismatch. Compare the stored observation with the core passport and check the separate `sdk` approval denial and retry. Compare the [eight capacity decisions](../quickstart.md#verify-socket-capacity). Check [one owner per scenario and stage](../quickstart.md#stand-scenario-owners). Compare the three graph exports for SC-006 and leave the criterion open. |
| 7. Author and operator guides | FR-013–014, FR-018 | Complete SC-006 with the phase 6 graph comparison and a fresh walkthrough from the documentation index. Check the socket guide against all eight points in #127 §1.4, including worker isolation and release version rules. |

The review distinguishes commands, file names and permissions required by #127 from design decisions. The internal call rules in §1.4 and the shared compatibility decision in §1.7 remain binding when the contracts are written. The sample extension and retained format 3 support are explicit assumptions for clarification.
