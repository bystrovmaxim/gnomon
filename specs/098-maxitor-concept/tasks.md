---
description: "Reconcile the Maxitor concept in the six implementation phases of issue #64"
---

# Tasks · Maxitor boundaries, business functions and containers

[Issue #64](https://github.com/bystrovmaxim/gnomon/issues/64) · [Specification](spec.md) · [Plan](plan.md) · [Research](research.md) · [Data model](data-model.md) · [Graph contract](contracts/concept-graph.md) · [Verification guide](quickstart.md)

## Execution rules

- Work on `feature/issue-64-maxitor-concept`. Follow the [constitution](../../.specify/memory/constitution.md), [house rules](../../AGENTS.md) and [six issue phases](plan.md#implementation-phases). Paths start at the repository root. Spec 059 contains the shared concept. Spec 098 defines this change.
- Keep the work offline apart from opening the graph on loopback. Use the existing viewer as a reader. Leave the core, plugins, viewer, protocol, AOA pin, deployed data and infrastructure untouched. Story Map is a reference only.
- Each phase has one commit boundary. Show its diff before committing. Commit only when authorized and tick the corresponding item in #64 after its commit. Use English for tracked material. Keep Russian drafts local.
- Write the [phase-specific tests](quickstart.md#verify-the-implementation-by-phase) first. Check model constraints directly. For graph assertions use a fresh subprocess export. Name tests so each belongs to one of the four pytest selections. Introduce one relevant fault per new check in isolation, confirm only the intended test fails and restore it. Run the phase selection on the restored code. Finish each graph-changing phase with `./update-graphs.sh` and include the regenerated concept graph in that phase.
- Test the exported types and projection mechanically. Use the [examples](quickstart.md#review-the-examples) to check record-level rules that the ERD cannot encode. Keep concrete results in the phase review. A passing example makes no claim of runtime enforcement.
- `[P]` identifies disjoint work in the [parallel examples](#parallel-examples). Integrate changes to the common exporter and test file in order.

## Phase 1 · Setup, vocabulary and model structure

**Goal** · Preserve the starting model while making its ownership, names and generated graph verifiable.

- [ ] T001 Confirm the branch, AOA pin and baseline in `specs/098-maxitor-concept/research.md`. Validate `specs/059-maxitor-concept/model/graph.json` at `fe0b05ed`. Record the four domains, four resources, 17 entities and retained relationships by source class, field and target for the one-time comparison. Keep old revisions in Git.
- [ ] T002 Add the isolated export fixture and vocabulary checks in `tests/scripts/test_maxitor_concept.py`. Check the registered path and command. Compare discovered domain, storage and entity classes with exported nodes by type and label. Reject unrelated service classes, missing declarations and ambiguous class labels. Enforce `BoundaryCoreEntity`, `boundaries`, `granted_boundaries` and `boundary` on systems, containers, initiatives and maps. Reject a boundary parent or kind. A historical rename table and references to a customer's enterprise remain valid.
- [ ] T003 [P] Extract Organization and Backbone declarations from the baseline into `specs/059-maxitor-concept/model/domains/organization/` and `specs/059-maxitor-concept/model/domains/backbone/`. Use one snake-case file per domain and entity. Describe every field, including optional and inverse fields. Keep user states and lifecycle with the user. Apply the Boundary names from FR-002.
- [ ] T004 [P] Extract Landscape declarations into `specs/059-maxitor-concept/model/domains/landscape/`, one class per file. Preserve the existing head, closed dictionary, variants, containers and interfaces during the move. Reserve the ownership change for phase 3.
- [ ] T005 [P] Extract the reference declarations into `specs/059-maxitor-concept/model/domains/story_map/`. Keep the single stage, release slices, initiatives and their dictionary, stories and steps. Keep each lifecycle with its entity and retain all transitions.
- [ ] T006 [P] Extract the four storage stubs into `specs/059-maxitor-concept/model/storage/` using one class-named file per resource. Keep each exact entity set from the [ownership table](data-model.md#ownership), including both dictionaries and variants. Add no domain or read methods to a resource.
- [ ] T007 Replace the old declarations in `specs/059-maxitor-concept/model/enterprise_model.py` with ordered model assembly. Load Container before Software system, resolve postponed annotations in the assembled type namespace, then load the storage stubs. Keep a single assembly import in `specs/059-maxitor-concept/model/build_graph.py` with discovery of loaded classes and one JSON document on stdout.
- [ ] T008 Register `maxitor-concept` in `graph-builder.toml` using the [producer contract](contracts/concept-graph.md#producer-and-compatibility). Correct the outdated registration comment in `specs/059-maxitor-concept/model/build_graph.py`. Check a clean subprocess with no service imports.
- [ ] T009 Run the vocabulary selection, finish with the standard writer and compare `specs/059-maxitor-concept/model/graph.json` with T001. Resolve changed qualified IDs by unique node type and label, then compare relations by field. Preserve stable IDs, creation time and optional update time on core records. Separate canonical formatting from semantic differences. Record the ID mapping for phase 5 and investigate any unrelated graph change.

**Checkpoint** · The concept is reproducible with its original semantics and the new module paths. No entity or relationship disappeared during extraction.

## Phase 2 · Organization and Backbone

### Blocking foundation · Ownership and current behavior

- [ ] T010 [P] Compare `packages/maxitor/maxitor-core/maxitor/core/entities.py` and `packages/maxitor/maxitor-core/maxitor/core/migrations/organization/0001_organization.sql` with the [organization model](data-model.md#organization-and-access). Identify shipped identity, sign-ins, memberships, boundary associations, the last active administrator rule and details omitted by the concept. Distinguish current behavior from proposed policy for T014–T017 and T032.
- [ ] T011 [P] Add membership checks in `tests/scripts/test_maxitor_concept.py`. In an isolated model process, validate `BusinessAreaCoreEntity.position` with its declared constraints. Accept 0 and 1, reject −1 and prove the test fails when the minimum is removed. Use the export to check one-way function and stage references, required and optional ends, reciprocal stage and story fields, the one-way step target, stage placement and absence of reverse dependencies from Boundary.
- [ ] T012 [P] In `specs/059-maxitor-concept/model/domains/backbone/business_area_core_entity.py` keep “`name`, nonnegative `position` within the boundary, `boundary` 1 and `owner` 0..1 pointing to an organization user.” Use the same organization and one-way links. Describe appointment, replacement, vacancy and loss or restoration of access without changing grants, order or assignment history. Describe the [business function deletion rule](data-model.md#business-function-deletion) without adding reverse collections or runtime code.
- [ ] T013 [P] In `specs/059-maxitor-concept/model/domains/story_map/story_map_core_entity.py` and `specs/059-maxitor-concept/model/domains/story_map/story_map_stage_core_entity.py` describe one map per boundary across all product views in the complete example. Scope stage name and position to its function. Preserve “The required `business_area` and optional `owner` point one way to Backbone and the organization user.” Keep `user_stories` 0..* ↔ `stage` 1 and the required one-way step link to a container in the same boundary.

### User Story 1 · Understand who can work inside a boundary (P1, MVP)

**Goal** · A reader can distinguish current membership from proposed access to the contents of a boundary.

**Independent test** · Use one account in two organizations, two independent client boundaries, and no business plugins. Explain all four US1 cases, including recovery when a closed boundary has no active owner.

- [ ] T014 [US1] Extend the membership selection in `tests/scripts/test_maxitor_concept.py` before editing the organization model. Check the user and organization fields, local lifecycle, reciprocal links and descriptions distinguishing current membership from the proposed access rules. Remove a proposed-policy label in isolation to demonstrate the failure.
- [ ] T015 [P] [US1] Update `specs/059-maxitor-concept/model/domains/organization/organization_core_entity.py`. Keep `id`, `name`, stable `code`, `users` 0..* and `boundaries` 0..* with required reciprocal organization links. Explain isolation, the active administrator invariant and the limits of this four-domain summary.
- [ ] T016 [P] [US1] Update `specs/059-maxitor-concept/model/domains/organization/user_core_entity.py`. “At most one user per account and organization.” Explain the account's one or more sign-ins, omit login `email`, and keep `name`, optional `job_title`, `is_admin` and `status` local. Preserve active ↔ blocked and the declared terminal state without suggesting a shipped removal action. Label the proposed ownership and grant collections separately from current membership.
- [ ] T017 [P] [US1] Update `specs/059-maxitor-concept/model/domains/organization/boundary_core_entity.py` to distinguish current user associations from proposed `description`, `is_open`, `owner` 0..1 ↔ `owned_boundaries` 0..* and `granted_users` 0..* ↔ `granted_boundaries` 0..*. Explain same-organization active membership, explicit closed access, owner management and administrator recovery without automatic entry. Align reciprocal descriptions with T016.
- [ ] T018 [US1] Run the membership selection, review US1 (1–4) from `specs/098-maxitor-concept/quickstart.md` and regenerate `specs/059-maxitor-concept/model/graph.json`. Check that a block affects just one membership and that no business plugin or second client boundary supplies access.

**Checkpoint** · The organization portion can be reviewed on its own. The function, stage and user references are available for the remaining stories.

## Phase 3 · User Story 2 · Distinguish a system's purpose from its dependencies (P1)

**Goal** · Identify the funder or integration lead, selected beneficiaries and sole owner of each container, then follow consumers through interfaces. Keep each graph source independent.

**Independent test** · Use the [portal, platform, Payments and bank](data-model.md#worked-example) without Story Map. Repeat invalid references with a second boundary that uses the same names. Work through all eleven US2 scenarios.

- [ ] T019 [US2] Add landscape checks in `tests/scripts/test_maxitor_concept.py` for the two different role fields with the same target, both specialization codes, shared identity and timestamps, sole ownership, reciprocal interface links and five optional source fields. Assert both directions of local reciprocal edges and the contract's field names, targets, relation kinds, cardinality, optionality and inverse flags. Detect the retired links, a reverse provider collection and a direct system dependency. Demonstrate a missing role and a second ownership link separately.
- [ ] T020 [P] [US2] Update `specs/059-maxitor-concept/model/domains/landscape/software_system_core_entity.py`. Keep name, description, required boundary and the `kind` specialization. Give the head `responsible_function` → `BusinessAreaCoreEntity` 1 for funding or integration and `served_functions` → `BusinessAreaCoreEntity` 0..*, both one-way in that boundary. “Distinct explicitly selected functions in the same boundary. Each function can be served by many systems. This set alone determines business grouping in Backbone order.” The responsible function can also be selected. Keep an empty selection ungrouped. Add `containers` as a composition of zero or more containers with inverse `software_system`.
- [ ] T021 [P] [US2] Update `specs/059-maxitor-concept/model/domains/landscape/digital_product_spec_entity.py` and `specs/059-maxitor-concept/model/domains/landscape/external_system_spec_entity.py`. Retain the classified `software_system` generalizations for `digital_product` and `external_system`. “Each specialization shares its head's identity. Keep shared timestamps on the head.” Remove variant `containers` and `container` fields. Preserve the product's optional personal `owner`. “A product can start empty. An external system must have exactly one entry container.” Describe the [deletion rules](data-model.md#software-system-deletion) for each variant, including the distinction between owned containers and consumed interfaces.
- [ ] T022 [P] [US2] In `specs/059-maxitor-concept/model/domains/landscape/container_core_entity.py` replace `business_area`, `digital_products` and `external_system` with one required `software_system` reciprocal to `containers`. Preserve name, description, technical kind and one-way `boundary` 1 matching the system. “Optional person for an internal container. An external entry point has no internal personal owner.” Retain `published_interfaces` as a composition and `used_interfaces` as an association, both 0..*.
- [ ] T023 [P] [US2] In `specs/059-maxitor-concept/model/domains/landscape/interface_core_entity.py` keep `publisher` 1 ↔ `published_interfaces` 0..* and `consumers` 0..* ↔ `used_interfaces` 0..*. “Interfaces belong to one publishing container. Keep interface name, description and protocol.” Consumers are other containers in the same boundary. Describe system dependencies through this path without transferring ownership.
- [ ] T024 [US2] In `specs/059-maxitor-concept/model/domains/landscape/container_core_entity.py` replace the old history and live fields. Keep `repository_url`, `repository_branch`, `repository_graph_path`, `graph_url` and `service_url` optional. Describe the branch and relative file as repository details. Clear both on removal or replacement. For a replacement, accept only values explicitly supplied for the new project. “A project can be recorded alone. History requires all three to resolve unambiguously.” Distinguish a graph file or live endpoint from the running service. Omit credentials, including fragment keys.
- [ ] T025 [US2] Check US2 (1, 2, 6, 9–11) in `specs/098-maxitor-concept/quickstart.md` against the model.
  - For both kinds reject zero, two and cross-boundary owners or responsible functions. Reject a beneficiary from the other boundary and zero or two bank entries. Trace Ivan's retained Finance assignment after access loss, the empty portal under Sales and Customer Support before and after Finance takes over, one platform Authorization container with two consumers, and the bank integration. Removing a product's last container leaves its business references intact.
  - Check funding, integration responsibility and a single served function as independent deletion blockers. For US2 (10) test the portal alone and then with other consumers. Verify refusal leaves all links intact and only the last release clears the block.
  - For US2 (2, 9), try deleting the portal with Booking and no stories. Reject a transfer across boundaries. Transfer Booking to Payments in the same boundary and verify identity, interface use and both products' business references. Check the alternative of separately deleting an eligible container. An incoming story or protected reference must still block deletion of an empty product. Once clear, deleting the portal leaves platform Authorization intact.
  - Check the bank and entry point as a pair. Refuse individual deletion and test a dependency on each side separately. Verify that neither record changes on refusal and that both can be removed together when clear.
- [ ] T026 [US2] Check US2 (3–5, 7–8) against `specs/098-maxitor-concept/data-model.md`. Cover both kinds × eight destination subsets, all three legacy names, ambiguous and credential-bearing links, and both GitHub and GitLab. Vary files on one branch, omit branch or file, then share a file across two containers.
  - Follow the [repository changes](data-model.md#repository-changes) for removal and replacement. Try no new details, just one detail and both in the same edit. Even when the old path exists in the new project, verify that omitted values stay empty. Preserve prior history, the live graph, the service and the other container.
  - Trace repository 2.0 and live 1.8 separately. Unlink each source in turn and check that only that binding's history changes.
  - Run the landscape selection and regenerate `specs/059-maxitor-concept/model/graph.json`.

**Checkpoint** · A reader can answer who funds, who benefits, who owns and who consumes without inferring any answer from a source URL or a story.

## Phase 4 · User Story 3 · Trace ownership in the Maxitor diagram (P2)

**Goal** · Verify that the actual export reaches the existing viewer with every entity, storage assignment and named role intact.

**Independent test** · Open the saved concept alone. Switch between Logical and Physical, trace the bank to Finance through its system, and follow a stage, a story and a step. A missing relationship or contradictory example must fail review even when the file opens.

- [ ] T027 [US3] Add projection checks in `tests/scripts/test_maxitor_concept.py`. Compare two isolated exports with the standard writer's canonical representation and validate the pinned revision against `packages/open-gnomon-protocol/graph/2.0.json`. Check the [graph contract](contracts/concept-graph.md#observable-graph) for unique IDs, resolved ends, exactly one domain and one matching resource per entity, complete specialization coverage, descriptions and preserved lifecycle transitions. Reject an incorrect resource even when total counts agree.
- [ ] T028 [P] [US3] Extend `tests/scripts/test_maxitor_concept.py` with the real `ListEntitiesAction` on in-memory DuckDB. Query all four domains without neighbors, assert `storage_known`, four resources and each expected `resource_ids` list. Inspect request-wide relations. Query Landscape with one-hop neighbors and check both distinct `source_field` values, null `target_field` and `target_cardinality` of `one` and `zero_many` respectively. Drop just the second edge in the test input to prove detection.
- [ ] T029 [P] [US3] Follow the [local ERD walkthrough](quickstart.md#inspect-the-saved-graph-in-maxitor) using `specs/059-maxitor-concept/model/graph.json`. Match all four logical and four physical groups to the ownership table, inspect a dictionary and both variants, trace both business roles and check access labels. Record the actual domain IDs, revision, observed groups and any discrepancies for the documentation pass.
- [ ] T030 [US3] Verify the stage, reciprocal story and one-way plan step against `specs/098-maxitor-concept/contracts/concept-graph.md`. Use the examples to confirm one map across two product views, multiple systems serving one function and a boundary without plugins. Check the reference example with a stage as the only remaining use of a function. Moving or deleting that stage when permitted clears its protection. Distinguish declared multiplicity from the inferred reverse marker. Identify outdated statements in `specs/059-maxitor-concept/data-model.md` for T032.
- [ ] T031 [US3] Run the projection selection in `tests/scripts/test_maxitor_concept.py`. Resolve model or projection discrepancies and finish any graph change with the standard writer. Reinspect affected traces if the graph changed. Close the local checks with no unexplained differences before phase 5. Leave the repository-wide run in `scripts/check_run.py` to CI.

**Checkpoint** · The generated graph passes the protocol and projection checks. Its named relationships are visible in the existing ERD. The outstanding page updates are identified.

## Phase 5 · Reconcile the shared documentation

**Goal** · Reproduce all 19 cases from the shared concept without this planning conversation.

- [ ] T032 [P] Update `specs/059-maxitor-concept/data-model.md` with T010's shipped-versus-proposed comparison, four ownership groups, current fields, multiplicities and examples. Replace the stage-only deletion condition for business functions with all four independent protections in FR-005 and the explicit steps to release them. Replace the story-only deletion rule for software systems with the product and external system checks in FR-006. Explain inferred reverse markers, the ID changes from T009 and independent binding history. Replace obsolete launch instructions and hard-coded paths with the standard build, local walkthrough and current exported domain links.
- [ ] T033 [P] Reconcile `specs/059-maxitor-concept/terms.md` with FR-001 and FR-002. Give Boundary one entry covering the C4 enterprise boundary. Describe the business function represented by `BusinessAreaCoreEntity` once. Distinguish function responsibility, system funding, service to a function, personal assignment and container ownership. Align the Deletion entry with FR-005 and FR-006. Cover two uses of one function, transfer before product deletion and joint removal of an external system and its entry point. Retain ordinary references to a customer's enterprise.
- [ ] T034 [P] Update `specs/059-maxitor-concept/ux.md` with expected behavior for two independent clients, owner recovery, vacancy versus lost access, grouping in Backbone order before containers or stories, changing the funder and tracing shared interfaces. Mark future interactions as proposed. Keep the existing screens unchanged.
- [ ] T035 [P] Align `specs/059-maxitor-concept/epics.md` with the scope of #16, #144, #22, #23, #26 and #84. Keep hosting and import separate from model work. Preserve the Story Map reference and keep delivery of #38 outside #72.
- [ ] T036 [P] Correct `specs/059-maxitor-concept/catalog-filling.md` with the portal, platform, payments and bank examples, invalid ownership cases and 16 valid destination combinations. Include independent repository and live versions, shared and different files on both providers, clearing repository details on removal or replacement, partial and complete replacements, and the mapping for `graph_history_url`, `live_graph_url` and `service_url`. Flag ambiguous or documentation-only destinations and leave unsupported values unset.
- [ ] T037 [P] Review `docs/plugins/core-api.md`, `docs/plugins/responsibilities.md`, `docs/plugins/tutorial/index.md` and `docs/plugins/tutorial/13-tests.md` against [#72](https://github.com/bystrovmaxim/gnomon/issues/72). Correct affected claims only. Keep planned features separate from available APIs and preserve the chapter assignments.
- [ ] T038 Align each adjacent local `*.ru_draft.md` with the five English pages in `specs/059-maxitor-concept/`. Check ignore status and exclude drafts from the diff. Follow the [scenario matrix](quickstart.md#review-the-examples) against the final pages, model and diagram. Verify all current domain links. Compare one deliberately outdated example, confirm it blocks review and restore it. Remove stale names, shared ownership and mandatory source claims from current guidance. Resolve every conflicting example before release.

**Checkpoint** · The five pages, domain table, generated graph and viewer give the same answers for all three stories.

## Phase 6 · Version and changelog

**Goal** · Identify the revised model in graph history and tell existing readers what to update.

- [ ] T039 Review the actual changed levels under `version.toml`. Bump the concept component in `specs/059-maxitor-concept/model/version.toml` from `0.4.0` to the planned `0.5.0`. Verify the release scope, phase evidence and exclusion of drafts, unrelated files and duplicate snapshots.
- [ ] T040 Finish with one dated, versioned article in `docs/CHANGELOG.md` describing the new model in plain English. Give a before-and-after example, identify removed fields, explain how to update old links, and point to the identifier mapping and runnable viewer instructions in `specs/059-maxitor-concept/data-model.md`.

**Checkpoint** · A reviewer can locate the new revision, follow the updated links and distinguish the concept from shipped features. After explicit publication authorization, run `bash scripts/check_before_pr.sh` on the clean pushed commit alongside CI. Apply the [merge checks](../../.specify/memory/constitution.md#merging) before any authorized merge.

## Dependencies and execution order

Arrows show the order within each phase. Parentheses group work on separate files. The next line starts after the previous checkpoint.

```text
1   Setup           T001 → T002 → (T003–T006) → T007 → T008 → T009
2   Foundation      (T010–T011) → (T012–T013)
    US1 · P1        → T014 → (T015–T017) → T018
3   US2 · P1        T019 → (T020–T023) → T024 → T025 → T026
4   US3 · P2        T027 → (T028–T029) → T030 → T031
5   Documentation   (T032–T037) → T038
6   Release         T039 → T040
```

US1 reads only Organization. US2 needs the common boundary, membership and Backbone declarations, and works without Story Map. US3 consumes the integrated graph from the first two stories. The five pages use the verified fields and identifiers. The release follows their reconciliation.

### Parallel examples

- **Setup** · T003–T006 read the same baseline and write separate domain or storage directories. Only T007 edits the assembly file.
- **US1** · T010 reads the core while T011 writes tests. T012 and T013 cover different domains. After T014, T015–T017 use the agreed field names in separate entity files. Check both ends together in T018.
- **US2** · After T019, T020–T023 edit the head, variants, container and interface separately. T024 waits for the container edit. Resolve forward references and validate integrated behavior together.
- **US3** · After T027, T028 adds the in-memory projection test while T029 reads the existing phase 3 graph in Maxitor. T031 reconciles both results.
- **Documentation** · T032–T037 own disjoint pages. T038 reviews them together and updates the local drafts.

## Acceptance coverage

Use the numbered scenarios in the [specification](spec.md#user-scenarios--testing). The final comparison in T038 covers every row.

| Requirement | Story and scenarios | Tasks | Observable outcome |
| --- | --- | --- | --- |
| FR-001 | US1 (2–3) | T002, T003, T015, T017, T033 | One flat Boundary per area of work with a single organizational owner and a clear C4 meaning. |
| FR-002 | US1 (2), US3 (4) | T002–T005, T009, T032–T036 | Current names agree in model, diagram and pages. |
| FR-003 | US1 (1) | T010, T014–T016, T018, T032 | One account can have separate memberships. Blocking stays local. |
| FR-004 | US1 (2–4) | T014–T018, T029, T032, T034 | Readers distinguish shipped membership, proposed grants and recovery. |
| FR-005 | US2 (1, 6, 10), US3 (2, 4) | T011, T012, T025, T030, T032–T034, T036 | Positions are nonnegative. Assignment survives access loss. Every reference independently blocks function deletion until released. |
| FR-006 | US2 (2, 9–11), US3 (1) | T019–T023, T025, T028, T032–T036 | One responsible function, independent groups, sole ownership, interface use and deletion checks for both kinds. |
| FR-007 | US2 (3, 7) | T019, T024, T026, T036 | All destination combinations preserve identity and exclude credentials. |
| FR-008 | US2 (4, 7–8) | T024, T026, T032, T036 | The catalog preserves independent binding histories for both providers. Old branch and file values never carry over to another project. |
| FR-009 | US2 (5) | T024, T026, T036 | Verified destinations survive the old-field mapping. Ambiguity stays explicit. |
| FR-010 | US3 (1–2) | T001–T009, T011, T019, T027–T029 | One domain and one resource per concept entity. Only consumers refer across owners. |
| FR-011 | US3 (2–3) | T005, T011, T013, T030, T035 | One stage type and one shared map in the complete example. No plugin prerequisite for a boundary. |
| FR-012 | US3 (1–4) | T007–T009, T018, T026–T040 | Reproducible graph, usable viewer links and consistent published guidance. |
| SC-001 | US1 (1–4) | T010, T014–T018, T032, T034 | Classify all four cases and identify who may enter. |
| SC-002 | US2 (1–3, 6, 9, 11) | T011, T012, T019–T026, T032, T033, T036 | Verify position limits, 16 link combinations, invalid owners and functions, and deletion with and without blockers for both kinds. |
| SC-003 | US2 (4–5, 7–8) | T024, T026, T036 | Distinguish files, shared and replaced bindings, both versions and unresolved sources. |
| SC-004 | US3 (1–3) | T011, T013, T027–T031 | Four logical and physical groups with complete membership and one stage type. |
| SC-005 | US2 (9–10), US3 (2, 4) | T020–T025, T028–T030, T032–T038 | Trace one platform service, two consumers, the bank, unchanged portal groups and independent deletion blockers. |

## Implementation strategy

1. **First reviewable increment** · Complete setup, the shared foundation and US1 through T018. Walk all four access examples using the graph and the current core as references.
2. **Business model** · Add US2. Review the portal first without containers, then connect it to the platform. Verify the bank and both graph sources separately.
3. **Integrated review** · Complete US3 against the saved artifact. Resolve mismatches, finish documentation and prepare one versioned release for the complete issue.
