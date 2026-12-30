# Feature Specification · Maxitor boundaries, business functions and containers

**Feature Branch** `feature/issue-64-maxitor-concept`

**Created** 2026-12-30

**Status** Draft

**Input** [Issue #64](https://github.com/bystrovmaxim/gnomon/issues/64) · Step 17 of [#72](https://github.com/bystrovmaxim/gnomon/issues/72) · [Maxitor concept, spec 059](../059-maxitor-concept/data-model.md)

A studio works with two clients in one organization. Each client has a separate boundary. In one boundary, the customer portal uses the platform's authorization service. An architect can tell which product owns that service, who funds each product and which business functions each product supports, even before anyone adds links to code, diagrams or running services.

This issue reconciles the shared concept, its diagram and the guidance for future plugin authors. The [saved graph](../059-maxitor-concept/model/graph.json) at `fe0b05ed` already assigns its 17 entities to four domains and four storage groups. It already contains one story map stage type. The [catalog guide](../059-maxitor-concept/catalog-filling.md) still requires a link at registration, and the concept mixes existing organization membership with proposed boundary permissions.

## Clarifications

### Session 2026-12-30

- Q: What happens when the person responsible for a business function loses access to its boundary? → A: Access ends immediately. Keep the assignment and its history. Show authorized readers that the person has lost access until access is restored or the assignment changes.
- Q: Can one container have both a repository graph and a live graph from the running service? → A: Yes. The branch and graph file path belong to the repository. The live graph has its own address. The two sources may report different versions.
- Q: May two containers in the same boundary use the same graph file on the same branch of one repository? → A: Yes. Each container retains its own identity, relationships and history of source changes. Changing or removing one container's link leaves the other intact.
- Q: How do products and external systems relate to business functions and shared services? → A: Record funding or integration responsibility and the functions served on the software system. Each container belongs to exactly one system and has no direct business function assignment. Other systems may use its interfaces without acquiring ownership.
- Q: How many business functions fund a digital product or take responsibility for an external integration? → A: Exactly one per system. Each digital product has one funding function. Each external system has one function responsible for its integration. The functions that benefit are selected separately.

## User Scenarios & Testing

### User Story 1 - Understand who can work inside a boundary (Priority P1)

An organization administrator reads the concept to understand what a person can do today and how access to separate client projects will work.

**Why this priority** Every later application relies on the same distinction between a person's identity, membership of an organization and access to a boundary.

**Independent Test** Follow one person who belongs to two organizations. Give the first organization two client boundaries and leave all business plugins uninstalled. Use the concept and diagram to explain each right and whether the core already provides it.

**Acceptance Scenarios**

1. **Given** one account with multiple ways to sign in, **When** its user is blocked in one organization, **Then** the model shows that the other organization's membership is unaffected and gives no access back into the first.
2. **Given** two separate client projects in one organization, **When** a reader identifies their boundaries, **Then** each belongs to that organization, neither inherits access from the other and both can exist before any business plugin is installed.
3. **Given** an active member with no explicit grant, **When** the reader compares an open and a closed boundary under the proposed rules, **Then** the member can enter only the open one. The diagram and accompanying text distinguish this proposal from the core's existing links between people and boundaries.
4. **Given** a closed boundary with no active owner, **When** a reader checks who can restore responsibility, **Then** the administrator's proposed recovery role is clear and does not imply automatic access to the contents.

---

### User Story 2 - Distinguish a system's purpose from its dependencies (Priority P1)

A business lead identifies the one function that funds each product or takes responsibility for each external integration. The lead separately selects the functions each system serves. An architect assigns each container to its system and follows the interfaces that other systems use.

**Why this priority** Many products can use one platform service. Its consumers need to remain discoverable under the functions they actually support.

**Independent Test** Use a customer portal, a platform and an external bank in one boundary, plus a second boundary with the same function names. Trace ownership, interface use and business relationships without Story Map. Vary the three optional container links independently.

**Acceptance Scenarios**

1. **Given** two functions at positions 0 and 1 in the same boundary, **When** a responsible person is appointed, replaced or cleared, **Then** each function keeps its identity, position and boundary. Responsibility alone gives no access. A negative position is invalid.
2. **Given** a payments product and an external bank in the same boundary, **When** a reader checks the payments service and the bank's entry point, **Then** each belongs to its respective system, even with no source links. A container with no system, two systems or a system in another boundary fails the catalog rules. Payments cannot be deleted while it owns the payment service. The bank and its entry point can only be deleted together, after checks on both succeed.
3. **Given** either kind of container, **When** the repository, graph and running service links are added or cleared in any combination, **Then** the same container and its owning system remain identifiable. No link implies another. A destination with embedded credentials fails the catalog rules.
4. **Given** two containers using different graph files in one GitHub or GitLab repository, **When** a reader checks which graph history each could use, **Then** the branch and file identify the source for each container, even when both files are on the same branch. If either detail is unknown, the container remains valid and its history source is unresolved. Switching to another repository clears the old branch and path, even if the new project has a file at the same location.
5. **Given** an old graph file link, a live graph address and a link to service documentation, **When** the reader applies the mapping, **Then** the first two identify graph sources and the third supplies no verified running service.
6. **Given** Ivan is responsible for Finance and remains an active member of the organization, **When** he loses access to its boundary, **Then** he immediately loses access to the contents. An authorized lead still sees Ivan assigned to Finance, can tell he lacks access and can trace his assignment history. Finance still funds the payments product and remains responsible for the bank integration.
7. **Given** the payments service has version 2.0 in the repository and reports version 1.8 through its live graph, **When** a reader traces both sources, **Then** they can identify which version comes from each source for the same container. Removing either source leaves the other intact.
8. **Given** two distinct containers in one boundary point to the same graph file on the same repository branch, **When** the first container's repository link is removed, **Then** both keep their identities, owning systems and other links. The first loses its current branch and path and retains its previous binding in history. The second keeps its source and its history unchanged.
9. **Given** the platform owns the authorization container, **When** the customer portal and the payments product use its interface, **Then** the model shows one platform container and two consumers. Neither consumer gains ownership or inherits the platform's business functions. If the portal transfers its last container to another product in the same boundary, the container keeps its interface use. The empty portal can be deleted once all incoming references to it have been cleared. Authorization remains on the platform.
10. **Given** Sales funds the portal and the portal automates Sales and Customer Support, **When** a reader groups systems before the portal has any containers or stories, **Then** the same portal appears under both functions. Replacing Sales with Finance as the sole funding function leaves both groups unchanged. Backbone still refuses to delete Sales because the portal serves it. If that is the last reference, explicitly removing Sales from the selection and releasing its protection clears the deletion block.
11. **Given** a digital product and an external system, **When** a reviewer checks who funds the product and who is responsible for the integration, **Then** each system needs exactly one function from its own boundary for that role. Both examples fail with no function, two functions or a function from another boundary, regardless of how many functions benefit.

---

### User Story 3 - Trace ownership in the Maxitor diagram (Priority P2)

A plugin author opens the concept's entity relationship diagram (ERD) in Maxitor and follows a container through its system to the relevant business functions and boundary. The author can also locate the future Story Map references without introducing a dependency on that plugin.

**Why this priority** The diagram is the shared reference for deciding which part of Maxitor owns a record and which parts only refer to it.

**Independent Test** Open the rebuilt concept in the existing viewer. Compare its four contours and the graph's storage assignments with the domain table. Trace a bank integration, a story and a plan step in both the diagram and the documentation.

**Acceptance Scenarios**

1. **Given** the rebuilt graph, **When** the author inspects each entity, **Then** it belongs to one named domain and one matching storage group. Every container leads to one system. The system points to Backbone functions in its boundary. No container points directly to a business function, and Backbone has no reverse collection of systems.
2. **Given** the Story Map reference, **When** the author follows a stage, **Then** its type appears once under Story Map. It points to its function and optional responsible user. A stage and its stories refer to each other, and a plan step points to a Landscape container in one direction.
3. **Given** the same boundary viewed through two products, **When** the reader checks the complete reference model, **Then** both views share one map. The core can still describe that boundary with no map installed.
4. **Given** an outdated example or a conflicting ownership link, **When** the diagram is compared with the concept pages, **Then** the discrepancy prevents acceptance even if the diagram opens successfully.

### Edge Cases

- A function can fund or benefit from a system while its responsible person is unassigned. A change of person leaves these relationships intact.
- A digital product can start with no containers. If no functions served have been selected, the system has no business grouping yet. Funding, integration responsibility and interface use cannot fill that gap.
- A repository may have no graph. A live graph may be available without a repository. A service address alone establishes neither a graph nor version history. A repository version alone cannot establish what is running.
- An old link may point to a provider's documentation or contain incomplete source details. Preserve only the meaning supported by the destination. Never guess a branch, a file or a running service.
- A boundary that describes a team within a larger company remains independent of any boundary drawn for the company.

## Requirements

### Functional Requirements

- **FR-001** The concept MUST use one term, **Boundary**, for the area a team chooses to work on. It may cover a company, division, process, product or team. Each boundary belongs to one organization, has no type or parent and confers no rights in another boundary. The dictionary MUST explain that this is the enterprise boundary on a C4 System Landscape diagram.
- **FR-002** The model and examples MUST consistently apply the renames `EnterpriseCoreEntity` → `BoundaryCoreEntity`, `enterprises` → `boundaries`, `granted_enterprises` → `granted_boundaries` and `enterprise` → `boundary`. The last applies to systems, containers, initiatives and maps. Ordinary uses of “enterprise” for a customer's company and historical name mappings remain valid.
- **FR-003** The concept MUST compare its organization model with the [shipped core](../../packages/maxitor/maxitor-core/maxitor/core/entities.py). An account has one or more sign-ins and at most one user per organization. Membership, administrator status and blocking are local to that organization. The concept MUST identify which details it omits and preserve the core as the authority for identity and access.
- **FR-004** The graph descriptions and concept pages MUST distinguish existing boundary identity, organization and user associations from the proposed owner, open access and explicit grants in [#16](https://github.com/bystrovmaxim/gnomon/issues/16). Only active members of the same organization qualify. Explicit grants apply to closed boundaries. The owner manages grants. If there is no active owner, an administrator can manage grants and appoint an owner. Administration alone never confers access to closed content.
- **FR-005** Backbone MUST own each ordered business function, its name, its nonnegative integer position in exactly one boundary and its optional responsible user from the same organization. Assignment MUST leave access rights unchanged. Revoking boundary access MUST take effect immediately and preserve the function assignment and its history. While the assigned user lacks access, the concept MUST distinguish this situation from a vacant position for readers authorized to see the function.
  - Backbone MUST refuse to delete a business function while any protected reference remains. Each funding role, integration responsibility, selection as a function served and Story Map stage protects it independently. This also applies when one system uses the same function in two roles.
  - A refused deletion MUST leave the function and all links unchanged. An authorized user must resolve each use in the consuming plugin. Retained records need a replacement for every mandatory link. Optional links can be explicitly removed. Deletion becomes possible only after the last protection is released.
- **FR-006** Landscape MUST own software systems, containers and interfaces. Each system belongs to one boundary.
  - Each container MUST belong to exactly one software system in the same boundary, either a digital product or an external system. A product can own zero or more containers. An external system has one entry container. A container MUST have no direct business function assignment.
  - Each digital product MUST have exactly one funding business function. Each external system MUST have exactly one business function responsible for its integration. In both cases the function MUST belong to the system's boundary in Backbone.
  - Each system MUST allow an explicit selection of zero or more Backbone functions it automates or serves in that boundary. These choices determine business grouping independently of funding, integration responsibility, container ownership and Story Map.
  - Any number of other systems in the boundary MAY use a container through its published interfaces. Such use MUST preserve the container's sole owning system and each system's own business relationships.
  - Landscape MUST refuse to delete a digital product while it owns any container or has any blocking incoming reference, including a story or protected reference. Each owned container MUST first be explicitly transferred to another product in the same boundary or deleted separately after its own dependency checks. Using another system's interface creates no ownership or deletion block for the consumer.
  - An external system and its sole entry container MUST be deleted together only after dependency checks pass for both. Deletion of either alone MUST be refused. A refusal MUST leave all records and relationships unchanged.
- **FR-007** The catalog rules MUST allow each container to have any subset of three independent destinations. A repository identifies code on GitHub or GitLab, a graph address identifies a graph file or endpoint, and a running service link opens the service. A container MUST support a repository graph and a separately addressed live graph at the same time. Each source can be changed or removed independently. Destinations MUST contain no credentials.
- **FR-008** The branch and graph file path belong to the repository link. The concept MUST require all three details before attributing repository history to a container. A separate live graph address is optional for history. The examples MUST distinguish separate graph files in one repository and show how missing information limits only the history claim. The model MUST allow multiple containers in one boundary to share the same repository, branch and graph file. Each MUST retain its own identity, relationships and history of source changes.
  - Removing a repository MUST clear its current branch and graph path. When switching to another repository, the catalog MUST keep only details explicitly supplied for that project in the same edit. Any omitted detail stays unset. Both changes MUST preserve prior binding history, the independent graph and service links, and other containers' bindings.
- **FR-009** The concept MUST map all three old link names to their meanings. `graph_history_url` can supply repository, branch and graph file details when known. `live_graph_url` identifies a graph when it locates graph data. `service_url` identifies a running service when it opens one. When both graph sources are present, the mapping MUST preserve both. The mapping MUST flag ambiguous destinations and leave unsupported values unset.
- **FR-010** The model and graph MUST assign every concept entity, including specializations and enumerations, to one domain and its corresponding storage group in the table below. Each cross-package relationship MUST point from the consumer to the owner, with no reverse collection or assumption that the packages can read one another's stored data directly.
- **FR-011** Story Map MUST remain a reference contour. Its complete model has one map per boundary across all product views. Its single stage type, `StoryMapStageCoreEntity`, refers to a function and an optional responsible user. Stage and story point to each other within Story Map. Each plan step points to a Landscape container. A boundary MUST stand on its own before any plugin installation.
- **FR-012** The [concept model](../059-maxitor-concept/model/enterprise_model.py), rebuilt graph, ERD, domain table, [terms](../059-maxitor-concept/terms.md), [UX](../059-maxitor-concept/ux.md), [epics](../059-maxitor-concept/epics.md) and [catalog examples](../059-maxitor-concept/catalog-filling.md) MUST agree on the rules they describe. The rebuilt graph MUST conform to the [published protocol](../../packages/open-gnomon-protocol/README.md) for the revision produced by the pinned tools and open in Maxitor with all four ownership contours.

### Key Entities

| Domain | Storage group | What it owns in this concept |
| --- | --- | --- |
| `OrganizationDomain` | `OrganizationStorage` | The organization, its users and its boundaries. Each user represents an account's membership here. |
| `BackboneDomain` | `BackboneStorage` | The ordered business functions of each boundary. A function is the business area represented by `BusinessAreaCoreEntity`. |
| `LandscapeDomain` | `LandscapeStorage` | Software systems, their kinds and specializations, one funding or integration responsibility per system, the functions served, the containers each system owns, container links and interfaces. |
| `StoryMapDomain` | `StoryMapStorage` | The reference map, stages, release slices, initiatives and their kinds, stories and plan steps. |

## Success Criteria

### Measurable Outcomes

- **SC-001** A reader can classify all four examples in Story 1 as existing behavior or planned access rules and identify who can enter each boundary. No example grants access across organizations or through assignment alone.
- **SC-002** Function positions 0 and 1 are valid and −1 is rejected. All eight link combinations work for each of the two container kinds with a valid owning system. Both kinds reject all three invalid ownership cases in Story 2. For each system type, the reviewer accepts one responsible function in the same boundary and rejects all three invalid assignments in scenario 11. In the revocation example, readers can still identify the person assigned to Finance and both of Finance's system responsibilities. A reviewer can show that one owned container and one incoming reference each block product deletion independently. After a valid transfer, the unreferenced empty product can be deleted. For the bank, a dependency on either the system or its entry point prevents removal of both.
- **SC-003** For both GitHub and GitLab a reviewer can distinguish two graph files in one repository, identify the relevant branch, and recognize an unresolved source. A repository change alone leaves the branch and path empty. Supplying both for the new project in the same edit identifies its source once resolved, without changing the live graph or service address. The mapping accounts for all three former link names without inventing a destination. In the two-source example, a reviewer can attribute version 2.0 to the repository and 1.8 to the live service and verify that each source can stand alone. In the shared-file example, both containers remain distinct after the first loses its link. The second keeps its link and only the first container's history records the removal.
- **SC-004** A reviewer can open the diagram, identify all four contours and match every entity to exactly one owner and one storage group. There is one stage type in Story Map, no reverse references across packages and no duplicate map per product.
- **SC-005** The diagram and examples agree on one authorization container, one owning platform and two consumers. Readers can trace the bank entry point to Finance through the external system. They can place the portal under exactly the two functions it serves before and after a funding change, without Story Map. A reviewer can show that each of the four uses in FR-005 blocks deletion on its own and that releasing one of two uses by the same system leaves the other protected. The reviewed materials agree on access, ownership, business relationships and links and use Boundary as the sole term for the area of work.

## Assumptions

- The decision of 2026-12-30 in FR-006 supersedes the earlier requirement for a direct container sponsor in [#64](https://github.com/bystrovmaxim/gnomon/issues/64), [#23](https://github.com/bystrovmaxim/gnomon/issues/23) and step 19.1 of [#72](https://github.com/bystrovmaxim/gnomon/issues/72), and the shared ownership of containers in spec 059. Existing examples of products using another system's containers describe interface use.
- Spec 059 remains the shared concept. Its organization contour is a summary of the relevant core records. Accounts and sign-ins stay in the existing platform and can be explained without adding a fifth contour. Storage groups describe ownership in this model. The runtime storage contract belongs to [#12](https://github.com/bystrovmaxim/gnomon/issues/12).
- The diagram uses the existing Maxitor viewer and the graph format produced by the project's pinned model tools. The saved graph's current entity count is a baseline. Acceptance depends on complete ownership of the final set.
- This work changes the concept and its supporting material only. Boundary controls belong to [#16](https://github.com/bystrovmaxim/gnomon/issues/16), business functions to [#144](https://github.com/bystrovmaxim/gnomon/issues/144), Landscape to [#22](https://github.com/bystrovmaxim/gnomon/issues/22) and [#23](https://github.com/bystrovmaxim/gnomon/issues/23), and importing history to [#84](https://github.com/bystrovmaxim/gnomon/issues/84). The model distinguishes the two graph sources. Comparing their versions is outside this issue. No new screen, running plugin, data migration or server change is required here.
- [Story Map #38](https://github.com/bystrovmaxim/gnomon/issues/38) has its own delivery plan outside #72. The reference contour creates no prerequisite for deploying Maxitor.
