# Research · Maxitor concept model

[Specification](spec.md) · [Plan](plan.md) · [Data model](data-model.md)

The baseline is `fe0b05ed`, concept version `0.4.0`, AOA revision `5036ae06`. The decisions in [the clarification session](spec.md#clarifications) govern the revised model. The design notes refer to that baseline and small in-memory experiments. The phase reviews below describe the rebuilt graph and its verification.

## 1. Describe the shipped core accurately

**Decision** Keep the four concept domains. Describe a user as a membership of a platform account in one organization. Show the planned boundary rules in the concept and label their status in graph descriptions and the comparison table.

**Evidence** The [core entities](../../packages/maxitor/maxitor-core/maxitor/core/entities.py) separate accounts, sign-ins and organization users. The original concept put a login email on the user and described grants and ownership as available. [#16](https://github.com/bystrovmaxim/gnomon/issues/16) owns that proposed policy.

**Alternative considered** Importing the complete core into the concept would register unrelated domains, expose fields unrelated to the business model and obscure the difference between design and delivery.

### Phase 2 comparison with the shipped core

| Subject | Evidence in the core | What the concept shows |
| --- | --- | --- |
| Account and membership | [An account](../../packages/maxitor/maxitor-core/maxitor/core/entities.py#L36) owns one or more sign-ins. [The organization schema](../../packages/maxitor/maxitor-core/maxitor/core/migrations/organization/0001_organization.sql#L60) enforces one user at most per organization and account. | Describe the account on the user. Keep sign-ins and login email in Platform. The user's name, [optional job title](../../packages/maxitor/maxitor-core/maxitor/core/migrations/organization/0005_job_title.sql), administrator role and state belong to that membership. |
| Organization | [The organization](../../packages/maxitor/maxitor-core/maxitor/core/entities.py#L189) has a stable unique address code. [User changes](../../packages/maxitor/maxitor-core/maxitor/core/actions/users.py#L149) call the [last administrator check](../../packages/maxitor/maxitor-core/maxitor/core/actions/users_flow.py#L63) under the organization lock. | Keep the code, members and boundaries. The last active administrator cannot be blocked or demoted. Omit invitations, invitation policy and installation history. |
| Boundary | [The two foreign keys](../../packages/maxitor/maxitor-core/maxitor/core/migrations/organization/0001_organization.sql#L165) require the same organization for the boundary and the user. [The current entities](../../packages/maxitor/maxitor-core/maxitor/core/entities.py#L393) associate users with boundaries. | Describe the existing association separately. Mark the description, open access, owner and explicit grants as proposals. An association on its own cannot establish a future grant. |

### Membership walkthrough

These four [US1 cases](spec.md#user-story-1---understand-who-can-work-inside-a-boundary-priority-p1) compare the graph with the core and the proposed rules. They require no changes to a running organization.

| Case | Result |
| --- | --- |
| 1. A member of Studio and Agency signs in by email or provider. Studio blocks that member. | **Shipped.** Both sign-ins reach the same account. The next request to Studio fails. Agency membership stays active and cannot restore access to Studio. |
| 2. Studio has two clients and no business plugins. | **Shipped structure.** Each boundary belongs to Studio. Neither needs a map, a function or a parent. **Proposed in #16.** A grant for one client gives no access to the other. |
| 3. Another active Studio member has no grants. | **Proposed in #16.** The member can enter the open client boundary. Entry to the closed one requires an explicit grant even when the member has a business assignment. |
| 4. The owner of the closed boundary is absent or blocked. | **Proposed in #16.** An active Studio administrator can manage grants and appoint an owner. Reading closed content still requires an explicit grant. |

## 2. Separate funding, value and use

**Decision** Put the mandatory responsible function and the independently selected functions served on the software system. Give each container a single owning system. Use the existing interface relationships for consumption. Trace a bank integration through its external system and authorization through its platform.

**Evidence** In 0.4.0 a container had a direct `business_area` and could belong to several products. The old interaction notes grouped systems by story placement. That left an empty product without a group. The [revised model](../059-maxitor-concept/data-model.md#landscape) and [interaction notes](../059-maxitor-concept/ux.md#backbone-and-landscape) use the explicit selection on the system. The revised [#64](https://github.com/bystrovmaxim/gnomon/issues/64), [#23](https://github.com/bystrovmaxim/gnomon/issues/23) and [roadmap](https://github.com/bystrovmaxim/gnomon/issues/72) agree on the new direction.

**Alternatives considered** Inferring groups from financing would move a product between groups when a budget changes. Shared ownership would cause every client of the platform to appear to own authorization. Requiring stories would block the first Landscape release.

## 3. Express these roles in AOA and in the ERD

**Decision** Use two named one-way associations to the same Backbone entity. Keep their meaning and cardinality in the field descriptions. Use a single local composition for system membership, with a reciprocal mandatory container link. State the external entry point constraint separately.

**Evidence** An isolated model probe using the pinned AOA coordinator retained both fields. The [producer](../../external/aoa/packages/aoa-action-machine/src/aoa/action_machine/graph/edge_identity.py) identifies entity relations by the originating field. An in-memory graph passed protocol validation and the real [ListEntitiesAction](../../packages/maxitor/maxitor-web/maxitor/web/model/diagrams/actions/list_entities_action.py) returned both `responsible_function → one` and `served_functions → zero_many`, with no target fields. The [viewer merge](../../packages/gnomon-graph-viewer/src/lib/mergeErdRelations.ts) keeps distinct labels.

**Limit** The existing ERD infers a source marker when the target has no inverse. In the probe, the reverse side of `served_functions` read as one. In the business model, several systems can serve the same function. The one-way map link similarly cannot prove uniqueness in reverse. State both rules in the link descriptions and the ERD reading guide. Verify the declared direction and test the reverse business constraints with examples. A change to generic rendering would need separate scope.

**Alternatives considered** An inverse in Backbone would introduce a dependency on Landscape. A new entity for a pure link would violate rule 19. The one-way links span separate conceptual stores, with no association table in this issue.

## 4. Keep graph sources independent

**Decision** Retain three destinations. Place the branch and relative graph path with the repository. Treat live data and the service address independently. Identify the container separately from the location of its code, even when two containers share a file.

**Evidence** The 0.4.0 examples required a link at registration and conflated a GitHub project with a graph file. The [revised catalog guide](../059-maxitor-concept/catalog-filling.md#container-sources) separates the destinations. [#26](https://github.com/bystrovmaxim/gnomon/issues/26) needs a stable container and source identity. [#84](https://github.com/bystrovmaxim/gnomon/issues/84) needs a resolved branch and file for import. The [mapping](data-model.md#container-sources) records exactly what can be carried forward.

**Alternatives considered** A single graph location loses the distinction between committed and running versions. A uniqueness rule on the file would make independent bindings impossible. Following a service address as a graph would invent a source.

## 5. Organize declarations and protect the graph

**Decision** Retain `enterprise_model.py` as the composition root. Move declarations into class-named files under their domains and a separate storage directory. Resolve postponed annotations after ordered imports. Register the existing exporter in [graph-builder.toml](../../graph-builder.toml) so [update-graphs.sh](../../update-graphs.sh) and the existing CI graph check cover it.

**Evidence** The [AOA bootstrap example](../../external/aoa/packages/aoa-action-machine/tests/support/complete_relationships/bootstrap.py) resolves cyclic annotations using an explicit type namespace. A split-module probe produced both function roles and reciprocal ownership with the container declared before the system. The module path participates in graph identifiers. Record any changed qualified names, refresh deep links and compare semantic edges by class and field across the move. Keep all older graph revisions intact.

The [baseline graph](https://github.com/bystrovmaxim/gnomon/blob/fe0b05eddb6030c7aba157b90194759b9b07b1f3/specs/059-maxitor-concept/model/graph.json) at `fe0b05ed` contains **17 entities, 4 domains, 4 resources, 141 nodes and 236 edges**. It passes the [published 2.0 schema](../../packages/open-gnomon-protocol/graph/2.0.json). The first registered build uses the [standard writer](../../packages/maxitor/tools/graph-builder/maxitor/graph_builder/writer.py) to sort keys and indent the document.

**Alternatives considered** Keeping every entity in one file conflicts with rules 16 and 54. Continuing to redirect stdout into the tracked graph bypasses rule 67 and the standard freshness check. Adding the design to a running Maxitor service would contaminate its graph.

### Phase 1 identifier mapping

On `feature/issue-64-maxitor-concept` with AOA `5036ae06`, the file split changed 136 node IDs and 234 edge IDs. The four domain views use these exact identifiers.

| Baseline domain ID | Domain ID after extraction |
| --- | --- |
| `enterprise_model.OrganizationDomain` | `domains.organization.organization_domain.OrganizationDomain` |
| `enterprise_model.BackboneDomain` | `domains.backbone.backbone_domain.BackboneDomain` |
| `enterprise_model.LandscapeDomain` | `domains.landscape.landscape_domain.LandscapeDomain` |
| `enterprise_model.StoryMapDomain` | `domains.story_map.story_map_domain.StoryMapDomain` |

For each entity in the [ownership table](data-model.md#ownership), `enterprise_model.<Class>` became `domains.<domain>.<snake_case_class>.<Class>`. The four resources moved to `storage.<snake_case_class>.<Class>`. Each lifecycle moved with its entity. Field and state suffixes are unchanged. For example, `enterprise_model.UserCoreEntity:status` became `domains.organization.user_core_entity.UserCoreEntity:status`.

The comparison matched 25 classes by unique node type and label, then checked all 43 relations by source class, field and target class. Replacing only the qualified class and lifecycle names in memory and sorting by ID yielded identical documents, including all 38 lifecycle transitions, record IDs and timestamps. A fresh export matched the saved graph. The other 11 registered graphs stayed unchanged.

## 6. Verify without provisioning applications

**Decision** Run isolated graph and example checks in `tests/scripts/`, then open the exact generated graph in the existing viewer. Use the model directory as a local static source. The old `design-preview` launch name is absent from the current launch configuration.

**Evidence** [Script tests](../../tests/scripts/test_graph_files.py) already validate saved graphs. [Resource listing tests](../../packages/maxitor/maxitor-web/tests/test_list_entities_resources.py) exercise the ERD action using in-memory DuckDB. [CI](../../.github/workflows/ci.yml) runs the full checks for paths outside docs and specs, including this change to tests and graph configuration.

**Model check** At the baseline revision, the declared minimum on [the function position](https://github.com/bystrovmaxim/gnomon/blob/fe0b05eddb6030c7aba157b90194759b9b07b1f3/specs/059-maxitor-concept/model/enterprise_model.py#L357) rejects −1 and accepts 0 and 1. Removing only `ge=0` in an isolated in-memory copy allowed all three values while producing the same graph document. Test this constraint on the model and use the graph for relationship assertions.

**Alternative considered** A screenshot alone could miss a reversed edge, a lost field or a second storage assignment. Runtime installation and database checks would exercise future plugins that are outside #64.


## Phase 3 review of the Landscape examples

The [worked example](data-model.md#worked-example) uses one boundary. A second client has functions and products with the same names but different identities. The graph checks establish the types and directions of the links. The following walkthrough checks the record-level decisions against the written contract. Future plugins will enforce those decisions.

| US2 cases | Example and result |
| --- | --- |
| 1, 6 | Appoint Ivan to Finance, revoke his access and restore it. The assignment and its history survive. While access is absent, authorized readers can see why Ivan is still named. Replace Ivan and then clear the role. Only the last change leaves a vacancy. None of these edits moves Finance, changes grants or reassigns Payments or the bank. |
| 2, 11 | For either kind, a container with zero or two systems, a system with zero or two responsible functions and a link to the second client's owner, funder or beneficiary all fail. One matching system and one matching responsible function pass. An empty portal is valid. The bank requires exactly one entry, so zero and two both fail. |
| 9 | Booking and Payment service consume Authorization on Platform. The portal still owns Booking even with no stories. A transfer to the second client fails. A transfer to Payments keeps Booking's identity, interfaces, history and both products' business roles. Alternatively delete Booking separately after clearing plan steps, interface consumers and other protections. Stories and protected references each still block the empty portal. Once clear, deleting it leaves Authorization on Platform. |
| 2, 9 | Payment service consumes the bank entry's interface. That use alone blocks removal of the pair. Independently a reference to the bank alone also blocks both. Removing or transferring the entry alone fails. With neither side referenced the bank and entry can be removed together. Each refusal preserves the entire example. |
| 10 | The empty portal appears under Sales and Customer Support in Backbone order even after funding moves from Sales to Finance. With only this portal, removing the Sales selection clears its last protection. Clearing both selections leaves it ungrouped. With Payments or the bank also serving Sales, each selection still protects Sales. Funding alone and integration responsibility alone each block deletion. A failed request releases nothing. |
| 3, 5 | Checked the five optional fields with the eight subsets of repository, graph and service for each kind on each provider. For legacy examples, keep only verified project details from `graph_history_url`, send a confirmed graph from `live_graph_url` to `graph_url`, and keep only a verified running service in `service_url`. Leave documentation addresses, ambiguous targets and credentials including fragment keys out of the corresponding destination. |
| 4, 7, 8 | On GitHub and GitLab, two paths on one branch identify distinct files. Two containers can also share the same file. Removing the first repository clears its branch and file only. Switching project with neither detail, just one detail or both retains only values supplied in the edit. Only the complete resolved triple gives history. A matching old path does not carry over. Repository 2.0 and live 1.8 each retain their own origin. Removing either preserves the other, the service, earlier revisions and the second container's binding. |


## Phase 4 ERD verification

The client at `7de22dbe` (Maxitor 4.29.0) displayed the saved concept from that commit with the [four exported domain IDs](#phase-1-identifier-mapping). The component still carried version 0.4.0 before the release step. The graph uses AOA `5036ae06` and protocol 2.0. Vite development mode served HTML at the layout worker URL in its dependency cache. The [built preview](quickstart.md#inspect-the-saved-graph-in-maxitor) loaded the bundled worker and completed the walkthrough.

| Logical group | Physical group | Tables with neighbors off |
| --- | --- | --- |
| OrganizationDomain | OrganizationStorage | 3 |
| BackboneDomain | BackboneStorage | 1 |
| LandscapeDomain | LandscapeStorage | 6 |
| StoryMapDomain | StoryMapStorage | 7 |

- Chromium showed all 17 tables on both axes with the expected resource per table. The Boundary card described existing associations. The `is_open` row identified the proposal in #16. The system dictionary and both variants appeared in Landscape. AOA supplies a synthetic identifier row on each closed dictionary. The declared codes are available in the graph.
- Landscape with one hop returned 11 tables. The response and diagram showed both paths from system to function. For a bank, follow the entry's `software_system` and then `responsible_function` to Finance. Payments also serves Finance. The inferred reverse marker on `served_functions` cannot limit a function to one system.
- The one stage type belongs to Story Map. Follow `business_area` to its function, `user_stories` and `stage` in both directions, then `plan_steps` to a step and `container` into Landscape. Two product views filter the same map. One map per boundary in the complete example is a business rule. The core can still have a boundary without plugins. If a stage is the last protected use of a function, moving it to a replacement in that boundary or deleting it when permitted releases the final protection.
- The phase 4 comparison identified outdated domain links, assumptions about map presence, membership fields, system roles, ownership, deletion checks and sources in the earlier spec 059 pages. The early mockup remains a historical reference.

## Phase 5 documentation review

The [scenario matrix](quickstart.md#review-the-examples) covers the four membership cases, eleven Landscape cases and four graph and Story Map cases. The [five concept pages](../059-maxitor-concept/data-model.md) now follow the same examples. The record-level decisions describe future plugins. The viewer checks exercise the existing Maxitor build.

- Compared each row of the field and ownership tables with the generated graph, including both dictionaries and the two system variants. Checked the diagram's entity pairs, local links and all eight destination subsets for each kind of container.
- Opened all five published local addresses in Chromium. The full view matched all 17 identifiers. With neighbors off, the four domain links showed exactly the 3, 1, 6 and 7 expected tables listed above.
- Substituted the old shared ownership example in a temporary copy of the glossary. It produced one conflict. The original passed. The five local Russian drafts remain ignored.
- Reviewed the [Core API](../../docs/plugins/core-api.md), [responsibilities](../../docs/plugins/responsibilities.md), [tutorial index](../../docs/plugins/tutorial/index.md) and [plugin tests](../../docs/plugins/tutorial/13-tests.md). This model introduces no plugin-facing calls or tutorial chapter. The tests here read the concept graph independently of plugin installations.
