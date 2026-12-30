# Data model · Maxitor concept

[Specification](spec.md) · [Graph contract](contracts/concept-graph.md) · [Baseline model](../059-maxitor-concept/model/enterprise_model.py)

This is the target of the spec 059 revision. It describes the design that a reader opens in Maxitor. The [core's own entities](../../packages/maxitor/maxitor-core/maxitor/core/entities.py) remain authoritative for deployed behavior.

## Ownership

| Domain | Resource | Entities kept in this concept |
| --- | --- | --- |
| `OrganizationDomain` | `OrganizationStorage` | `OrganizationCoreEntity`, `UserCoreEntity`, `BoundaryCoreEntity` |
| `BackboneDomain` | `BackboneStorage` | `BusinessAreaCoreEntity` |
| `LandscapeDomain` | `LandscapeStorage` | `SoftwareSystemCoreEntity`, `SoftwareSystemKindEnumEntity`, `DigitalProductSpecEntity`, `ExternalSystemSpecEntity`, `ContainerCoreEntity`, `InterfaceCoreEntity` |
| `StoryMapDomain` | `StoryMapStorage` | `StoryMapCoreEntity`, `StoryMapStageCoreEntity`, `ReleaseSliceCoreEntity`, `InitiativeCoreEntity`, `InitiativeKindEnumEntity`, `UserStoryCoreEntity`, `PlanStepCoreEntity` |

Each entity declares its domain. Each storage stub declares its entities. The four resources describe ownership without opening a connection. A cross-domain field is a logical reference with `NoInverse()`. Only its consumer declares the reference. No direct read, shared transaction, foreign key or join between plugins follows from it.

Retain stable record identifiers, creation time and optional update time on core records. Each specialization shares its head's identity. Keep shared timestamps on the head. Describe every field, including optional and inverse fields. In this document `1` means required, `0..1` optional and `0..*` a collection that can be empty. An empty loaded collection is distinct from an unloaded relationship.

## Organization and access

| Subject | Shipped core | Representation in the four-domain concept |
| --- | --- | --- |
| Identity | An account owns one or more sign-ins and can participate in several organizations. | Explain this in the user description. Keep identity data with the platform. Omit the old user login `email` and avoid a second copy of the account. |
| Organization | An organization has a name, stable code, users, invitations and boundaries. | Keep `id`, `name`, `code`, `users` and `boundaries`. Document the omission of invitation policy, installations and unrelated platform records. |
| User | At most one user per account and organization. The user's name, job title, administrator flag and state are local. | `organization` 1 ↔ `users` 0..*, `name`, optional `job_title`, `is_admin` and `status`. Identify the platform account relationship in the description and comparison table. |
| Boundary | Existing identity, name, organization and associated users. | `organization` 1 ↔ `boundaries` 0..*. Explain the current `users` ↔ `boundaries` association in the graph description. Do not equate it with a closed-boundary grant. |
| Boundary design for [#16](https://github.com/bystrovmaxim/gnomon/issues/16) | The current membership association alone does not implement these rules. | Mark `description`, `is_open`, `owner` 0..1 ↔ `owned_boundaries` 0..* and `granted_users` 0..* ↔ `granted_boundaries` 0..* as proposed in the graph and the written model. |

A boundary can describe a company, division, process, product or team. It has no parent or kind. Use one dictionary entry, **Boundary**, including the C4 enterprise boundary meaning. Retain ordinary references to a customer's enterprise. Keep the existing name mapping in [FR-002](spec.md#functional-requirements).

Active users can enter an open boundary in their organization. Closed content requires an explicit grant. The active owner manages grants. If the owner is absent or blocked, an administrator can manage grants and appoint an owner. Administration alone never confers entry. Preserve the existing last-active-administrator rule. A user's active ↔ blocked transition affects only that organization. The declared terminal state `removed` has no shipped user operation.

## Backbone

A business function is one `BusinessAreaCoreEntity`. Keep `name`, nonnegative `position` within the boundary, `boundary` 1 and `owner` 0..1 pointing to an organization user. The integer position accepts 0 and rejects negative values. A person's assignment and a system's business relationships are independent.

| Event | Consequence |
| --- | --- |
| Assign, replace or clear the responsible user | Keep the function's identity, order, boundary and relationships. Leave grants unchanged. |
| The assigned person loses access | Access ends immediately. Preserve the assignment and its history. Authorized readers can tell the person lacks access. |
| Access returns while the same person is assigned | The assignment continues and the loss-of-access indication clears. |
| No person is assigned | Show a vacancy. The function can still fund a product, manage an integration or benefit from a system. |

This supersedes the blanket rule in spec 059 that an assigned person must always retain access to everything they own. The change concerns the person assigned to a business function. The boundary owner's access rules remain separate.

### Business function deletion

Backbone publishes `BusinessAreaCoreEntity` as a [protected target](../../docs/plugins/protected-references.md). Each consumer protects its own use through the existing SDK mechanism from [#140](https://github.com/bystrovmaxim/gnomon/issues/140). The model keeps its one-way links. Backbone needs no reverse collections or knowledge of individual plugins.

| Use that blocks deletion | Explicit change in the consuming plugin |
| --- | --- |
| Product funding · `responsible_function` | Assign another funding function in the same boundary. |
| External integration · `responsible_function` | Assign another function in that boundary to manage the integration. |
| Each selection in `served_functions` | Remove that selection from the system. Keep every other selection intact. |
| Each Story Map stage · `business_area` | Move the stage to another function in the same boundary or delete the stage if permitted. |

Backbone refuses deletion while any reservation or confirmed use remains. A refusal changes nothing. Replacing a mandatory link keeps the new target protected before releasing the old one. A pending release or a disconnected consumer cannot authorize deletion. The plugins will enforce this rule when implemented. Story Map remains optional.

For example, Sales funds the portal and the portal also serves Sales. Switching funding to Finance releases only the funding reference to Sales. Removing Sales from the portal's selection releases the second reference. In the [full example](#worked-example), Payments and the bank still serve Sales, so their references continue to block deletion.

## Landscape

### Systems and containers

Keep the `SoftwareSystemCoreEntity` head with `name`, `description`, `boundary` 1 and the existing `kind` specialization axis. The dictionary retains `digital_product` and `external_system`. Each variant refers back to the head through its classified `software_system` generalization. A digital product can also name a responsible person in `owner` 0..1. That person is distinct from a business function.

| Field | Target and multiplicity | Constraint |
| --- | --- | --- |
| `SoftwareSystemCoreEntity.responsible_function` | `BusinessAreaCoreEntity` 1, one way | Funds a digital product or takes responsibility for integrating an external system. Must be in the same boundary. |
| `SoftwareSystemCoreEntity.served_functions` | `BusinessAreaCoreEntity` 0..*, one way | Distinct explicitly selected functions in the same boundary. Each function can be served by many systems. This set alone determines business grouping in Backbone order. |
| `SoftwareSystemCoreEntity.containers` | `ContainerCoreEntity` 0..* ↔ `software_system` 1 | Each container has exactly one owning system. A product can start empty. An external system must have exactly one entry container. |
| `ContainerCoreEntity.boundary` | `BoundaryCoreEntity` 1, one way | Matches the owning system's boundary. A cross-boundary owner is invalid. |
| `ContainerCoreEntity.owner` | `UserCoreEntity` 0..1, one way | Optional person for an internal container. An external entry point has no internal personal owner. |
| `ContainerCoreEntity.published_interfaces` | `InterfaceCoreEntity` 0..* ↔ `publisher` 1 | Interfaces belong to one publishing container. Keep interface name, description and protocol. |
| `ContainerCoreEntity.used_interfaces` | `InterfaceCoreEntity` 0..* ↔ `consumers` 0..* | Consumers are other containers in the same boundary. An interface cannot make its publisher part of another system. |

Retire `ContainerCoreEntity.business_area`, `digital_products` and `external_system` and the old specialization fields `DigitalProductSpecEntity.containers` and `ExternalSystemSpecEntity.container`. A system's kind determines whether its containers are internal or external. Keep each container's name, description and technical kind. A boundary itself has no kind.

A responsible function can also be selected as a beneficiary. A funding change never rewrites the selected set. A system with an empty set is ungrouped. Product membership, interface use and story placement cannot fill in the set. Removal of a product's last container leaves its business references intact. The external entry point cannot disappear while its system remains.

### Software system deletion

An authorized user resolves dependencies before deleting a system. A refused attempt leaves all objects, interfaces and references intact. The composition describes ownership and never authorizes automatic deletion of a product's containers.

| Requested change | Rule |
| --- | --- |
| Delete a digital product | Require zero owned containers and no blocking incoming references to the product, including stories and protected references. Consuming another system's interface does not block the consumer's deletion. |
| Transfer an internal container | Move it explicitly to another digital product in the same boundary. Change the owner in one operation, keeping the container's identity, interfaces, existing links and history. Both products retain their own business relationships. |
| Delete an internal container | Check its own dependencies first, including plan steps, consumers of its published interfaces and protected references. Removing the last container leaves the product in place until explicitly deleted. |
| Delete an external system | Check the system and its entry container together. An incoming dependency on either blocks the pair. Delete both in one operation or keep both. The entry container cannot be deleted or transferred on its own. |

### Worked example

| System | Responsible function | Functions served | Containers it owns |
| --- | --- | --- | --- |
| Customer portal | Sales | Sales, Customer Support | Booking |
| Platform | IT | IT | Authorization |
| Payments | Finance | Sales, Finance | Payment service |
| Bank, external | Finance | Sales, Finance | Bank entry point |

Booking and Payment service consume an interface published by Authorization. Payment service also calls the bank entry point. Roll up dependencies from the consumer's system to the publisher's system. There is one Authorization container on the platform. The portal stays under Sales and Customer Support even if Finance takes over its funding. The assignment of Ivan to Finance can outlast his access to the boundary.

For example, the portal cannot be deleted while it owns Booking, even with no stories. Transfer Booking to Payments in the same boundary. Booking still consumes Authorization, which remains on the platform. A story referring to the portal still blocks deletion of the empty portal until the reference is resolved. Separately, Payment service's use of the bank interface blocks removal of the bank and its entry point.

### Container sources

A container has three optional destinations, giving eight combinations. Branch and file are optional details of the current repository. Both must be unset when there is no repository.

| Destination | Proposed fields | Interpretation |
| --- | --- | --- |
| Repository | `repository_url`, `repository_branch`, `repository_graph_path` | GitHub or GitLab project, branch and repository-relative file. A project can be recorded alone. History requires all three to resolve unambiguously. |
| Graph | `graph_url` | Independent graph file or live graph endpoint. It can coexist with the repository binding. |
| Running service | `service_url` | Opens the service. No automatic discovery of graph data or history by fetching this address. |

| Earlier field | Mapping of examples |
| --- | --- |
| `graph_history_url` | Extract only verified project, branch and file details. A known project with an ambiguous branch or path remains unresolved for history. |
| `live_graph_url` | Map a known graph file or graph endpoint to `graph_url`. A verified service address can populate the service destination only. |
| `service_url` | Retain a verified service address. Flag documentation-only links and leave the running service unset. |

Omit credentials, including fragment keys. Flag conflicts for review without storing secrets or overwriting another known source. The mappings describe concept examples. No production data conversion or network requests run here.

### Repository changes

| Edit | Current repository details | Repository history source |
| --- | --- | --- |
| Remove the repository | Clear `repository_url`, `repository_branch` and `repository_graph_path`. | None. Earlier bindings remain in history. |
| Switch projects | Set the new project. Start with an empty branch and path, then apply only values explicitly supplied for that project in this edit. | Unresolved until project, branch and file all resolve. |
| Edit only the graph or service address | Leave the repository, branch and path unchanged. | Unchanged. |

For example, switch the Payment service container from a GitHub project with `main` and `backend/graph.json` to a GitLab project. Supplying only `release` as the new branch leaves the path unset. Supplying `release` and `service/graph.json` together selects the new source once resolved. A matching file name in the new project never carries over a selection.

A change to one link keeps the other links, system membership and container identity. Two containers may share a project, branch and path. Removing or replacing one binding preserves previous revisions and changes only that container's binding history. A repository version is evidence of committed code. The running service may report a different version. The binding revision, permissions and import operations belong to [#26](https://github.com/bystrovmaxim/gnomon/issues/26) and [#84](https://github.com/bystrovmaxim/gnomon/issues/84).

## Story Map reference

- `StoryMapCoreEntity.boundary` is one way. The complete reference model has one map per boundary across all product views. A boundary can exist without any business plugin installed.
- `StoryMapStageCoreEntity` appears once. Its name and position are local to its function. The required `business_area` and optional `owner` point one way to Backbone and the organization user. `user_stories` 0..* ↔ `UserStoryCoreEntity.stage` 1 remains local and reciprocal.
- Preserve the map's ordered release slices with goal and optional target date. Keep initiatives with kind, author, boundary and lifecycle. Keep a story's content, position, state, optional owner, optional slice, optional initiative, optional software system and ordered plan steps. A step has a title, text, position, state and one one-way link to a Landscape container. Scope all of these relationships to the same boundary.
- Keep the existing initiative, story and plan step transitions and terminal states. No product grouping depends on these records. [#38](https://github.com/bystrovmaxim/gnomon/issues/38) owns Story Map delivery outside #72.
