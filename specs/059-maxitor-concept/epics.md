# Maxitor delivery plan

[#72](https://github.com/bystrovmaxim/gnomon/issues/72) sets the rollout order. The [terms](terms.md), [model](data-model.md), [catalog examples](catalog-filling.md) and [interaction notes](ux.md) explain the intended behavior. The [old prototype](mockup/index.html) is a source of examples. It predates the current shell and ownership rules.

An epic groups related issues. Each implementation issue has a Spec Kit specification, one branch and one pull request. Each phase has one commit and a checkbox in that issue. Close with verification, documentation and the changelog.

Before implementing a new plugin, review its interactive desktop and phone mockups with the maintainer. Use the [design system](../../docs/design-system/README.md), core canvas, tree, navigation, time controls and status marks. Follow the [review procedure](../../docs/design-system/review.md) for missing components and for screen approval. Verify the installed plugin separately.

## Delivery order

### 1. Core and model

The core already handles sign-in, organization membership, invitations, administration, the marketplace, page history, presence and Follow. An organization can have boundaries before it installs any business plugin.

- **[#64](https://github.com/bystrovmaxim/gnomon/issues/64) · Concept model.** Describe the organization, Backbone, Landscape and the Story Map reference in AOA. Rebuild the graph and inspect it in the existing ERD. This produces a design and runnable example. It adds no live grants, catalog tables, package installation or server changes.
- **[#16](https://github.com/bystrovmaxim/gnomon/issues/16) · Boundaries and access.** Provide authorized boundary and member selection, an access card and explicit grants for closed boundaries. The owner manages access. Only without an active owner can an administrator recover ownership and manage grants. Administrative rights alone never open closed content. Check two clients, another organization, stale tabs, history and Follow.
- **[#11](https://github.com/bystrovmaxim/gnomon/issues/11), [#12](https://github.com/bystrovmaxim/gnomon/issues/12), [#124](https://github.com/bystrovmaxim/gnomon/issues/124), [#139](https://github.com/bystrovmaxim/gnomon/issues/139) and [#138](https://github.com/bystrovmaxim/gnomon/issues/138) · Foundations.** Move viewer operations behind actions and resources, define plugin storage rules and verify entities and their links. Measure room relay and action behavior before completing the API and aspect review. Plugins use published operations and [protected references](../../docs/plugins/protected-references.md) for cross-plugin work.

### 2. Backbone and the repository readers

**[#144](https://github.com/bystrovmaxim/gnomon/issues/144) · Backbone.** Install with the core alone. Add, rename, order and remove unused functions in one boundary. Assign, replace or clear a person. Retain the assignment and its history if access ends. Distinguish that case from a vacancy. Funding, integration responsibility, every function served and every stage independently protect a function. Exercise each protection with its own consumer.

**[#146](https://github.com/bystrovmaxim/gnomon/issues/146) and [#147](https://github.com/bystrovmaxim/gnomon/issues/147) · Repository readers.** Keep the existing Git reader and supply stable source identities, snapshots, merge times, complete reviews and resumable refresh. Start with GitHub, then add GitLab.com and approved self-managed GitLab projects including subgroups. The provider handles private access. The catalog holds no credentials.

### 3. Landscape

| Work | What a user can do |
| --- | --- |
| [#22](https://github.com/bystrovmaxim/gnomon/issues/22) · Systems | Install Landscape with Backbone and no graph plugin. Create a product with one funding function or a partner with one integration function and one entry point. Choose the functions served separately. |
| [#23](https://github.com/bystrovmaxim/gnomon/issues/23) · Containers | Register a service, app, database or queue under one system in the same boundary. Leave all three destinations empty or supply any subset. Use a platform service through a published interface. Check protected references before transfer or deletion. |
| [#28](https://github.com/bystrovmaxim/gnomon/issues/28), [#29](https://github.com/bystrovmaxim/gnomon/issues/29) and [#30](https://github.com/bystrovmaxim/gnomon/issues/30) · Input from code | Describe adapter interfaces and resource targets in the graph and supported producers. Import the available evidence with its source revision. Internal interfaces start empty when necessary. Maintain external interfaces manually. |
| [#24](https://github.com/bystrovmaxim/gnomon/issues/24) · C1 | See groups in Backbone order even without containers or stories. Select a product to inspect its context. Derive calls from container interfaces. Changing funding alone preserves the groups. |
| [#25](https://github.com/bystrovmaxim/gnomon/issues/25) · C2 | Switch between the diagram, interfaces and containers. Distinguish owned containers from neighbors reached through their ports. See protocol, usage and unused interfaces. |
| [#26](https://github.com/bystrovmaxim/gnomon/issues/26) · Attachment and sources | Open a stable container card. Expose a navigation target by container identifier and an authorized action for source metadata at the requested moment. Test without a viewer and with a fixture consumer. |

For the first design review, use screens 3.2, 4.3, 4.4 and 4.7 as navigation references. Walk through Booking and Payment service using one platform Authorization container. Show how a product can start empty and how a transfer leaves the old product intact. Keep the bank and its entry together.

### 4. Graphs and rollout

- **[#77](https://github.com/bystrovmaxim/gnomon/issues/77) · Container Graphs.** Install this plugin with Landscape. Open the selected container's diagrams through the shared renderer from [#145](https://github.com/bystrovmaxim/gnomon/issues/145). Preserve direct links, Back, history and Follow when moving graph-specific pages out of the core. Verify the core 5 migration.
- **[#84](https://github.com/bystrovmaxim/gnomon/issues/84) · Stored history.** On attachment, import GitHub and GitLab revisions into the graph plugin's own PostgreSQL storage. Refresh them and expose coverage and retry state. On Now show change counts, PR and MR milestones, historical graphs and comparison. Verify restart and cached historical reads during an outage. Landscape retains the source binding and access rules.
- **[#39](https://github.com/bystrovmaxim/gnomon/issues/39) · Large catalogs.** Exercise hundreds of systems and containers, search, filters, breadcrumbs and pinned and recent items.
- **[#73](https://github.com/bystrovmaxim/gnomon/issues/73) · Server rollout.** Deploy the core, Backbone, Landscape, Container Graphs and the repository port. Verify identity, mail, the marketplace, released Notes and both repository providers. Finish the rollout exercises for tutorial chapters 14 and 15. Chapter 16 belongs to [#77](https://github.com/bystrovmaxim/gnomon/issues/77).
- **[#148](https://github.com/bystrovmaxim/gnomon/issues/148) · Graph Preview.** After deployment, install the standalone viewer with the core alone. Open a graph by link using the same renderer without creating a catalog container or importing organization history.

Use the [Core API](../../docs/plugins/core-api.md) and [responsibilities](../../docs/plugins/responsibilities.md) for shipped contracts. Update them and the [tutorial](../../docs/plugins/tutorial/index.md) with each feature when it ships. The conceptual graph is tested separately from [plugin behavior](../../docs/plugins/tutorial/13-tests.md).

## Later work outside the rollout

### Story Map

**[#38](https://github.com/bystrovmaxim/gnomon/issues/38) is outside [#72](https://github.com/bystrovmaxim/gnomon/issues/72).** The reference model lets a reader trace a requirement through the same entities now. The future plugin uses core access, Backbone functions and Landscape systems and containers. It can work without a graph viewer.

1. **Boundary and product maps** (early screens 3.1, 3.8, 4.1). Show one map per boundary, ordered function headings over stages and horizontal release slices. Filter the same map by product. Offer a table and include unassigned stories in the counts.
2. **Editing** (8.1–8.2). Add a story in a cell and move it without changing its identity. Manage stages and slices. Refer to a function in Backbone. Move stories before removing their stage or slice.
3. **Story and plan** (4.2, 8.3). Show permitted state changes and explain unmet conditions. Ready requires a system and at least one step. Each step points to one container, potentially on another product. Completion requires all steps and acceptance.
4. **Initiatives** (3.3, 3.5, 3.9, 4.6). Show a table and board, immutable authorship, lifecycle and the related stories. Keep PR/FAQ content and additional ownership decisions for later.

### Catalog history and collaboration

Use the core time controls in future catalog views (6.3, 6.4, 6.7, 6.8 and 9.1–9.7). Count changes in each view, inspect a read-only moment and compare two moments by stable identifier. Record who changed each property. Undo would record another checked edit. The graph at that date can be offered independently.

Use core presence and Follow across permitted views. The early room sketches (6.5, 6.6 and 6.9) predate today's automatic presence. A shared editor (8.5) would also show who is changing a record and handle concurrent changes.

### Mob elaboration

An assistant could read a story and authorized container graphs and propose a system and steps. Let a person edit, accept or reject each proposal (8.4). Record only accepted changes with that person's identity and check the usual readiness rules. Decide on data access and the model before implementing this flow.

Finer permissions, initiative content, deployment diagrams, verification against tracing and representing a planned code change in a graph remain [open questions](terms.md#not-yet-defined).
