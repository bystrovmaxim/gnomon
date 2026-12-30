# Maxitor concept model

[Terms](terms.md) · [Catalog examples](catalog-filling.md) · [Proposed interactions](ux.md) · [Delivery plan](epics.md) · [Open the diagram](#how-to-build-and-view-the-graph)

**Who owns Authorization?** In this example Platform owns it. Booking and Payment service call a published interface. To see who pays for the portal, follow its system to Sales. To see who benefits, read the portal's separate selection of Sales and Customer Support. These answers are available before the first story, code repository or deployment.

The [graph](model/graph.json) describes the design. The [core source](../../packages/maxitor/maxitor-core/maxitor/core/entities.py) describes available behavior. The [earlier mockup](mockup/index.html) illustrates navigation. Its assumptions about shared ownership, mandatory links and grouping by stories have been superseded.

## Domains

**Logical** groups entities by domain. **Physical** groups them by the resource that keeps them. Each row describes one part of the design. Organization lives in the core. Backbone and Landscape are planned plugins. Story Map is a reference for [#38](https://github.com/bystrovmaxim/gnomon/issues/38), outside the [#72 rollout](https://github.com/bystrovmaxim/gnomon/issues/72).

| Domain | Resource | Entities |
| --- | --- | --- |
| `OrganizationDomain` | `OrganizationStorage` | `OrganizationCoreEntity`, `UserCoreEntity`, `BoundaryCoreEntity` |
| `BackboneDomain` | `BackboneStorage` | `BusinessAreaCoreEntity` |
| `LandscapeDomain` | `LandscapeStorage` | `SoftwareSystemCoreEntity`, `SoftwareSystemKindEnumEntity`, `DigitalProductSpecEntity`, `ExternalSystemSpecEntity`, `ContainerCoreEntity`, `InterfaceCoreEntity` |
| `StoryMapDomain` | `StoryMapStorage` | `StoryMapCoreEntity`, `StoryMapStageCoreEntity`, `ReleaseSliceCoreEntity`, `InitiativeCoreEntity`, `InitiativeKindEnumEntity`, `UserStoryCoreEntity`, `PlanStepCoreEntity` |

The [assembly](model/enterprise_model.py) loads [declarations](model/domains) and resolves reciprocal links before loading [storage declarations](model/storage). Each consumer declares its own one-way reference to the provider. A plugin reads an authorized API and protects its use through the [SDK](../../docs/plugins/protected-references.md). Drawing a line grants no permission to read another store or add a foreign key across plugins.

## Entities and links

Read `1` as required, `0..1` as optional and `0..*` as a collection which may be empty. Loading an empty collection is different from leaving it unloaded. A composition identifies the owner of the record. Deletion has [additional checks](#editing-and-deletion).

```mermaid
erDiagram
    OrganizationCoreEntity ||--o{ UserCoreEntity : "users (composition)"
    OrganizationCoreEntity ||--o{ BoundaryCoreEntity : "boundaries (composition)"
    UserCoreEntity }o--o{ BoundaryCoreEntity : "granted_boundaries (proposed)"
    UserCoreEntity |o--o{ BoundaryCoreEntity : "owner (proposed)"
    BusinessAreaCoreEntity }o--|| BoundaryCoreEntity : "boundary (one-way)"
    BusinessAreaCoreEntity }o--o| UserCoreEntity : "owner (one-way)"
    SoftwareSystemCoreEntity }o--|| BoundaryCoreEntity : "boundary (one-way)"
    SoftwareSystemCoreEntity }o--|| BusinessAreaCoreEntity : "responsible_function (one-way)"
    SoftwareSystemCoreEntity }o--o{ BusinessAreaCoreEntity : "served_functions (one-way)"
    SoftwareSystemCoreEntity ||--o{ ContainerCoreEntity : "containers / software_system"
    ContainerCoreEntity }o--|| BoundaryCoreEntity : "boundary (one-way)"
    ContainerCoreEntity }o--o| UserCoreEntity : "owner (one-way)"
    SoftwareSystemKindEnumEntity {
        str code PK
        str display_name
    }
    SoftwareSystemCoreEntity ||--o| DigitalProductSpecEntity : "kind (specialization)"
    SoftwareSystemCoreEntity ||--o| ExternalSystemSpecEntity : "kind (specialization)"
    DigitalProductSpecEntity }o--o| UserCoreEntity : "owner (one-way)"
    ContainerCoreEntity ||--o{ InterfaceCoreEntity : "published_interfaces (composition)"
    ContainerCoreEntity }o--o{ InterfaceCoreEntity : "used_interfaces (association)"
    StoryMapCoreEntity |o--|| BoundaryCoreEntity : "boundary (one-way)"
    StoryMapStageCoreEntity }o--|| BusinessAreaCoreEntity : "business_area (one-way)"
    StoryMapStageCoreEntity }o--o| UserCoreEntity : "owner (one-way)"
    StoryMapCoreEntity ||--o{ ReleaseSliceCoreEntity : "release_slices (composition)"
    ReleaseSliceCoreEntity |o--o{ UserStoryCoreEntity : "release_slice"
    ReleaseSliceCoreEntity }o--o| UserCoreEntity : "owner (one-way)"
    InitiativeCoreEntity }o--|| BoundaryCoreEntity : "boundary (one-way)"
    InitiativeCoreEntity }o--|| InitiativeKindEnumEntity : "kind (one-way)"
    InitiativeCoreEntity }o--|| UserCoreEntity : "author (one-way)"
    InitiativeCoreEntity |o--o{ UserStoryCoreEntity : "initiative"
    UserStoryCoreEntity }o--|| StoryMapStageCoreEntity : "stage / user_stories"
    UserStoryCoreEntity }o--o| UserCoreEntity : "owner (one-way)"
    UserStoryCoreEntity }o--o| SoftwareSystemCoreEntity : "software_system (one-way)"
    UserStoryCoreEntity ||--o{ PlanStepCoreEntity : "plan_steps (composition)"
    PlanStepCoreEntity }o--|| ContainerCoreEntity : "container (one-way)"
```

Each core record has a stable `id`, `created_at` and optional `updated_at`. The two specializations share the head's identifier and timestamps. The field table omits these timestamps. AOA exports the specialization and generalization slots as fields with separate edges. `InitiativeCoreEntity.kind` appears twice because AOA exports both the field and the link to `InitiativeKindEnumEntity`. `SoftwareSystemKindEnumEntity` selects the system specialization. It has no separate association. The closed dictionaries use `code` for identity and `display_name` for readers. AOA supplies their display-only `id` rows in the ERD.

| Entity | Fields and specialization slots | Associations and compositions |
| --- | --- | --- |
| `OrganizationCoreEntity` | `code`, `id`, `name` | `boundaries`, `users` |
| `UserCoreEntity` | `id`, `is_admin`, `job_title`, `name`, `status` | `granted_boundaries`, `organization`, `owned_boundaries` |
| `BoundaryCoreEntity` | `description`, `id`, `is_open`, `name` | `granted_users`, `organization`, `owner` |
| `BusinessAreaCoreEntity` | `id`, `name`, `position` | `boundary`, `owner` |
| `SoftwareSystemCoreEntity` | `description`, `id`, `kind`, `name` | `boundary`, `containers`, `responsible_function`, `served_functions` |
| `SoftwareSystemKindEnumEntity` | `code`, `display_name` | — |
| `DigitalProductSpecEntity` | `id`, `software_system` | `owner` |
| `ExternalSystemSpecEntity` | `id`, `software_system` | — |
| `ContainerCoreEntity` | `description`, `graph_url`, `id`, `kind`, `name`, `repository_branch`, `repository_graph_path`, `repository_url`, `service_url` | `boundary`, `owner`, `published_interfaces`, `software_system`, `used_interfaces` |
| `InterfaceCoreEntity` | `description`, `id`, `name`, `protocol` | `consumers`, `publisher` |
| `StoryMapCoreEntity` | `id` | `boundary`, `release_slices` |
| `StoryMapStageCoreEntity` | `id`, `name`, `position` | `business_area`, `owner`, `user_stories` |
| `ReleaseSliceCoreEntity` | `goal`, `id`, `name`, `position`, `target_date` | `owner`, `story_map`, `user_stories` |
| `InitiativeCoreEntity` | `id`, `kind`, `name`, `status` | `author`, `boundary`, `kind`, `user_stories` |
| `InitiativeKindEnumEntity` | `code`, `display_name` | — |
| `UserStoryCoreEntity` | `id`, `position`, `status`, `text`, `title` | `initiative`, `owner`, `plan_steps`, `release_slice`, `software_system`, `stage` |
| `PlanStepCoreEntity` | `id`, `position`, `status`, `text`, `title` | `container`, `user_story` |

## Organization, users and access

| Subject | Available in the core | What the concept shows |
| --- | --- | --- |
| Identity | One platform account owns one or more sign-ins and can join several organizations. | The platform owns credentials and login email. The concept describes the account in the user card and omits the platform tables. |
| Organization | A unique permanent `code` identifies the workspace. Its creator becomes the first administrator. The last active administrator cannot be blocked or demoted. | `users` and `boundaries` are collections. Each member and boundary has exactly one organization. The summary omits invitations, invitation policy and plugin installations. |
| User | At most one user per account and organization. Name, optional job title, administrator flag and status are local. | `active` ↔ `blocked` applies to one membership. `blocked` → `removed` is a declared terminal transition. The core offers no removal action. |
| Boundary | An identifier, name, organization and associated users. The [membership table](../../packages/maxitor/maxitor-core/maxitor/core/migrations/organization/0001_organization.sql#L165) requires both parties to be in the same organization. | The card describes `Boundary.users` ↔ `User.boundaries`. The diagram separately shows proposed grants and ownership. |

**Two clients.** A studio may have two independent boundaries before installing a business plugin. A boundary has no kind or parent. It can cover a company, division, process, product or team and represents the enterprise boundary in C4. A user blocked in Studio cannot enter Studio on the next request, even with another sign-in. Their membership in Agency is unaffected.

**Proposed in [#16](https://github.com/bystrovmaxim/gnomon/issues/16).** The proposed fields are `description`, `is_open`, `owner` and `granted_users`, with the reciprocal user fields `owned_boundaries` and `granted_boundaries`. Only active members of the same organization qualify. An open boundary admits them all. A closed one requires an explicit grant for that boundary. Existing user associations, business assignments and access to a different client confer no grant.

A boundary has at most one owner. An active owner manages grants and openness. If the owner is absent or blocked, an administrator can manage grants and appoint an owner. Reading closed content still requires a grant, including for the administrator.

## Business functions and responsibilities

Backbone places each `BusinessAreaCoreEntity` in one boundary. Its `name` and integer `position` describe the function and its order from zero. The optional `owner` refers to a user in that organization. Both references run one way. Appointing, replacing or clearing a person preserves the function, order, relationships and access grants.

If Ivan loses access to Finance's boundary, access ends immediately. Authorized readers still see his assignment, history and the loss of access. Restoring his access clears the indication. Clearing the assignment leaves a vacancy. Finance still funds Payments and manages the bank integration throughout.

### Landscape

A `SoftwareSystemCoreEntity` has one boundary, name, description and one classified variant. The `kind` dictionary maps `digital_product` to `DigitalProductSpecEntity` and `external_system` to `ExternalSystemSpecEntity`. Both point back through `software_system`. A product can name a responsible person separately.

| System | One responsible function | Explicit functions served | Owned containers |
| --- | --- | --- | --- |
| Customer portal | Sales | Sales, Customer Support | Booking |
| Platform | IT | IT | Authorization |
| Payments | Finance | Sales, Finance | Payment service |
| Bank (external) | Finance | Sales, Finance | Bank entry point |

- `responsible_function` is required. It funds a product or manages an external integration. The independent `served_functions` set accepts zero or more distinct functions. Choose all of them from the system's boundary. One function may hold both roles.
- Group systems only by `served_functions`, in Backbone order. An empty selection stays ungrouped. A portal with no containers or stories already appears under both selected functions. Changing its funding to Finance keeps those groups.
- `containers` ↔ `software_system` gives each container exactly one owning system in the same boundary. An internal product can start empty. A bank requires exactly one entry container. Its entry has no personal owner. The technical `kind` of a container describes a service, database, app or queue.
- One publisher owns each interface. It has a name, description and protocol. Other containers in the same boundary consume it through `used_interfaces` ↔ `consumers`. Follow Booking → login interface → Authorization → Platform. Payment service uses the same interface and also calls the bank entry. Neither consumer acquires Authorization or inherits Platform's business relationships.

### C4 levels in the model

C1 shows systems, grouped landscape and individual context. Derive a system dependency by following a consuming container to an interface and its publishing container, then reading their two systems. A group link summarizes these uses. C2 shows the owned containers, ports and neighboring providers. At C3 the linked graph describes the container's components, including AOA domains, actions and entities where available. C4 leads to the code behind them. A declared use alone cannot tell how often a call runs.

### A container and its graph

A repository, separate graph and running service are optional for either kind of container. The repository branch and relative file belong only to that project. An explicit graph file or live endpoint can report version 1.8 while repository history shows 2.0. Each binding has independent history. See [all combinations, replacement rules and old field names](catalog-filling.md#container-sources).

## Story Map reference

In the complete example one map covers a boundary across all product views. Selecting Portal or Payments filters the same map. `StoryMapCoreEntity.boundary` is one-way. Only Story Map declares `StoryMapStageCoreEntity`. A stage refers to one function through `business_area` and optionally to a responsible user. Its name and position are local to that function. Stages list zero or more stories. A story requires exactly one stage and keeps its identity when moved.

### Release slices

A map owns ordered slices of value such as an MVP. Each slice has a name, goal, position and optional target date and owner. An unplanned story has no slice. A planned story occupies one slice on its map. Its position orders it in its stage and slice. Slices may involve multiple containers with different code versions. They have no lifecycle in this model.

### Initiatives

An initiative explains why a group of stories exists. Its required one-way links identify a boundary, a kind (`pr_faq`) and an immutable author from the same organization. The author remains recorded after blocking. A story can have zero or one initiative in this boundary. Initiative content is reserved for later design.

| State | Meaning | Can move to |
|---|---|---|
| `draft` — Draft (initial) | the initiative is being written and discussed | `approved`, `rejected` |
| `approved` — Approved | it was decided to do it; stories go under it | `done`, `rejected` |
| `done` — Done (final) | what it was started for is done | — |
| `rejected` — Rejected (final) | it was decided not to do it | — |

### A story and its plan

A story can identify a product or external system. It may have an owner. It owns ordered steps. Each step names one container in the same boundary through a one-way link. A portal story can require work on Platform's Authorization. A step at the bank describes a request to the partner. A step goes from `todo` to `done`.

| State | Meaning | Can move to |
|---|---|---|
| `backlog` — Idea (initial) | written on the map, not worked out | `elaboration`, `rejected` |
| `elaboration` — In elaboration | mob elaboration is under way | `ready`, `backlog`, `rejected` |
| `ready` — Ready | it has a Software System and a plan of steps | `in_progress`, `elaboration`, `rejected` |
| `in_progress` — In progress | the steps are being done | `done`, `elaboration`, `rejected` |
| `done` — Done (final) | all steps are done, the story is accepted | — |
| `rejected` — Rejected (final) | it was decided not to do it | — |

Ready requires a system and at least one step. Done requires every step to be done and the story accepted. The story records why a change is needed. Its steps identify where to make it.

## Comparing two moments

Match records by stable identifier at A and B. A rename, a stage move or a container transfer changes one record. Show the previous and current field values, author and time. Only records missing from one snapshot are additions or removals. A rejection changes status. Comparison writes nothing.

## Editing and deletion

A refusal leaves all records, interfaces and references intact. The responsible plugin checks each [protected reference](../../docs/plugins/protected-references.md). Reservations, confirmed uses and pending releases still protect the target when a consumer is offline.

### Business function deletion

| Blocking use | How the consumer releases that use |
| --- | --- |
| Product funding | Select a replacement funder in the same boundary. |
| External integration responsibility | Assign another function in that boundary. |
| A system serves the function | Explicitly remove this selection on this system. |
| A stage references the function | Move the stage to a replacement in the same boundary or delete the stage if permitted. |

Protect each replacement before releasing the required old reference. With only the portal, switching funding from Sales to Finance releases one use. The portal still serves Sales. Clearing that selection releases the second. In the full example the Payments and bank selections still protect Sales. Only the last release clears the block.

### Software system deletion

- **Product.** Require zero containers and no incoming stories or other blocking references. Even with no stories, Booking blocks deleting the portal. Explicitly transfer Booking to another product in the same boundary, or remove it separately after its checks. The transfer to Payments preserves Booking's identifier, interfaces, history and both products' business roles. The empty portal stays until explicitly deleted. Its former use of Authorization leaves Platform intact.
- **Internal container.** Resolve plan steps, consumers of published interfaces and protected references. Remove eligible owned interfaces with the container. A product never automatically deletes its containers.
- **External system.** The bank and its entry point must be removed together in one operation. A story targeting the bank or a call to its entry blocks both. Never transfer or delete the entry separately.
- **Story Map.** Move stories before removing a stage or release slice. A step may be removed subject to story readiness. Reject a story or initiative to retain its history.

## How to build and view the graph

Use a checkout with the pinned AOA submodule and the [workspace dependencies](../098-maxitor-concept/quickstart.md#check-the-starting-point). After changing the declarations run `./update-graphs.sh` at the repository root. The `maxitor-concept` entry in [graph-builder.toml](../../graph-builder.toml) validates and writes the graph. History reads [the model version](model/version.toml).

Start each block in a separate terminal at the repository root. The static server exposes only the model directory. Use the built preview so the diagram layout worker is bundled.

```bash
uv run --extra dev graph-builder validate specs/059-maxitor-concept/model/graph.json
python3 -m http.server 8899 --bind 127.0.0.1 --directory specs/059-maxitor-concept/model
```

```bash
uv run --extra dev uvicorn maxitor.web.api.app:app --host 127.0.0.1 --port 8000
```

```bash
cd packages/maxitor/maxitor-web/client
npm ci
npm run build
npm run preview -- --host 127.0.0.1 --port 5173 --strictPort
```

Open the [all-domain diagram](http://127.0.0.1:5173/?source=http%3A%2F%2F127.0.0.1%3A8899%2Fgraph.json&view=domain-erd). Switch between **Logical** and **Physical**. Disable **1-hop** on a domain page to see just its own tables. Enable it on Landscape to follow both system roles to Backbone. Hover over the Boundary header and `is_open` to compare existing and proposed behavior. Stop each process with Ctrl+C.

**Reading the ends.** A one-way edge has no declared inverse. The viewer infers the opposite marker. For `served_functions` the inferred reverse “one” cannot express that multiple systems serve Sales. Likewise the rule of one map per boundary in the complete example comes from the business model. Check the named fields and examples above.

### Identifier mapping

The file path of the [graph](model/graph.json) is unchanged. For a saved link replace the `domain` query value with the current identifier. The links assume the ports above.

| Open domain | Before extraction | Current identifier |
| --- | --- | --- |
| [BackboneDomain](http://127.0.0.1:5173/?source=http%3A%2F%2F127.0.0.1%3A8899%2Fgraph.json&view=domain-erd&domain=domains.backbone.backbone_domain.BackboneDomain) | `enterprise_model.BackboneDomain` | `domains.backbone.backbone_domain.BackboneDomain` |
| [LandscapeDomain](http://127.0.0.1:5173/?source=http%3A%2F%2F127.0.0.1%3A8899%2Fgraph.json&view=domain-erd&domain=domains.landscape.landscape_domain.LandscapeDomain) | `enterprise_model.LandscapeDomain` | `domains.landscape.landscape_domain.LandscapeDomain` |
| [OrganizationDomain](http://127.0.0.1:5173/?source=http%3A%2F%2F127.0.0.1%3A8899%2Fgraph.json&view=domain-erd&domain=domains.organization.organization_domain.OrganizationDomain) | `enterprise_model.OrganizationDomain` | `domains.organization.organization_domain.OrganizationDomain` |
| [StoryMapDomain](http://127.0.0.1:5173/?source=http%3A%2F%2F127.0.0.1%3A8899%2Fgraph.json&view=domain-erd&domain=domains.story_map.story_map_domain.StoryMapDomain) | `enterprise_model.StoryMapDomain` | `domains.story_map.story_map_domain.StoryMapDomain` |

Match older revisions by unique node type and label, then by field. `enterprise_model.<Class>` became `domains.<domain>.<snake_case_class>.<Class>` or `storage.<snake_case_class>.<Class>`. Lifecycles live with their entity. For example, `enterprise_model.UserCoreEntity:status` became `domains.organization.user_core_entity.UserCoreEntity:status`. Leave historical graphs intact.

Earlier names `EnterpriseCoreEntity`, `enterprises`, `granted_enterprises` and `enterprise` correspond to `BoundaryCoreEntity`, `boundaries`, `granted_boundaries` and `boundary`.

| Previous model | How to update the example |
| --- | --- |
| `UserCoreEntity.email` | Read sign-in email on the platform account. Keep the membership's own name and optional job title. |
| `ContainerCoreEntity.business_area` | Review the owning system's responsibility and choose the functions served separately. The stage still has its own `business_area` field. |
| Container fields `digital_products` and `external_system` | Choose one `software_system`. Identify the publisher and consumers of a shared interface explicitly. |
| `DigitalProductSpecEntity.containers` and `ExternalSystemSpecEntity.container` | Follow `SoftwareSystemCoreEntity.containers` on the head. Check the single entry rule for the external kind. |
| Earlier graph and service links | Review each address against the [source mapping](catalog-filling.md#reading-earlier-examples). |
