# Specification quality checklist for plugin event delivery

**Purpose** · Review the requirements before clarification and planning.

**Created** 2026-12-15 · **Feature** [Event delivery to Maxitor plugins](../spec.md) · [Issue #95](https://github.com/bystrovmaxim/gnomon/issues/95)

## Content Quality

- [x] The specification describes user outcomes and access contracts. Implementation choices remain for planning.
- [x] Each story identifies the user, the need and the value of solving it.
- [x] The introduction, vocabulary and four sample rows explain delivery without requiring engineering knowledge.
- [x] All mandatory sections are present in template order.

## Requirement Completeness

- [x] No unresolved clarification markers remain.
- [x] Requirements identify observable decisions, effects and refusals.
- [x] Each success criterion gives a comparison, count, time limit or measurement.
- [x] Outcomes can be verified independently of the implementation technology.
- [x] All five stories have independent tests and explicit acceptance scenarios.
- [x] Edge cases cover the recording boundary, interrupted delivery, repeated work, isolation, lifecycle, cleanup and recovery from backup.
- [x] Event Log has one read-only page, separate administrator consent and native history for the core and all enabled plugins. Old event imports and writing back to Notes are excluded.
- [x] Prerequisites, example assumptions, environment limits and later work are identified.

## Feature Readiness

- [x] Every functional requirement maps to acceptance evidence below.
- [x] Scenarios cover installation, both directions of delivery, failure, administrator intervention and viewing the subscriber's results.
- [x] The seven measurable outcomes cover all five stories, operating limits and the author walkthrough.
- [x] The specified identities, access rights and ownership are contractual constraints. The internal design stays outside the specification.

## Notes

These checks assess the draft. The evidence in this table is due during implementation.

| Issue phase | Requirements | Acceptance evidence |
| --- | --- | --- |
| 1. Public contracts | FR-002 | Story 1, SC-001. Compare added optional fields with removed events, fields, channels and levels and changed field types. |
| 2. Declarations and checks | FR-001–005 | Story 1, SC-001. Compare author and installer decisions for installed and packaged targets. Require core format 2, reject format 1 and verify plugin formats 3–5. Include missing filters, a transitive writer, an invalid receiver and a missing extension. |
| 3. Recording | FR-006–008 | Stories 2–3, SC-002–003. Verify normal logging, organization selection, safe fields, a declared reversal, bounded retries, failed commits and PostgreSQL recovery after a lost reply. |
| 4. Acceptance | FR-009–012 | Stories 2–3, SC-002–003. Check writer identity, denied grants, rate limits, repeat submissions and worker isolation. Discover candidates by organization and writer. Verify independent filtering and a journal with no ordinary subscribers. |
| 5. Delivery | FR-008–009, FR-012–016 | Stories 2–4, SC-002–004. Check receiver authorization and role exchange, order, lost replies, disablement, removal and retention. Verify the writer waits for core confirmation, resumes on timeout and can switch while subscribers still have queued work. |
| 6. Administrator views | FR-005, FR-015, FR-017, FR-019–020 | Stories 1, 4 and 5, SC-001, SC-004 and SC-005. Inspect the installation preview, wildcard warning, graph, alarms, administrator scope and one recorded skip. Revoke journal access with open tabs and Follow. Check cached history and delayed responses. |
| 7. Notes and Event Log | FR-018–020 | Stories 2 and 5, SC-005 and SC-007. Check the Notes counter on retry. Verify the automatic history index for newly built Notes and Event Log schemas and unchanged indexes on reuse. Compare four saved ids, points, cards and bar totals across core, Notes and an already enabled writer. Verify two rows in the past and four at Now. Separately verify the core and plugin events when a writer joins after approval. Check grant withdrawal. |
| 8. Failure exercises | FR-008–017, FR-021 | Stories 3–5, SC-003–005. Cover all 18 cases in issue §1.5, a subscriber without a database and a repeat after more than a week. Check that unresolved deliveries survive cleanup. |
| 9. Capacity | FR-017, FR-021 | SC-006. Compare the same workload with and without delivery. Report throughput, action wait, alarm thresholds and recovery. |
| 10. Guides and release | FR-021–022 | SC-007. Verify fresh installation and upgrade evidence, socket documentation, the extension guide, journal consent, timeline, ordinary subscriber example, diagram, tutorial chapters 13 and 17 and the walkthrough with and without delivery. |

**Review decisions**

- The maintainer expanded phase 7 to a separately authorized journal covering the core and every enabled plugin, including future writers. Keep the two [existing item events](../../../packages/maxitor-plugin-template/src/maxitor_notes/events.py) as worked examples.
- The review separated the time to deliver an event from the [five-second page update target](../../../docs/how-to/use-the-time-scale.md). The latter starts when the subscriber saves the result.
- The [creation](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/add_item_action.py) and [rename](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/rename_item_action.py) actions supply the sample fields. A rename to the current title writes no event. Exercise both using a tab authorized to write.
- The approved core example uses `InvitationAcceptedEvent`. Notes increments an internal count once per distinct id. The authorized journal receives metadata only.
