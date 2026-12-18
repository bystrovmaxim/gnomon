# Specification Quality Checklist · Shared diagrams for Maxitor and its plugins

**Purpose** Review [#145](https://github.com/bystrovmaxim/gnomon/issues/145) against the agreed scope for the viewer, library and two test plugins.

**Created** 2026-12-17 · **Feature** [spec.md](../spec.md)

## Content Quality

- [x] CHK001 The specification describes observable behavior and responsibilities without prescribing a framework, source layout or protocol.
- [x] CHK002 Reader continuity, reuse by plugins and independent library version selection have a stated purpose.
- [x] CHK003 The invitation example explains the same graph in five views. The roles of the host and library are defined.
- [x] CHK004 Scenarios, requirements, key entities, success criteria and assumptions follow the feature template.

## Requirement Completeness

- [x] CHK005 All decisions required to bound the feature are stated. No unresolved markers remain.
- [x] CHK006 Each requirement has an observable result or an inspectable release artifact.
- [x] CHK007 The checks specify inputs, counts, conditions, comparison rules and expected outcomes.
- [x] CHK008 Outcomes can be assessed without choosing how to implement drawing, interaction or packaging.
- [x] CHK009 Each story has a priority, an independent test and acceptance scenarios.
- [x] CHK010 Edge cases include ambiguous identities, permission changes, late results, unavailable assets, input safety and release failures.
- [x] CHK011 The current viewer, one library and two test consumers bound the work. Future products and site publishing stay outside it.
- [x] CHK012 The existing data path, standard Maxitor presence, camera, Follow, history and known performance gaps have explicit references.

## Feature Readiness

- [x] CHK013 All fourteen requirements have acceptance evidence in the table below.
- [x] CHK014 The five stories cover current readers, plugin authors, collaborators, users of concurrent views and maintainers.
- [x] CHK015 The outcomes cover parity, collaboration, reuse, isolation, recovery, delivery, performance and documentation.
- [x] CHK016 The specification leaves technical design and work sequencing for the next stages.

## Notes

| Requirements | Stories | Evidence required during implementation |
| --- | --- | --- |
| FR-001–FR-004 | 1, 2 | SC-001, SC-003 and SC-006. Compare the viewer against the original behavior and the diagrams in both test consumers. |
| FR-005 | 2, 4 | SC-003 and SC-004. Verify exact identity for the three invitation relationships, a deliberate clear and a failed read. |
| FR-006–FR-008 | 3, 4 | SC-002, SC-004 and SC-006. Check the native camera, the active tab, Follow, the independent reader, permitted details, revocation and movement. |
| FR-009–FR-010 | 2, 4 | SC-003 and SC-004. Exercise overlapping identities, all edge cases, delayed results and 20 replacement cycles. |
| FR-011–FR-012 | 2, 5 | SC-005. Verify normal demo installs separately. Rebuild only A with R2 and then R1. Check the loaded library versions, both graph revisions and the unchanged B build. Reject a modified library asset. |
| FR-013 | 1, 3 | SC-001–SC-006. Record the reference before extraction. Compare each timing separately and keep the original gaps visible. |
| FR-014 | 2, 3, 4, 5 | SC-007. Walk the complete guide from the distribution, verify public coverage and run the examples. |

These checks cover the specification. Product behavior, browser comparisons and timings remain to be verified during implementation.
