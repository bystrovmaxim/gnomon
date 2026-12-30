# Implementation Plan · Maxitor boundaries, business functions and containers

**Branch** `feature/issue-64-maxitor-concept` · **Date** 2026-12-30 · **Spec** [spec.md](spec.md)

**Input** [#64](https://github.com/bystrovmaxim/gnomon/issues/64) · Step 17 of [#72](https://github.com/bystrovmaxim/gnomon/issues/72) · [Five decisions](spec.md#clarifications) · [Existing concept](../059-maxitor-concept/data-model.md)

## Summary

Revise the AOA model in spec 059 and its published graph. A reader must be able to follow a container to one system, identify the single function funding that product or managing that external integration, and see all the functions the system serves. Selecting those functions determines where a system appears even before it owns any containers. The platform owns Authorization. The portal and Payments consume its interface.

Keep Organization, Backbone, Landscape and the Story Map reference as four distinct domains. Document the difference between the shipped core and the proposed boundary policy. Reuse the current graph exporter, register it in the repository's graph build and verify both logical and physical views in Maxitor. The [research](research.md) records the feasibility checks and the [data model](data-model.md) defines the relationships.

## Technical Context

| Area | Decision |
| --- | --- |
| Language and tools | Python 3.12+, uv workspace, AOA pinned at `5036ae06`, existing graph-builder and Open Gnomon Protocol 2.0. No new dependency. |
| Project type and platform | Offline concept model, generated JSON and English documentation in this repository. Use the existing Maxitor web viewer locally and the repository's Linux CI. |
| Storage | Four AOA storage declarations document ownership. The tracked graph and Git history are the artifacts. The ERD check uses an in-memory DuckDB graph. No application database, schema, migration or production data. |
| Testing | Focused pytest checks on the model and a fresh isolated export, protocol validation, named edge and resource assertions, worked examples and an existing-viewer walkthrough. See [quickstart.md](quickstart.md). |
| Performance and reproducibility | Deterministic output under the pinned tools. Zero new requests or queries on a Maxitor runtime path. Check equality of canonical graph output and the saved artifact. |
| Scale | Three stories, 19 scenarios, 12 requirements and five success criteria. Baseline of 17 entities across four domains and four resources. Two system kinds and 16 combinations of optional destinations. |
| Constraints | Preserve the graph path and its history, avoid credentials and use examples without fetching from providers. No runtime permission change, plugin, new UI, renderer edit, submodule change or deployment. |

## Constitution Check

[Constitution 1.14.0](../../.specify/memory/constitution.md) and [repository rules](../../AGENTS.md). Both checks apply to this design. Implementation evidence is collected in the six phases below.

| Gate | Before research | After design |
| --- | --- | --- |
| Principles I–V and workflow | Pass. The specification distinguishes accepted concepts from future delivery and defines observable examples. | Pass. One Boundary vocabulary, two separately named business roles, named owners and repeatable checks. Run `/speckit-tasks` and `/speckit-analyze` before implementation. |
| References, model and resources · 7, 15–32 | Pass. Logical relations do not imply shared storage. This concept has no SQL snapshot or data access methods. | Pass. Only consuming domains declare cross-package links. Local reciprocal links keep both ends. Storage stubs declare their entities without a domain. A pure link adds no entity. Preserve explicit cardinality, lifecycle and field descriptions. |
| Specializations and organization · 36–40, 54 | Pass. Retain the existing system head, dictionary and two variants. Address the single-file baseline in the first phase. | Pass. Put shared fields on the head and keep each variant linked to it. Use class-named files. Keep lifecycle declarations with their entity. |
| Graph · 60, 67 | Pass. Keep the existing assembly entry point and checked-in graph. Close the gap in standard graph registration. | Pass. Discover declarations from loaded classes in an isolated process. Use only `./update-graphs.sh` to write the graph after green phase tests. Include changes in the same phase. |
| Release and shared controls · 68–72 | Pass. This issue changes the input to an existing viewer. No screen or control is designed. | Pass. Inspect the ERD without changing it. Keep phase commits and the complete pull request subject to explicit authorization. Run CI and the regular local browser checks on the pushed revision. |

## Project Structure

### Documentation (this feature)

```text
specs/098-maxitor-concept/
├── spec.md
├── checklists/requirements.md
├── plan.md
├── research.md
├── data-model.md
├── contracts/concept-graph.md
└── quickstart.md
```

The next Spec Kit step generates `tasks.md`. This directory records the design decisions for #64. Spec 059 remains the shared model that future teams open and maintain.

### Source Code (repository root)

Planned implementation layout, including the proposed domain directories, storage directory and test file.

```text
graph-builder.toml
specs/059-maxitor-concept/
├── data-model.md, terms.md, ux.md, epics.md, catalog-filling.md
└── model/
    ├── enterprise_model.py
    ├── domains/
    │   ├── organization/
    │   ├── backbone/
    │   ├── landscape/
    │   └── story_map/
    ├── storage/
    ├── build_graph.py
    ├── graph.json
    └── version.toml
tests/scripts/test_maxitor_concept.py
docs/CHANGELOG.md
```

Keep [enterprise_model.py](../059-maxitor-concept/model/enterprise_model.py) as the assembly point imported by [build_graph.py](../059-maxitor-concept/model/build_graph.py). Define each domain, entity and dictionary in its own snake-case module, for example `domains/landscape/software_system_core_entity.py`. Use a separate module per resource, such as `storage/landscape_storage.py`. Resolve postponed model references in a shared type namespace after ordered imports, loading Container before Software system. Keep service imports out of the exporter.

The move changes some qualified graph identifiers. Compare old and new nodes by unique type and class label, and relations by their originating field. Refresh current deep links from exported IDs. Preserve historical graph files in Git. The [graph contract](contracts/concept-graph.md) defines what readers can rely on across revisions.

## Implementation phases

Follow the six phases in [#64](https://github.com/bystrovmaxim/gnomon/issues/64). Each authorized phase commit includes its own tests and any regenerated graph. Update the matching issue checkbox after the commit.

| Phase | Deliverable and exit check | Coverage |
| --- | --- | --- |
| 1. Vocabulary and structure | Record the baseline, separate declarations, retain the assembly entry point and register `maxitor-concept` in [graph-builder.toml](../../graph-builder.toml). Update the exporter comment. Verify Boundary names, missing or extra entities and equivalent retained relationships across the move. | US1, US3 · FR-001, FR-002, FR-010 · SC-001, SC-004 |
| 2. Organization and Backbone | Compare the model with the [core](../../packages/maxitor/maxitor-core/maxitor/core/entities.py). Label shipped and proposed access, verify independent memberships, the model's nonnegative position constraint, assignment retention, one reference map per boundary and stage placement. | US1–US3 · FR-003–FR-005, FR-011 · SC-001, SC-002, SC-004 |
| 3. Landscape | Put `responsible_function` and `served_functions` on the head. Give each container one system. Check the portal, platform and bank examples, invalid owners, business grouping, deletion blockers, optional links, repository replacement and independent sources. | US2, US3 · FR-005–FR-010 · SC-002, SC-003, SC-005 |
| 4. Graph and ERD | Validate a fresh export with the pinned schema. Exercise the real ERD projection, trace both business roles and inspect all four domains and resources in the viewer. Resolve discrepancies before documenting the result. | US1–US3 · FR-010–FR-012 · SC-001–SC-005 |
| 5. Documentation | Reconcile all five spec 059 pages and adjacent local Russian drafts. Include a core comparison, source mapping, updated build instructions and ERD links. Cross-check every worked example against the graph. Keep drafts out of Git. | US1–US3 · FR-001–FR-012 · SC-001–SC-005 |
| 6. Version and changelog | Propose `0.4.0` → `0.5.0` for the [concept component](../059-maxitor-concept/model/version.toml). Record the changed fields, identifier mapping and consumer steps in one [changelog](../../docs/CHANGELOG.md) entry. Check version scope against the actual diff. | FR-012 · SC-004, SC-005 |

## Verification and handoff

The [verification matrix](quickstart.md#review-the-examples) distinguishes type information from example-level constraints. The existing viewer infers the opposite marker on one-way associations. Inspect the two named outgoing roles and explicitly document their reverse meaning. Demonstrate several systems serving one function and two product views sharing one map. A viewer change would require separate scope.

Review the [Core API](../../docs/plugins/core-api.md), [responsibilities](../../docs/plugins/responsibilities.md), [tutorial index](../../docs/plugins/tutorial/index.md) and [testing chapter](../../docs/plugins/tutorial/13-tests.md) in phase 5 as required by #72. Keep available interfaces separate from planned capabilities. The index currently assigns no plugin tutorial chapter to #64.

Runtime access belongs to [#16](https://github.com/bystrovmaxim/gnomon/issues/16), Backbone to [#144](https://github.com/bystrovmaxim/gnomon/issues/144), Landscape to [#22](https://github.com/bystrovmaxim/gnomon/issues/22) and [#23](https://github.com/bystrovmaxim/gnomon/issues/23). [#84](https://github.com/bystrovmaxim/gnomon/issues/84) owns import. [Story Map #38](https://github.com/bystrovmaxim/gnomon/issues/38) remains outside #72. This work supplies their shared model and examples.
